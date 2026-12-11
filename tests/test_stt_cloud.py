"""Cloud speech services: request shapes (and the vocabulary in each one), keys and engine choice."""
from __future__ import annotations

import json

import httpx
import numpy as np

from localtranscriptor.config import AppConfig, STTConfig
from localtranscriptor.stt import cloud, engines, remote

PCM = np.zeros(16000, dtype=np.int16).tobytes()
TERMS = ["Kubernetes", "Ghiberti"]


def _mock(eng, answer: dict):
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, json=answer)

    eng.client = httpx.Client(transport=httpx.MockTransport(handler), headers=eng.client.headers)
    return seen


def test_gemini_dedicated_model_gets_language_and_vocabulary():
    p = remote.provider("gemini")
    eng = engines.remote_engine(p, p.url, "AIza-test", "gemini-transcribe-1", "es", terms=lambda: TERMS)
    seen = _mock(eng, {"steps": [{"content": [{"type": "text", "text": " Hola, Ghiberti. "}]}]})
    assert eng.transcribe(PCM).text == "Hola, Ghiberti."
    req = seen[0]
    body = json.loads(req.content)
    assert req.url.path.endswith("/v1beta/interactions") and req.headers["x-goog-api-key"] == "AIza-test"
    assert body["model"] == "gemini-transcribe-1" and body["input"][0]["mime_type"] == "audio/wav"
    tc = body["generation_config"]["transcription_config"]
    assert tc == {"language_codes": ["es"], "custom_vocabulary": TERMS}


def test_gemini_general_model_is_told_to_transcribe_only():
    p = remote.provider("gemini")
    eng = engines.remote_engine(p, p.url, "k", "gemini-2.5-flash-lite", "es", terms=lambda: TERMS)
    seen = _mock(eng, {"candidates": [{"content": {"parts": [{"text": "Hola"}]}}]})
    assert eng.transcribe(PCM).text == "Hola"
    req = seen[0]
    body = json.loads(req.content)
    assert req.url.path.endswith("/models/gemini-2.5-flash-lite:generateContent")
    audio, text = body["contents"][0]["parts"]
    assert audio["inlineData"]["mimeType"] == "audio/wav"
    assert "word for word" in text["text"] and "Spanish" in text["text"] and "Ghiberti" in text["text"]
    assert cloud.GeminiSTT.text_of({}) == ""  # no speech: no candidates


def test_deepgram_sends_wav_and_key_terms():
    p = remote.provider("deepgram")
    eng = engines.remote_engine(p, p.url, "dg-key", "nova-3", "es", terms=lambda: TERMS)
    seen = _mock(eng, {"results": {"channels": [{"alternatives": [{"transcript": "hola Kubernetes"}]}]}})
    assert eng.transcribe(PCM).text == "hola Kubernetes"
    req = seen[0]
    assert req.headers["Authorization"] == "Token dg-key" and req.headers["Content-Type"] == "audio/wav"
    assert req.content[:4] == b"RIFF"
    q = req.url.params
    assert q["model"] == "nova-3" and q["language"] == "es" and q.get_list("keyterm") == TERMS


def test_mistral_gets_the_terms_as_context_bias():
    p = remote.provider("mistral")
    eng = engines.remote_engine(p, p.url, "m-key", "voxtral-mini-transcribe-3", "es", terms=lambda: TERMS)
    seen = _mock(eng, {"text": "hola"})
    assert eng.transcribe(PCM, prompt="En esta conversación se habló de Kubernetes.").text == "hola"
    body = seen[0].content
    assert body.count(b'name="context_bias"') == 2 and b'name="prompt"' not in body


def test_listed_services_use_their_own_url_and_usual_key_variable(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "from-env")
    c = STTConfig(backend="remote", remote_provider="gemini", remote_url="http://127.0.0.1:8181/v1/audio/transcriptions")
    assert remote.url_for(c) == remote.provider("gemini").url  # an old URL saved in the config is ignored
    assert remote.key_for(c) == "from-env"
    c.remote_api_key = "pasted"
    assert remote.key_for(c) == "pasted"
    c.remote_provider = "custom"
    assert remote.url_for(c) == "http://127.0.0.1:8181/v1/audio/transcriptions"


def test_create_engine_for_each_kind():
    cfg = AppConfig()
    cfg.vocabulary = "Kubernetes\nGhiberti: cliente"
    cfg.stt.backend, cfg.stt.fallback_local = "remote", False
    for pid, kind in (("gemini", cloud.GeminiSTT), ("deepgram", cloud.DeepgramSTT), ("groq", engines.RemoteWhisper)):
        cfg.stt.remote_provider = pid
        eng = engines.create_engine(cfg)
        assert isinstance(eng, kind)
        assert eng.terms() == TERMS  # every term, without definitions
    assert STTConfig().remote_provider == "groq"  # the first choice offered has a free plan


def test_errors_are_readable_also_when_wrapped_in_a_list():
    p = remote.provider("gemini")
    eng = engines.remote_engine(p, p.url, "bad", "gemini-transcribe-1", "es")
    eng.client = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(
        400, json=[{"error": {"code": 400, "message": "API key not valid. Please pass a valid API key."}}])))
    try:
        eng.transcribe(PCM)
    except engines.RemoteError as exc:
        assert "API key not valid" in str(exc)
    else:
        raise AssertionError("no error")
