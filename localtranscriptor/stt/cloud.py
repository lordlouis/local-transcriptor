"""Cloud speech-to-text services that do not speak OpenAI's ``/v1/audio/transcriptions``.

Each one takes the same 16 kHz mono PCM as the other engines and the user's vocabulary:
Gemini reads it in its instructions, Deepgram as ``keyterm`` parameters.
"""
from __future__ import annotations

import base64
import threading
import time
from typing import Callable

import httpx

from ..audio.capture import to_wav_bytes
from ..i18n import tr as _
from .engines import RemoteError, STTEngine, STTResult, _error_text

_LANG_NAMES = {"es": "Spanish", "en": "English", "pt": "Portuguese", "fr": "French", "de": "German",
               "it": "Italian"}


class _CloudEngine(STTEngine):
    def __init__(self, url: str, api_key: str, model: str, language: str = "es", name: str = "",
                 terms: Callable[[], list[str]] = list):
        self.url, self.model, self.language = url, model, language
        self.terms = terms  # read on each phrase, so a vocabulary edited in Preferences applies at once
        self.name = name or self.__class__.__name__
        self.device = url.split("/")[2] if "//" in url else url
        self.client = httpx.Client(timeout=httpx.Timeout(60.0, connect=5.0), headers=self._headers(api_key))
        self._lock = threading.Lock()

    def _headers(self, api_key: str) -> dict:  # pragma: no cover - each service
        raise NotImplementedError

    def _check(self, r: httpx.Response) -> dict:
        if r.status_code >= 400:
            raise RemoteError(_("The service answered {code}: {body}", code=r.status_code, body=_error_text(r)))
        try:
            return r.json()
        except ValueError as exc:
            raise RemoteError(_("The service answered something that is not JSON")) from exc

    def close(self) -> None:
        self.client.close()


class GeminiSTT(_CloudEngine):
    """Google Gemini API with an AI Studio key.

    ``gemini-transcribe-*`` models are made for this: the ``interactions`` endpoint with a
    transcription config (languages and custom vocabulary). Other models (Flash, Flash-Lite) are
    general ones: the audio goes inline in ``generateContent`` with instructions to write the
    words as said, nothing else.
    """

    REVISION = "2026-05-20"

    def _headers(self, api_key: str) -> dict:
        return {"x-goog-api-key": api_key} if api_key else {}

    @property
    def dedicated(self) -> bool:
        return "transcribe" in self.model

    def instructions(self, language: str | None) -> str:
        lang = _LANG_NAMES.get(language or "", "")
        text = ("Transcribe the speech in this audio" + (f" (it is in {lang})" if lang else "") + ", word for word, "
                "in its original language. Do not translate, summarize, correct or comment. Write only the "
                "transcript as plain text, without timestamps or speaker labels. If there is no speech, write "
                "nothing.")
        terms = self.terms()
        if terms:
            text += (" These names and terms may be said; when you hear them, spell them exactly like this: "
                     + ", ".join(terms) + ".")
        return text

    def request(self, wav: bytes, language: str | None) -> tuple[str, dict, dict]:
        b64 = base64.b64encode(wav).decode()
        base = self.url.rstrip("/")
        if self.dedicated:
            tc: dict = {}
            if language:
                tc["language_codes"] = [language]
            terms = self.terms()
            if terms:
                tc["custom_vocabulary"] = terms[:1000]
            body = {"model": self.model, "input": [{"type": "audio", "data": b64, "mime_type": "audio/wav"}],
                    "generation_config": {"transcription_config": tc}}
            return base + "/interactions", body, {"Api-Revision": self.REVISION}
        body = {"contents": [{"parts": [{"inlineData": {"mimeType": "audio/wav", "data": b64}},
                                        {"text": self.instructions(language)}]}],
                "generationConfig": {"temperature": 0}}
        return f"{base}/models/{self.model}:generateContent", body, {}

    @staticmethod
    def text_of(data: dict) -> str:
        if "steps" in data or "output_text" in data:  # interactions
            if data.get("output_text"):
                return str(data["output_text"])
            out = []
            for step in data.get("steps") or []:
                for c in step.get("content") or []:
                    if isinstance(c, dict) and c.get("text"):
                        out.append(c["text"])
            return "".join(out)
        parts = ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
        return "".join(p.get("text", "") for p in parts if not p.get("thought"))

    def transcribe(self, pcm: bytes, language: str | None = None, prompt: str = "") -> STTResult:
        t0 = time.time()
        url, body, headers = self.request(to_wav_bytes(pcm), language or self.language)
        with self._lock:
            r = self.client.post(url, json=body, headers=headers)
        return STTResult(self.text_of(self._check(r)).strip(), time.time() - t0, len(pcm) / 32000)


class DeepgramSTT(_CloudEngine):
    """Deepgram pre-recorded API: the WAV as the body, options and ``keyterm`` in the query."""

    URL = "https://api.deepgram.com/v1/listen"

    def _headers(self, api_key: str) -> dict:
        return {"Authorization": f"Token {api_key}"} if api_key else {}

    def params(self, language: str | None) -> list[tuple[str, str]]:
        p = [("model", self.model), ("smart_format", "true"), ("punctuate", "true")]
        p.append(("language", language) if language else ("detect_language", "true"))
        p += [("keyterm", t) for t in self.terms()[:100]]
        return p

    def transcribe(self, pcm: bytes, language: str | None = None, prompt: str = "") -> STTResult:
        t0 = time.time()
        with self._lock:
            r = self.client.post(self.URL, params=self.params(language or self.language), content=to_wav_bytes(pcm),
                                 headers={"Content-Type": "audio/wav"})
        data = self._check(r)
        try:
            text = data["results"]["channels"][0]["alternatives"][0]["transcript"]
        except (KeyError, IndexError, TypeError):
            text = ""
        return STTResult(text.strip(), time.time() - t0, len(pcm) / 32000)
