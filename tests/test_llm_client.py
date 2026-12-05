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
