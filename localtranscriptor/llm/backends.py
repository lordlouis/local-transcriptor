"""LLM backends: detection, providers, model lists and client creation.

=========  ==============================================================
goose      ``goose run`` with any provider configured in Goose
ollama     Ollama's local server (models from ``/api/tags``)
openai     any OpenAI-compatible API: LM Studio, llama.cpp, vLLM, Jan,
           LiteLLM, Goose custom providers, OpenAI/OpenRouter/Groq keys…
command    an AI CLI in non-interactive mode: Claude Code, Antigravity,
           Gemini CLI, Codex, Copilot, Cursor, Qwen Code, opencode, llm,
           aichat or your own command
=========  ==============================================================

Every backend lists its providers and models so the window (and the setup wizard)
can offer what is actually installed instead of free-text fields.
"""
from __future__ import annotations

import os
import shlex
import subprocess
import time
from dataclasses import dataclass

import httpx

from ..config import LLMConfig
from ..i18n import tr as _
from .clients import GooseClient, LLMClient, LLMError, OpenAICompatClient, ProcessClient, find_executable, \
    list_openai_models
from .providers import GOOSE_BUILTIN, Provider, config_providers, goose_configured_providers, \
    goose_custom_providers, goose_defaults, resolve_api_key

# Well-known local OpenAI-compatible servers (probed on localhost).
LOCAL_SERVERS = [
    ("lmstudio", "LM Studio", 1234),
    ("llamacpp", "llama.cpp server", 8080),
    ("vllm", "vLLM", 8000),
    ("jan", "Jan", 1337),
    ("litellm", "LiteLLM proxy", 4000),
    ("textgen", "text-generation-webui", 5000),
]
# Cloud APIs offered when their API key is in the environment.
ENV_APIS = [
    ("openai-api", "OpenAI API", "https://api.openai.com/v1", "OPENAI_API_KEY"),
    ("openrouter", "OpenRouter", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
    ("groq", "Groq", "https://api.groq.com/openai/v1", "GROQ_API_KEY"),
]
# AI CLIs in one-shot (headless) mode: the prompt goes on stdin; CLIs that ignore stdin
# get "{prompt_file}", an instruction to read the prompt from a temporary file.
# {model} = chosen model.
# (id, label, command, model arguments, suggested models, command that lists models)
# Agent CLIs get their read-only or no-tools switch, so a sentence in the transcript that
# reads like an order cannot make them write files or run commands:
#   claude    --tools "" (no built-in tools) and --strict-mcp-config (no MCP servers): the
#             prompt comes on stdin, so it needs nothing
#   agy       --sandbox: terminal restrictions (it must read the prompt file)
#   gemini    --approval-mode plan: read-only tools only
#   codex     --sandbox read-only
#   copilot   --deny-tool write / shell (reading the prompt file stays allowed)
#   cursor    --mode ask: answers without editing or running anything
#   qwen      --approval-mode plan (Gemini CLI fork)
#   opencode  --agent plan: the built-in agent that denies edits
# llm and aichat are plain chat clients without tools.
COMMAND_PRESETS = [
    ("claude", "Claude Code", ["claude", "-p", "--output-format", "text", "--tools", "", "--strict-mcp-config"],
     ["--model", "{model}"], ["sonnet", "opus", "haiku"], None),
    ("agy", "Google Antigravity CLI", ["agy", "--sandbox", "-p", "{prompt_file}"], ["--model", "{model}"], [],
     ["agy", "models"]),
    ("gemini", "Gemini CLI", ["gemini", "--approval-mode", "plan"], ["-m", "{model}"], [], None),
    ("codex", "OpenAI Codex CLI", ["codex", "exec", "--sandbox", "read-only", "--skip-git-repo-check", "-"],
     ["-m", "{model}"], [], None),
    ("copilot", "GitHub Copilot CLI", ["copilot", "--deny-tool", "write", "--deny-tool", "shell", "-p",
                                       "{prompt_file}"], ["--model", "{model}"], [], None),
    ("cursor", "Cursor CLI", ["cursor-agent", "-p", "--mode", "ask", "--output-format", "text", "{prompt_file}"],
     ["--model", "{model}"], [], ["cursor-agent", "models"]),
    ("qwen", "Qwen Code", ["qwen", "--approval-mode", "plan"], ["-m", "{model}"], [], None),
    ("opencode", "opencode", ["opencode", "run", "--agent", "plan", "{prompt_file}"], ["-m", "{model}"], [],
     ["opencode", "models"]),
    ("llm", "llm (Simon Willison)", ["llm"], ["-m", "{model}"], [], ["llm", "models", "list"]),
    ("aichat", "aichat", ["aichat"], ["-m", "{model}"], [], ["aichat", "--list-models"]),
]
# Agents that still read files on this computer even with the switches above (Claude Code
# runs without tools, so it is not one). "custom" is any command the user typed.
FILE_AGENTS = {"agy", "gemini", "codex", "copilot", "cursor", "qwen", "opencode", "custom"}


def agent_warning(backend_id: str, provider: str) -> str:
    """Warning for the window when the summary runs in an agent that can read files ("" otherwise)."""
    if backend_id == "goose" or (backend_id == "command" and provider in FILE_AGENTS):
        return _("This is an agent that can read files on this computer. The transcript is marked as data and "
                 "the agent runs read-only where it allows it, but someone in the meeting could still try to "
                 "give it orders. For meetings with outside people, an API or local model is safer.")
    return ""


def _parse_model_list(out: str, preset: str) -> list[str]:
    """First word of each line, skipping headers ("Available models:") and blanks."""
    models = []
    for ln in out.splitlines():
        ln = ln.strip().lstrip("-*• ").strip()
        if not ln or ln.endswith(":") or ln.lower().startswith(("available", "usage", "model ", "name")):
            continue
        if preset == "llm":  # "OpenAI Chat: gpt-4o (aliases: 4o)"
            if ": " not in ln:
                continue
            ln = ln.split(": ", 1)[1]
        word = ln.split()[0].strip(",")
        if word and word not in models:
            models.append(word)
    return models


@dataclass
class Status:
    available: bool
    detail: str


class Backend:
    id = ""
    label = ""

    def __init__(self, cfg: LLMConfig):
        self.cfg = cfg

    def status(self) -> Status:  # pragma: no cover
        raise NotImplementedError

    def providers(self) -> list[Provider]:
        """First entry is the default; name "" means "the backend decides"."""
        return []

    def provider(self, name: str) -> Provider | None:
        return next((p for p in self.providers() if p.name == name), None)

    def models(self, provider: str) -> list[str]:
        p = self.provider(provider)
        return list(p.models) if p else []

    def default_model(self, provider: str) -> str:
        p = self.provider(provider)
        return p.default_model if p else ""

    def client(self, provider: str, model: str) -> LLMClient:  # pragma: no cover
        raise NotImplementedError


# ---------------------------------------------------------------------- Goose
class GooseBackend(Backend):
    id, label = "goose", "Goose"

    def status(self) -> Status:
        exe = find_executable("goose")
        if not exe:
            return Status(False, _("not installed"))
        prov, model = goose_defaults()
        return Status(True, _("default: {provider}", provider=" / ".join(x for x in (prov, model) if x) or "?"))

    def providers(self) -> list[Provider]:
        prov, model = goose_defaults()
        default_label = _("Goose default") + (f" ({prov})" if prov else "")
        out = [Provider("", default_label, source="goose", default_model="", models=[])]
        configured = goose_configured_providers()
        custom = {p.name: p for p in goose_custom_providers()}
        for name in list(configured) + [n for n in custom if n not in configured]:
            p = custom.get(name) or Provider(name, name, source="goose")
            p.default_model = configured.get(name, "")
            out.append(p)
        seen = {p.name for p in out}
        out += [Provider(b, b, source="builtin") for b in GOOSE_BUILTIN if b not in seen]
        return out

    def models(self, provider: str) -> list[str]:
        if not provider:
            return []  # Goose picks its configured model
        p = self.provider(provider)
        found = list(p.models) if p else []
        if p and p.default_model and p.default_model not in found:
            found.insert(0, p.default_model)
        if p and p.base_url:
            found += [m for m in list_openai_models(p.base_url, resolve_api_key(p, self.cfg.use_goose_secrets), 3)
                      if m not in found]
        elif provider == "ollama":
            found += [m for m in OllamaBackend(self.cfg).models("ollama") if m not in found]
        return found

    def client(self, provider: str, model: str) -> LLMClient:
        return GooseClient(provider, model)


# ---------------------------------------------------------------------- Ollama
class OllamaBackend(Backend):
    id, label = "ollama", "Ollama"

    @property
    def url(self) -> str:
        url = self.cfg.ollama_url or os.environ.get("OLLAMA_HOST", "") or "http://127.0.0.1:11434"
        if "://" not in url:
            url = "http://" + url
        return url.replace("://0.0.0.0", "://127.0.0.1").rstrip("/")

    def _tags(self) -> list[str] | None:
        try:
            r = httpx.get(f"{self.url}/api/tags", timeout=1.5)
            r.raise_for_status()
            return sorted(m["name"] for m in r.json().get("models", []))
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return None

    def status(self) -> Status:
        tags = self._tags()
        if tags is not None:
            return Status(True, _("{n} models at {url}", n=len(tags), url=self.url))
        if find_executable("ollama"):
            return Status(False, _("installed but not running (ollama serve)"))
        return Status(False, _("not installed"))

    def providers(self) -> list[Provider]:
        return [Provider("ollama", f"Ollama ({self.url.split('://')[-1]})", base_url=f"{self.url}/v1",
                         source="local")]

    def models(self, provider: str) -> list[str]:
        return self._tags() or []

    def client(self, provider: str, model: str) -> LLMClient:
        return OpenAICompatClient(self.providers()[0], model, self.cfg.temperature, label=f"Ollama · {model}")


# ---------------------------------------------------------------------- OpenAI-compatible
_probe_cache: tuple[float, list[Provider]] = (0.0, [])


def probe_local_servers(ttl: float = 30.0) -> list[Provider]:
    global _probe_cache
    if time.time() - _probe_cache[0] < ttl:
        return _probe_cache[1]
    found = []
    for name, label, port in LOCAL_SERVERS:
        base = f"http://127.0.0.1:{port}/v1"
        try:
            r = httpx.get(f"{base}/models", timeout=0.6)
            if r.status_code < 400 and "data" in r.json():
                found.append(Provider(name, f"{label} (:{port})", base_url=base, source="local",
                                      models=sorted(str(m["id"]) for m in r.json()["data"])))
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            continue
    _probe_cache = (time.time(), found)
    return found


class OpenAIBackend(Backend):
    id, label = "openai", "OpenAI-compatible API"

    def status(self) -> Status:
        ps = self.providers()
        if not ps:
            return Status(False, _("no server or API key found"))
        return Status(True, ", ".join(p.display_name for p in ps[:4]) + ("…" if len(ps) > 4 else ""))

    def providers(self) -> list[Provider]:
        out: dict[str, Provider] = {}
        if self.cfg.scan_local_servers:
            for p in probe_local_servers():
                out[p.name] = p
        for p in goose_custom_providers():
            if p.base_url:
                out.setdefault(p.name, p)
        for name, label, url, env in ENV_APIS:
            if os.environ.get(env):
                out.setdefault(name, Provider(name, label, base_url=url, api_key_env=env, source="env"))
        for p in config_providers(self.cfg.extra_providers):
            out[p.name] = p
        return list(out.values())

    def models(self, provider: str) -> list[str]:
        p = self.provider(provider)
        if not p:
            return []
        found = list(p.models)
        found += [m for m in list_openai_models(p.base_url, resolve_api_key(p, self.cfg.use_goose_secrets))
                  if m not in found]
        return found

    def client(self, provider: str, model: str) -> LLMClient:
        p = self.provider(provider)
        if p is None:
            raise LLMError(_("Unknown provider: {name}", name=provider or "?"))
        return OpenAICompatClient(p, model, self.cfg.temperature, self.cfg.use_goose_secrets)


# ---------------------------------------------------------------------- CLI command
class CommandBackend(Backend):
    id, label = "command", "CLI command"

    def providers(self) -> list[Provider]:
        out = []
        if self.cfg.command.strip():
            out.append(Provider("custom", _("Custom: {cmd}", cmd=self.cfg.command.strip()[:40]), source="config",
                                command=shlex.split(self.cfg.command)))
        for name, label, base, model_args, models, _lister in COMMAND_PRESETS:
            if find_executable(base[0]):
                out.append(Provider(name, label, source="preset", models=list(models),
                                    command=base + model_args))
        return out

    def status(self) -> Status:
        ps = self.providers()
        return Status(bool(ps), ", ".join(p.display_name for p in ps) if ps else _("no supported CLI found"))

    def models(self, provider: str) -> list[str]:
        p = self.provider(provider)
        if not p:
            return []
        lister = next((x[5] for x in COMMAND_PRESETS if x[0] == provider), None)
        if lister:
            try:
                out = subprocess.run([find_executable(lister[0]), *lister[1:]], capture_output=True, text=True,
                                     encoding="utf-8", errors="replace", timeout=20,
                                     env=dict(os.environ, NO_COLOR="1")).stdout
                found = _parse_model_list(out, provider)
                if found:
                    return found
            except (OSError, subprocess.SubprocessError, TypeError):
                pass
        return list(p.models)

    def client(self, provider: str, model: str) -> LLMClient:
        p = self.provider(provider) or (self.providers() or [None])[0]
        if p is None:
            raise LLMError(_("No CLI command configured"))
        argv: list[str] = []
        for i, tok in enumerate(p.command):
            if "{model}" in tok:
                if not model:
                    # drop "{model}" and the flag right before it ("-m {model}")
                    if argv and argv[-1].startswith("-") and i > 0 and p.command[i - 1] == argv[-1]:
                        argv.pop()
                    continue
                tok = tok.replace("{model}", model)
            argv.append(tok)
        return ProcessClient(argv, f"{p.display_name}" + (f" · {model}" if model else ""))


BACKENDS: list[type[Backend]] = [GooseBackend, OllamaBackend, OpenAIBackend, CommandBackend]
AUTO_ORDER = ["goose", "ollama", "openai", "command"]


def get_backend(backend_id: str, cfg: LLMConfig) -> Backend:
    for cls in BACKENDS:
        if cls.id == backend_id:
            return cls(cfg)
    raise LLMError(_("Unknown LLM backend: {name}", name=backend_id))


def backend_label(backend_id: str) -> str:
    return {"auto": _("Automatic"), "goose": "Goose", "ollama": "Ollama",
            "openai": _("OpenAI-compatible API"), "command": _("CLI command")}.get(backend_id, backend_id)


def detect(cfg: LLMConfig) -> dict[str, Status]:
    return {cls.id: cls(cfg).status() for cls in BACKENDS}


def resolve_backend(cfg: LLMConfig, statuses: dict[str, Status] | None = None) -> str:
    if cfg.backend != "auto":
        return cfg.backend
    statuses = statuses or {}
    for bid in AUTO_ORDER:
        st = statuses.get(bid) or get_backend(bid, cfg).status()
        if st.available:
            return bid
    return ""


def create_client(cfg: LLMConfig) -> LLMClient:
    bid = resolve_backend(cfg)
    if not bid:
        raise LLMError(_("No LLM found. Install Goose or Ollama, start a local server, or configure one "
                         "in Preferences."))
    backend = get_backend(bid, cfg)
    provider = cfg.provider
    if cfg.backend == "auto" or (not provider and bid != "goose"):
        if backend.provider(provider) is None:
            ps = backend.providers()
            provider = ps[0].name if ps else ""
    model = cfg.model or backend.default_model(provider)
    if not model and bid in ("ollama", "openai"):
        models = backend.models(provider)
        model = models[0] if models else ""
    return backend.client(provider, model)
