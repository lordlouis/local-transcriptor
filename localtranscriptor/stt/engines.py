"""Speech-to-text engines.

* ``OpenVINOWhisper``: Whisper loaded in this process on NPU/GPU/CPU.
* ``RemoteWhisper``: any OpenAI-compatible ``/v1/audio/transcriptions`` endpoint
  (for example a Whisper server shared with other apps).

Both are thread-safe: inference calls are serialized because the NPU only runs
one request at a time.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass

import httpx
import numpy as np

from ..audio.capture import to_wav_bytes
from ..config import AppConfig
from ..hardware import detect
from ..i18n import tr as _


@dataclass
class STTResult:
    text: str
    seconds: float
    audio_seconds: float


class STTEngine:
    name = "STT"
    device = "?"

    def transcribe(self, pcm: bytes, language: str | None = None) -> STTResult:  # pragma: no cover
        raise NotImplementedError

    def close(self) -> None:
        pass


class OpenVINOWhisper(STTEngine):
    def __init__(self, model_path: str, device: str = "AUTO", language: str = "es"):
        import openvino_genai as ov_genai

        hw = detect()
        candidates = [hw.best_stt_device(device)]
        for d in ("NPU", "GPU", "CPU"):
            if d not in candidates and d in hw.ov_devices:
                candidates.append(d)
        last_exc: Exception | None = None
        for dev in candidates:
            try:
                t0 = time.time()
                self.pipe = ov_genai.WhisperPipeline(model_path, device=dev)
                self.device = dev
                self.load_seconds = time.time() - t0
                break
            except Exception as exc:  # noqa: BLE001 - try the next device
                last_exc = exc
        else:
            raise RuntimeError(_("Could not load Whisper on {devices}: {error}", devices=candidates, error=last_exc))
        self.language = language
        self.name = f"Whisper OpenVINO ({self.device})"
        self._lock = threading.Lock()
        # Warm-up: the first NPU inference compiles kernels.
        try:
            self.transcribe(np.zeros(16000, dtype=np.int16).tobytes())
        except Exception:  # noqa: BLE001
            pass

    def transcribe(self, pcm: bytes, language: str | None = None) -> STTResult:
        audio = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
        lang = language or self.language
        with self._lock:
            cfg = self.pipe.get_generation_config()
            cfg.task = "transcribe"
            if lang:
                cfg.language = f"<|{lang}|>"
            t0 = time.time()
            res = self.pipe.generate(audio.tolist(), cfg)
            dt = time.time() - t0
        text = res.texts[0] if hasattr(res, "texts") else str(res)
        return STTResult(text.strip(), dt, len(audio) / 16000)


class RemoteWhisper(STTEngine):
    def __init__(self, url: str, language: str = "es"):
        self.url = url
        self.language = language
        self.client = httpx.Client(timeout=httpx.Timeout(60.0, connect=3.0))
        self.name = _("Remote STT service")
        self.device = url.split("/")[2] if "//" in url else url
        self._lock = threading.Lock()

    @staticmethod
    def is_alive(url: str) -> bool:
        base = url.split("/v1/")[0]
        try:
            r = httpx.get(base + "/docs", timeout=1.5)
            return r.status_code < 500
        except httpx.HTTPError:
            return False

    def transcribe(self, pcm: bytes, language: str | None = None) -> STTResult:
        t0 = time.time()
        with self._lock:
            r = self.client.post(
                self.url,
                files={"file": ("audio.wav", to_wav_bytes(pcm), "audio/wav")},
                data={"model": "whisper", **({"language": lang} if (lang := language or self.language) else {})},
            )
        r.raise_for_status()
        return STTResult(r.json().get("text", "").strip(), time.time() - t0, len(pcm) / 32000)

    def close(self) -> None:
        self.client.close()


class ModelMissing(FileNotFoundError):
    """The Whisper model is not downloaded (the UI offers to download it)."""


def create_engine(app_cfg: AppConfig) -> STTEngine:
    from ..models import whisper_path, whisper_ready

    cfg = app_cfg.stt
    if cfg.backend == "remote" or (cfg.backend == "auto" and RemoteWhisper.is_alive(cfg.remote_url)):
        eng = RemoteWhisper(cfg.remote_url, cfg.language)
        if cfg.backend == "auto":
            eng.name = _("Shared STT service")
        return eng
    if not whisper_ready(app_cfg):
        raise ModelMissing(str(whisper_path(app_cfg)))
    return OpenVINOWhisper(str(whisper_path(app_cfg)), cfg.device, cfg.language)


# Typical Whisper hallucinations on silence/noise.
_HALLUCINATIONS = {
    "subtítulos realizados por la comunidad de amara.org",
    "gracias por ver el video",
    "gracias por ver el vídeo",
    "suscríbete",
    "¡suscríbete!",
    "...",
    "you",
    "thank you.",
    "thanks for watching!",
    "thank you for watching.",
    "please subscribe.",
}


def clean_text(text: str) -> str:
    t = text.strip()
    if t.lower().strip(" .!¡") in {h.strip(" .!¡") for h in _HALLUCINATIONS}:
        return ""
    return t
