"""OpenAI-compatible transcription endpoint, so other programs can use the app's Whisper.

Listens on 127.0.0.1 only. Routes:

* ``POST /v1/audio/transcriptions`` (multipart: ``file``, optional ``language``, ``prompt``,
  ``response_format`` = json | text | verbose_json, ``model`` is accepted and ignored)
* ``GET /v1/models``, ``GET /health`` (and ``/docs``, which some clients probe)

Requests share the engine with dictation and meetings (one at a time on the NPU).

Optional key: with ``token`` set, every route but ``/health`` needs ``Authorization: Bearer
<token>`` (what OpenAI clients send as their API key), so other users or sandboxed programs
on the same computer cannot use it. At most ``max_concurrent`` uploads are read and decoded
at once; more get 429 instead of each holding up to MAX_BODY in memory.
"""
from __future__ import annotations

import hmac
import json
import threading
import time
from email.parser import BytesParser
from email.policy import HTTP
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from . import __version__

MAX_BODY = 500 * 1024 * 1024  # 500 MB: an hour of video is usually less
MODEL_ID = "whisper-1"
MAX_CONCURRENT = 2  # uploads read/decoded at once (transcription itself is one at a time anyway)
_LOCAL_HOSTS = ("127.0.0.1", "localhost", "[::1]")


def parse_multipart(content_type: str, body: bytes) -> tuple[dict[str, str], tuple[str, bytes] | None]:
    """(text fields, (file name, file bytes) or None)."""
    msg = BytesParser(policy=HTTP).parsebytes(b"Content-Type: " + content_type.encode("latin-1") + b"\r\n\r\n" + body)
    fields, upload = {}, None
    if not msg.is_multipart():
        return fields, None
    for part in msg.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        data = part.get_payload(decode=True) or b""
        if name == "file":
            upload = (part.get_filename() or "audio", data)
        else:
            fields[name] = data.decode("utf-8", "replace").strip()
    return fields, upload


def points_at(url: str, port: int) -> bool:
    """True if ``url`` is this same endpoint (the remote engine would call itself)."""
    u = urlparse(url)
    return (u.hostname or "") in ("127.0.0.1", "localhost", "::1", "0.0.0.0") and (u.port or 80) == port


