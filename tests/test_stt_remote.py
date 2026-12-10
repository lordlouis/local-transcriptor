"""Server/API speech engine: request shape, key lookup, fallback and the "auto" migration."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import numpy as np
import pytest

from localtranscriptor.config import AppConfig, STTConfig
from localtranscriptor.stt import engines, remote

SILENCE = np.zeros(1600, dtype=np.int16).tobytes()


@pytest.fixture
def server():
    seen = {}

    class H(BaseHTTPRequestHandler):
        status = 200

        def do_POST(self):  # noqa: N802
            body = self.rfile.read(int(self.headers["Content-Length"]))
            seen.update(auth=self.headers.get("Authorization"), body=body)
            self.send_response(H.status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            out = {"text": " hola "} if H.status == 200 else {"error": {"message": "invalid key"}}
            self.wfile.write(json.dumps(out).encode())

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}/v1/audio/transcriptions", seen, H
    srv.shutdown()


def test_sends_key_and_model(server):
    url, seen, _h = server
    eng = engines.RemoteWhisper(url, "es", "sk-123", "whisper-large-v3-turbo")
    assert eng.transcribe(SILENCE).text == "hola"
    assert seen["auth"] == "Bearer sk-123"
    assert b'name="model"\r\n\r\nwhisper-large-v3-turbo' in seen["body"]
    assert b'name="language"\r\n\r\nes' in seen["body"]


def test_no_key_no_header(server):
    url, seen, _h = server
    engines.RemoteWhisper(url, "").transcribe(SILENCE)
    assert seen["auth"] is None


def test_error_message(server):
    url, _seen, h = server
    h.status = 401
    with pytest.raises(engines.RemoteError, match="401: invalid key"):
        engines.test_remote(url, "bad", "m")


def test_fallback_to_local():
    class Local(engines.STTEngine):
        def transcribe(self, pcm, language=None, prompt=""):
            return engines.STTResult("local", 0, 0)

    dead = engines.RemoteWhisper("http://127.0.0.1:9/v1/audio/transcriptions", "")
    eng = engines.FallbackEngine(dead, Local)
    assert eng.transcribe(SILENCE).text == "local"

    def missing():
        raise engines.ModelMissing("x")

    eng = engines.FallbackEngine(engines.RemoteWhisper("http://127.0.0.1:9/v1/audio/transcriptions", ""), missing)
    with pytest.raises(engines.RemoteError):
        eng.transcribe(SILENCE)


def test_resolve_key(monkeypatch):
    monkeypatch.setenv("MY_STT_KEY", "abc")
    assert remote.resolve_key("MY_STT_KEY") == "abc"
    assert remote.resolve_key("gsk_literal-Key") == "gsk_literal-Key"
    assert remote.resolve_key("") == ""


def test_model_default():
    assert remote.model_for(STTConfig(remote_provider="groq")) == "whisper-large-v3-turbo"
    assert remote.model_for(STTConfig(remote_provider="local-server")) == "whisper"
    assert remote.model_for(STTConfig(remote_provider="openai", remote_model="whisper-1")) == "whisper-1"


def test_migrate_auto(monkeypatch):
    monkeypatch.setattr(engines.RemoteWhisper, "is_alive", staticmethod(lambda url: True))
    c = STTConfig(backend="auto")
    assert remote.migrate_auto(c) and c.backend == "remote" and c.remote_provider == "local-server"
    assert not remote.migrate_auto(c)
    monkeypatch.setattr(engines.RemoteWhisper, "is_alive", staticmethod(lambda url: False))
    c = STTConfig(backend="auto")
    assert remote.migrate_auto(c) and c.backend == "local"


def test_create_engine_remote():
    cfg = AppConfig()
    cfg.stt.backend, cfg.stt.remote_provider = "remote", "groq"
    eng = engines.create_engine(cfg)
    assert isinstance(eng, engines.FallbackEngine) and eng.primary.model == "whisper-large-v3-turbo"
    cfg.stt.fallback_local = False
    assert isinstance(engines.create_engine(cfg), engines.RemoteWhisper)
