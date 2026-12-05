"""LLM clients with streaming output (so the summary shows up while it is generated)."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from typing import Callable, Iterator

import httpx

from ..i18n import tr as _
from .providers import Provider, resolve_api_key

_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


class LLMError(RuntimeError):
    pass


class LLMClient:
    label = "LLM"
    # Called with the seconds spent so far while a reasoning model thinks (no answer text yet).
    on_thinking: Callable[[float], None] | None = None

    def stream(self, prompt: str) -> Iterator[str]:  # pragma: no cover
        raise NotImplementedError

    def cancel(self) -> None:
        pass

    def complete(self, prompt: str, on_chunk: Callable[[str], None] | None = None) -> str:
        parts = []
        for chunk in self.stream(prompt):
            parts.append(chunk)
            if on_chunk:
                on_chunk(chunk)
        return "".join(parts)


def find_executable(name: str) -> str | None:
    """``shutil.which`` plus ~/.local/bin, which desktop sessions often lack in PATH."""
    found = shutil.which(name)
    if found:
        return found
    local = os.path.expanduser(f"~/.local/bin/{name}")
    return local if os.access(local, os.X_OK) else None


class ProcessClient(LLMClient):
    """Run a CLI, feed it the prompt and stream its stdout."""

    def __init__(self, argv: list[str], label: str, stdin_prompt: bool = True, env: dict | None = None):
        self.argv, self.label, self.stdin_prompt = argv, label, stdin_prompt
        self.env = dict(os.environ, NO_COLOR="1", **(env or {}))
        self._proc: subprocess.Popen | None = None

    def stream(self, prompt: str) -> Iterator[str]:
        exe = find_executable(self.argv[0])
        if not exe:
            raise LLMError(_("Command not found: {cmd}", cmd=self.argv[0]))
        self._proc = subprocess.Popen(
            [exe, *self.argv[1:]],
            stdin=subprocess.PIPE if self.stdin_prompt else subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=self.env, bufsize=1,
        )
        if self.stdin_prompt:
            # Write from a thread so a chatty process cannot deadlock on a full pipe.
            def feed():
                try:
                    self._proc.stdin.write(prompt)
                    self._proc.stdin.close()
                except (BrokenPipeError, OSError):
                    pass

            threading.Thread(target=feed, daemon=True).start()
        assert self._proc.stdout
        for line in self._proc.stdout:
            yield _ANSI.sub("", line)
        self._proc.wait()
        if self._proc.returncode and self._proc.returncode > 0:
            err = self._proc.stderr.read() if self._proc.stderr else ""
            raise LLMError(_("{cmd} exited with code {code}: {error}", cmd=self.argv[0],
                             code=self._proc.returncode, error=err.strip()[:500]))

    def cancel(self) -> None:
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()


class GooseClient(ProcessClient):
    """``goose run --no-session`` with the provider/model chosen in the window."""

    def __init__(self, provider: str, model: str):
        super().__init__(["goose"], "", stdin_prompt=False, env={"GOOSE_CLI_SHOW_THINKING": "false"})
        self.provider, self.model = provider, model
        self.label = f"Goose · {provider or _('Goose default')}" + (f" / {model}" if model else "")

    def stream(self, prompt: str) -> Iterator[str]:
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as tmp:
            tmp.write(prompt)
            path = tmp.name
        self.argv = (["goose", "run", "--no-session", "--quiet", "-i", path]
                     + (["--provider", self.provider] if self.provider else [])
                     + (["--model", self.model] if self.model else []))
        try:
            yield from super().stream(prompt)
        finally:
            os.unlink(path)


class OpenAICompatClient(LLMClient):
    """Chat Completions over SSE: Ollama, llama.cpp, LM Studio, vLLM, LiteLLM, OpenAI…"""

    def __init__(self, provider: Provider, model: str, temperature: float = 0.3, use_goose_secrets: bool = True,
                 label: str = ""):
        if not provider.base_url:
            raise LLMError(_("Provider '{name}' has no base URL", name=provider.name))
        if not model:
            raise LLMError(_("Choose a model for {name}", name=provider.display_name))
        self.provider, self.model, self.temperature = provider, model, temperature
        self.api_key = resolve_api_key(provider, use_goose_secrets)
        self.label = label or f"{provider.display_name} / {model}"
        self._cancel = threading.Event()

    def stream(self, prompt: str) -> Iterator[str]:
        self._cancel.clear()
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        body = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": self.temperature,
            "stream": True,
            # e.g. reasoning_effort: without it some reasoning models think until they run out of tokens
            **self.provider.params_for(self.model),
        }
        url = f"{self.provider.base_url}/chat/completions"
        t0 = last_tick = time.time()
        got_text, reasoning, finish = False, 0, ""
        try:
            with httpx.stream("POST", url, headers=headers, json=body, timeout=httpx.Timeout(600, connect=10)) as r:
                if r.status_code >= 400:
                    raise LLMError(f"HTTP {r.status_code}: {r.read().decode(errors='ignore')[:500]}")
                for line in r.iter_lines():
                    if self._cancel.is_set():
                        return
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        choice = json.loads(data)["choices"][0]
                    except (json.JSONDecodeError, KeyError, IndexError, TypeError):
                        continue
                    delta = choice.get("delta") or {}
                    finish = choice.get("finish_reason") or finish
                    # Thinking ("reasoning" / "reasoning_content") is not part of the answer.
                    if delta.get("reasoning") or delta.get("reasoning_content"):
                        reasoning += 1
                        if self.on_thinking and not got_text and time.time() - last_tick >= 1:
                            last_tick = time.time()
                            self.on_thinking(last_tick - t0)
                    if delta.get("content"):
                        got_text = True
                        yield delta["content"]
        except httpx.HTTPError as exc:
            raise LLMError(_("Could not connect to {url}: {error}", url=url, error=exc)) from exc
        if not got_text and not self._cancel.is_set():
            if finish == "length" and reasoning:
                raise LLMError(_("{model} spent its whole token limit reasoning and wrote no answer. "
                                 "Lower its reasoning effort (request_params, e.g. \"reasoning_effort\": \"low\") "
                                 "or choose another model.", model=self.model))
            if finish == "length":
                raise LLMError(_("{model} hit its token limit before writing an answer.", model=self.model))
            raise LLMError(_("{model} returned no text (finish reason: {reason}).",
                             model=self.model, reason=finish or "?"))

    def cancel(self) -> None:
        self._cancel.set()


def list_openai_models(base_url: str, api_key: str = "", timeout: float = 5) -> list[str]:
    """Query ``GET {base_url}/models`` (works for Ollama, llama.cpp, LM Studio, vLLM, LiteLLM…)."""
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    try:
        r = httpx.get(f"{base_url.rstrip('/')}/models", headers=headers, timeout=timeout)
        r.raise_for_status()
        return sorted(str(m["id"]) for m in r.json().get("data", []))
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return []
