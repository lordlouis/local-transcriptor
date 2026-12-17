"""The OpenAI-compatible endpoint: multipart upload, formats, local-only guard."""
from __future__ import annotations

import io
import wave

import httpx
import numpy as np
import pytest

pytest.importorskip("av")


def _wav() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(44100)
        w.writeframes((np.random.default_rng(0).normal(0, 3000, 44100 * 2 * 2)).astype(np.int16).tobytes())
    return buf.getvalue()


@pytest.fixture()
def server():
    from localtranscriptor.server import TranscriptionServer
    from localtranscriptor.stt.engines import STTResult

    calls = []

    def transcribe(pcm, language, prompt):
        calls.append((len(pcm), language, prompt))
        return STTResult("hola mundo", 0.1, len(pcm) / 32000)

    s = TranscriptionServer(0, transcribe)
    yield s, calls
    s.close()


def test_transcriptions(server):
    s, calls = server
    r = httpx.post(s.url + "/audio/transcriptions", files={"file": ("a.wav", _wav(), "audio/wav")},
                   data={"model": "whisper-1", "language": "es", "prompt": "EBComm"})
    assert r.status_code == 200 and r.json() == {"text": "hola mundo"}
    assert calls == [(64000, "es", "EBComm")]  # 2 s resampled to 16 kHz mono
    r = httpx.post(s.url + "/audio/transcriptions", files={"file": ("a.wav", _wav())},
                   data={"response_format": "text"})
    assert r.text == "hola mundo\n"
    r = httpx.post(s.url + "/audio/transcriptions", files={"file": ("a.wav", _wav())},
                   data={"response_format": "verbose_json"})
    assert r.json()["duration"] == 2.0
    assert httpx.post(s.url + "/audio/transcriptions", files={"file": ("a.wav", _wav())},
                      data={"response_format": "srt"}).status_code == 400
    assert httpx.post(s.url + "/audio/transcriptions", files={"file": ("a.txt", b"not audio")}).status_code == 400
    assert httpx.get(s.url + "/models").json()["data"][0]["id"] == "whisper-1"


def test_refuses_web_pages(server):
    s, calls = server
    r = httpx.post(s.url + "/audio/transcriptions", files={"file": ("a.wav", _wav())},
                   headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    assert httpx.get(s.url + "/models", headers={"Host": "evil.example"}).status_code == 403
    assert not calls


def test_points_at():
    from localtranscriptor.server import points_at

    assert points_at("http://127.0.0.1:8182/v1/audio/transcriptions", 8182)
    assert points_at("http://localhost:8182/v1", 8182)
    assert not points_at("http://127.0.0.1:8181/v1/audio/transcriptions", 8182)
    assert not points_at("https://api.openai.com/v1/audio/transcriptions", 443 + 1)


def test_token_is_required_when_set():
    from localtranscriptor.server import TranscriptionServer
    from localtranscriptor.stt.engines import STTResult

    calls = []
    s = TranscriptionServer(0, lambda pcm, lang, prompt: calls.append(1) or STTResult("ok", 0.1, 1.0), token="s3cret")
    try:
        files = {"file": ("a.wav", _wav())}
        assert httpx.post(s.url + "/audio/transcriptions", files=files).status_code == 401
        assert httpx.post(s.url + "/audio/transcriptions", files=files,
                          headers={"Authorization": "Bearer wrong"}).status_code == 401
        assert httpx.get(s.url + "/models").status_code == 401
        assert not calls
        assert httpx.get(s.url.removesuffix("/v1") + "/health").status_code == 200  # liveness stays open
        r = httpx.post(s.url + "/audio/transcriptions", files=files, headers={"Authorization": "Bearer s3cret"})
        assert r.status_code == 200 and r.json() == {"text": "ok"} and calls == [1]
    finally:
        s.close()


def test_concurrent_uploads_are_limited():
    import threading

    from localtranscriptor.server import TranscriptionServer
    from localtranscriptor.stt.engines import STTResult

    release = threading.Event()

    def slow(pcm, lang, prompt):
        release.wait(10)
        return STTResult("ok", 0.1, 1.0)

    s = TranscriptionServer(0, slow, max_concurrent=1)
    try:
        first = {}
        t = threading.Thread(target=lambda: first.update(r=httpx.post(
            s.url + "/audio/transcriptions", files={"file": ("a.wav", _wav())}, timeout=20)))
        t.start()
        for _ in range(100):  # wait until the first upload holds the only slot
            if s.httpd.RequestHandlerClass.slots._value == 0:
                break
            threading.Event().wait(0.05)
        r = httpx.post(s.url + "/audio/transcriptions", files={"file": ("a.wav", _wav())}, timeout=20)
        assert r.status_code == 429 and r.headers["Retry-After"]
        release.set()
        t.join(20)
        assert first["r"].status_code == 200
        r = httpx.post(s.url + "/audio/transcriptions", files={"file": ("a.wav", _wav())}, timeout=20)
        assert r.status_code == 200  # the slot was given back
    finally:
        release.set()
        s.close()
