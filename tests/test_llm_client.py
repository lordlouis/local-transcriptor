import contextlib

import pytest

from localtranscriptor.llm import clients
from localtranscriptor.llm.clients import LLMError, OpenAICompatClient
from localtranscriptor.llm.providers import Provider


def fake_stream(chunks, seen):
    @contextlib.contextmanager
    def stream(method, url, headers=None, json=None, timeout=None):  # noqa: A002
        seen.update(json)

        class R:
            status_code = 200

            def iter_lines(self):
                for c in chunks:
                    yield "data: " + __import__("json").dumps(c)
                yield "data: [DONE]"

        yield R()
    return stream


def chunk(delta=None, finish=None):
    return {"choices": [{"delta": delta or {}, "finish_reason": finish}]}


def client(params=None):
    p = Provider("dahl", "Dahl", base_url="https://x/v1", api_key="k",
                 request_params={"glm": params} if params else {})
    return OpenAICompatClient(p, "glm", use_goose_secrets=False)


def test_request_params_are_sent_and_text_streams(monkeypatch):
    seen = {}
    monkeypatch.setattr(clients.httpx, "stream", fake_stream(
        [chunk({"reasoning": "hmm"}), chunk({"content": "Hola"}), chunk({"content": "!"}, "stop")], seen))
    assert client({"reasoning_effort": "low"}).complete("hi") == "Hola!"
    assert seen["reasoning_effort"] == "low"


def test_reasoning_that_exhausts_tokens_is_an_error(monkeypatch):
    monkeypatch.setattr(clients.httpx, "stream", fake_stream(
        [chunk({"reasoning": "a"}), chunk({"reasoning": "b"}, "length")], {}))
    with pytest.raises(LLMError, match="reasoning"):
        client().complete("hi")


def test_empty_answer_is_an_error(monkeypatch):
    monkeypatch.setattr(clients.httpx, "stream", fake_stream([chunk(finish="stop")], {}))
    with pytest.raises(LLMError, match="no text"):
        client().complete("hi")


def test_prompt_as_argument():
    import shutil

    import pytest

    from localtranscriptor.llm.clients import ProcessClient

    if not shutil.which("echo"):
        pytest.skip("no echo")
    c = ProcessClient(["echo", "-n", "{prompt}"], "echo")
    assert not c.stdin_prompt
    assert "".join(c.stream("hola & adiós")) == "hola & adiós"


def test_model_list_parsing():
    from localtranscriptor.llm.backends import _parse_model_list

    out = "Available models:\n  gemini-4-neon-xhigh\n  - gemini-3.8-flash-high (fast)\n\n"
    assert _parse_model_list(out, "agy") == ["gemini-4-neon-xhigh", "gemini-3.8-flash-high"]
    assert _parse_model_list("OpenAI Chat: gpt-4o (aliases: 4o)\n", "llm") == ["gpt-4o"]


def test_prompt_as_file(tmp_path, monkeypatch):
    import glob
    import os

    import pytest

    from localtranscriptor.llm import clients

    if os.name == "nt":
        pytest.skip("shell script")
    fake = tmp_path / "fakecli"
    # prints the file named in the instruction, like an agent that reads it
    fake.write_text('#!/bin/sh\ncat "$(echo "$2" | sed -n \'s/^Read the file \\([^ ]*\\)\\. .*/\\1/p\')"\n')
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    c = clients.ProcessClient(["fakecli", "-p", "{prompt_file}"], "fake")
    assert c.file_prompt and not c.stdin_prompt and not c.arg_prompt
    before = set(glob.glob(os.path.join(clients.tempfile.gettempdir(), "local-transcriptor-*")))
    assert "".join(c.stream("x" * 300_000 + " & fin")).endswith(" & fin")  # no size limit
    assert set(glob.glob(os.path.join(clients.tempfile.gettempdir(), "local-transcriptor-*"))) == before