class _Handler(BaseHTTPRequestHandler):
    server_version = f"local-transcriptor/{__version__}"
    protocol_version = "HTTP/1.1"
    transcribe = None  # set per server: (pcm bytes, language, prompt) -> STTResult
    token = ""  # set per server: required as "Authorization: Bearer <token>" when not empty
    slots: threading.BoundedSemaphore | None = None  # set per server: concurrent uploads

    def log_message(self, fmt, *args):  # quieter than the default (one line per request to stderr)
        pass

    def _send(self, code: int, body: bytes | str | dict, ctype: str = "application/json") -> None:
        if isinstance(body, dict):
            body = json.dumps(body, ensure_ascii=False)
        if isinstance(body, str):
            body = body.encode("utf-8")
            ctype += "; charset=utf-8" if "charset" not in ctype else ""
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _error(self, code: int, message: str) -> None:
        # Read a small unread body first: closing a socket with data still unread makes Windows reset the
        # connection, and the client then sees a broken connection instead of this answer.
        size = int(self.headers.get("Content-Length") or 0) if not getattr(self, "_body_read", False) else 0
        if 0 < size <= 8 * 1024 * 1024:
            self.rfile.read(size)
        elif size:
            self.close_connection = True
        self._send(code, {"error": {"message": message, "type": "invalid_request_error" if code < 500
                                    else "server_error"}})

    def _allowed(self) -> bool:
        self._body_read = False  # one handler serves every request of a kept-alive connection
        # Only programs on this computer: refuse web pages (they send Origin) and DNS rebinding (Host).
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        if host and host not in _LOCAL_HOSTS:
            self._error(403, "only local requests are accepted")
            return False
        if self.headers.get("Origin"):
            self._error(403, "requests from web pages are not accepted")
            return False
        if self.token and urlparse(self.path).path.rstrip("/") != "/health":
            auth = self.headers.get("Authorization") or ""
            given = auth[7:].strip() if auth[:7].lower() == "bearer " else ""
            if not hmac.compare_digest(given.encode(), self.token.encode()):
                self._error(401, "a valid API key is required (Authorization: Bearer …)")
                return False
        return True

    def do_GET(self):  # noqa: N802 - http.server API
        if not self._allowed():
            return
        path = urlparse(self.path).path.rstrip("/")
        if path in ("/v1/models", "/models"):
            self._send(200, {"object": "list", "data": [{"id": MODEL_ID, "object": "model", "owned_by": "local"}]})
        elif path in ("/health", "/docs", ""):
            self._send(200, {"status": "ok", "app": "local-transcriptor", "version": __version__})
        else:
            self._error(404, "not found")

    def do_POST(self):  # noqa: N802 - http.server API
        if not self._allowed():
            return
        if urlparse(self.path).path.rstrip("/") not in ("/v1/audio/transcriptions", "/audio/transcriptions"):
            self._error(404, "not found")
            return
        size = int(self.headers.get("Content-Length") or 0)
        if size <= 0 or size > MAX_BODY:
            self._error(413 if size else 411, "the file is too large" if size else "Content-Length is required")
            return
        slots = type(self).slots
        if slots is not None and not slots.acquire(blocking=False):
            self.close_connection = True
            self.send_response(429)
            self.send_header("Retry-After", "5")
            body = json.dumps({"error": {"message": "too many requests at once; retry shortly",
                                         "type": "rate_limit_error"}}).encode()
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
            return
        try:
            self._transcribe_upload(size)
        finally:
            if slots is not None:
                slots.release()

    def _transcribe_upload(self, size: int) -> None:
        body = self.rfile.read(size)
        self._body_read = True
        fields, upload = parse_multipart(self.headers.get("Content-Type", ""), body)
        if not upload or not upload[1]:
            self._error(400, "send the audio as the multipart field 'file'")
            return
        fmt = fields.get("response_format", "json") or "json"
        if fmt not in ("json", "text", "verbose_json"):
            self._error(400, f"response_format '{fmt}' is not supported (json, text, verbose_json)")
            return
        from .audio.decode import DecodeError, decode_all

        try:
            pcm = decode_all(upload[1])
        except DecodeError as exc:
            self._error(400, f"the file could not be decoded: {exc}")
            return
        try:
            res = type(self).transcribe(pcm.tobytes(), fields.get("language") or None, fields.get("prompt", ""))
        except Exception as exc:  # noqa: BLE001
            self._error(503, str(exc) or type(exc).__name__)
            return
        if fmt == "text":
            self._send(200, res.text + "\n", "text/plain")
        elif fmt == "verbose_json":
            self._send(200, {"task": "transcribe", "language": fields.get("language", ""),
                             "duration": round(len(pcm) / 16000, 2), "text": res.text,
                             "segments": [{"id": 0, "start": 0.0, "end": round(len(pcm) / 16000, 2),
                                           "text": res.text}]})
        else:
            self._send(200, {"text": res.text})


class TranscriptionServer:
    def __init__(self, port: int, transcribe, token: str = "", max_concurrent: int = MAX_CONCURRENT):
        handler = type("Handler", (_Handler,), {"transcribe": staticmethod(transcribe), "token": token.strip(),
                                                "slots": threading.BoundedSemaphore(max(1, max_concurrent))})
        self.httpd = ThreadingHTTPServer(("127.0.0.1", port), handler)  # OSError if the port is taken
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        self.token = token.strip()
        self.url = f"http://127.0.0.1:{self.port}/v1"
        self._thread = threading.Thread(target=self.httpd.serve_forever, name="api", daemon=True)
        self._thread.start()
        self.started = time.time()

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
