"""Speech-to-text engines.

* ``OpenVINOWhisper``: Whisper loaded in this process on NPU/GPU/CPU.
* ``RemoteWhisper``: any OpenAI-compatible ``/v1/audio/transcriptions`` endpoint
  (a Whisper server shared with other apps, or a cloud API; presets in remote.py).
* ``FallbackEngine``: the remote one, with local Whisper when it fails.

Both are thread-safe: inference calls are serialized because the NPU only runs
one request at a time.
"""
from __future__ import annotations

import platform
import subprocess
import sys
import tempfile
import threading
import re
import time
import zlib
from dataclasses import dataclass, field
from pathlib import Path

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
    notes: list[str] = field(default_factory=list)  # what was fixed or retried, for the session log


class STTEngine:
    name = "STT"
    device = "?"

    def transcribe(self, pcm: bytes, language: str | None = None, prompt: str = "") -> STTResult:  # pragma: no cover
        raise NotImplementedError

    def close(self) -> None:
        pass


def _device_properties(device: str) -> dict:
    # ARM CPUs (Apple Silicon) default to fp16 inference, and Whisper then loops on one
    # token ("Hello world!!!!!!…"). Keep it in f32 there.
    if device == "CPU" and platform.machine().lower() in ("arm64", "aarch64"):
        return {"INFERENCE_PRECISION_HINT": "f32"}
    return {}


def compile_cache_dir(model_path: str | None = None, device: str | None = None) -> Path:
    """<data>/openvino-cache/<model>-<device>: one folder each, so stale blobs can be removed."""
    from ..config import DATA_DIR

    root = DATA_DIR / "openvino-cache"
    return root / f"{Path(model_path).name}-{device}" if model_path and device else root


def _clean_cache(cache: Path, before: float | None = None) -> None:
    """Remove compiled blobs: the old flat layout (one folder for everything, up to ~2 GB per
    compile kept forever), or this folder's files older than ``before`` (left by a recompile)."""
    root = compile_cache_dir()
    targets = [p for p in root.glob("*") if p.is_file()]  # flat layout of 0.2.x
    if before is not None:
        targets += [p for p in cache.glob("*") if p.is_file() and p.stat().st_mtime < before]
    for p in targets:
        try:
            p.chmod(0o600)  # OpenVINO writes them read-only
            p.unlink()
        except OSError:
            pass


_COMPILE = (
    "import sys, openvino_genai as g; "
    "g.WhisperPipeline(sys.argv[1], device=sys.argv[2], CACHE_DIR=sys.argv[3])"
)


def _precompile(model_path: str, device: str, on_status=None) -> None:
    """Load the model for the NPU/GPU once in a child process, filling the compile cache.

    Compiling takes about two minutes on the NPU and OpenVINO holds Python's GIL the
    whole time: done in this process, the window would freeze. The child takes ~3 s
    when the cache is valid and compiles when it is not (new model, driver or
    OpenVINO), so this process then always loads from the cache (~2 s).
    """
    cache = compile_cache_dir(model_path, device)
    cache.mkdir(parents=True, exist_ok=True)
    _clean_cache(cache)
    started = time.time()
    with tempfile.TemporaryFile("w+") as err:
        # Plain python, also on Windows: compiling needs no window.
        proc = subprocess.Popen([sys.executable, "-c", _COMPILE, model_path, device, str(cache)],
                                stdout=subprocess.DEVNULL, stderr=err, text=True, **_no_window())
        t0 = time.time()
        while True:
            try:
                proc.wait(timeout=1)
                break
            except subprocess.TimeoutExpired:
                elapsed = int(time.time() - t0)
                if elapsed > 900:
                    proc.kill()
                    raise RuntimeError(_("Preparing Whisper for the {device} took too long", device=device))
                # A cache hit ends before this: ~3 s on the NPU, ~20 s on an integrated GPU.
                if on_status and elapsed >= (5 if device == "NPU" else 35):
                    on_status(_("Preparing Whisper for the {device}: about 2 minutes, only after installing "
                                "or updating · {elapsed}", device=device_label(device, detect().ov_devices),
                                elapsed=f"{elapsed // 60}:{elapsed % 60:02d}"))
        if proc.returncode != 0:
            err.seek(0)
            lines = err.read().strip().splitlines()
            raise RuntimeError(lines[-1] if lines else f"exit {proc.returncode}")
        if any(p.stat().st_mtime >= started for p in cache.glob("*.blob")):
            _clean_cache(cache, before=started - 1)  # it compiled: the previous blobs are stale


def _no_window() -> dict:
    if sys.platform == "win32":
        return {"creationflags": subprocess.CREATE_NO_WINDOW}
    return {}


class OpenVINOWhisper(STTEngine):
    def __init__(self, model_path: str, device: str = "AUTO", language: str = "es", on_status=None,
                 reason: str = ""):
        import locale

        import openvino_genai as ov_genai

        # Qt switches LC_NUMERIC to the user's locale (es_MX: decimal comma). A Whisper compiled
        # under it misses the compile cache, and on the NPU it then writes only commas (",,,,").
        # app.py resets it after creating the QApplication; done here too, for any other caller.
        locale.setlocale(locale.LC_NUMERIC, "C")
        hw = detect()
        candidates = [device if device != "AUTO" else hw.best_stt_device(device)]
        for d in ("NPU", integrated_gpu(hw.ov_devices) or "GPU", "CPU"):
            if d not in candidates and d in hw.ov_devices:
                candidates.append(d)
        last_exc: Exception | None = None
        for dev in candidates:
            try:
                t0 = time.time()
                accel = dev != "CPU"
                if accel:
                    _precompile(model_path, dev, on_status)
                    if on_status:
                        on_status(_("Loading speech engine…"))
                # CPU compiles in a second or two: a cache there only fills the disk.
                cache = {"CACHE_DIR": str(compile_cache_dir(model_path, dev))} if accel else {}
                self.pipe = ov_genai.WhisperPipeline(model_path, device=dev, **cache, **_device_properties(dev))
                self.device = dev
                self.load_seconds = time.time() - t0
                break
            except Exception as exc:  # noqa: BLE001 - try the next device
                last_exc = exc
                reason = ""
        else:
            raise RuntimeError(_("Could not load Whisper on {devices}: {error}", devices=candidates, error=last_exc))
        self.language = language
        # Whisper on the NPU (OpenVINO GenAI 2026.5) rejects any prompt: its decoder has a fixed
        # KV cache. CPU and GPU accept it (tested: 22 -> 27 of 31 technical terms right).
        self._prompt_ok = self.device != "NPU"
        self.label = device_label(self.device, hw.ov_devices)
        self.reason = reason if self.device == device else ""
        self.name = f"Whisper · {self.label}" + (f" ({_('vocabulary')})" if self.reason else "")
        self._lock = threading.Lock()
        # Warm-up: the first NPU inference compiles kernels.
        try:
            self.transcribe(np.zeros(16000, dtype=np.int16).tobytes())
        except Exception:  # noqa: BLE001
            pass

    def transcribe(self, pcm: bytes, language: str | None = None, prompt: str = "") -> STTResult:
        audio = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
        seconds = len(audio) / 16000
        lang = language or self.language
        notes: list[str] = []
        t0 = time.time()
        with self._lock:
            use_prompt = bool(prompt) and self._prompt_ok
            text = self._generate(audio, lang, prompt if use_prompt else "", seconds)
            if use_prompt and is_looping(text):
                # The vocabulary prompt makes loops likelier: the same phrase without it.
                notes.append(f"loop (compression {compression_ratio(text):.1f}) → retried without vocabulary")
                retry = self._generate(audio, lang, "", seconds)
                if not is_looping(retry) or len(retry) < len(text):
                    text = retry
        return STTResult(text.strip(), time.time() - t0, seconds, notes)

    def _generate(self, audio: np.ndarray, lang: str | None, prompt: str, seconds: float) -> str:
        cfg = self.pipe.get_generation_config()
        cfg.task = "transcribe"
        if lang:
            cfg.language = f"<|{lang}|>"
        # A loop runs to the token limit: a limit sized to the phrase ends it early.
        cfg.max_new_tokens = max_tokens_for(seconds)
        if prompt and hasattr(cfg, "initial_prompt"):
            cfg.initial_prompt = prompt  # the user's vocabulary, as "previous text"
        try:
            res = self.pipe.generate(audio.tolist(), cfg)
        except Exception:
            if not prompt:
                raise
            # Some devices' pipelines reject a prompt: transcribe without one from now on.
            self._prompt_ok = False
            print("[stt] this Whisper pipeline does not accept a prompt; vocabulary is ignored")
            cfg.initial_prompt = None
            res = self.pipe.generate(audio.tolist(), cfg)
        return res.texts[0] if hasattr(res, "texts") else str(res)

    def close(self) -> None:
        with self._lock:  # after a transcription in progress
            self.pipe = None


class RemoteWhisper(STTEngine):
    def __init__(self, url: str, language: str = "es", api_key: str = "", model: str = "whisper",
                 name: str = "", vocab_field: str = "prompt", terms=list):
        self.url = url
        self.vocab_field = vocab_field  # "prompt" (the Whisper sentence) or "context_bias" (Mistral: terms)
        self.terms = terms
        self.language = language
        self.model = model or "whisper"
        self._prompt_ok = True
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self.client = httpx.Client(timeout=httpx.Timeout(60.0, connect=3.0), headers=headers)
        self.name = name or _("Remote STT service")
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

    def transcribe(self, pcm: bytes, language: str | None = None, prompt: str = "") -> STTResult:
        t0 = time.time()
        lang = language or self.language
        data: dict = {"model": self.model, **({"language": lang} if lang else {})}
        if self.vocab_field == "context_bias":
            terms = self.terms()
            if terms:
                data["context_bias"] = terms[:100]  # a repeated form field, one term each
        elif prompt and self._prompt_ok:
            data["prompt"] = prompt  # OpenAI API: vocabulary/style hint
        with self._lock:
            r = self.client.post(self.url, files={"file": ("audio.wav", to_wav_bytes(pcm), "audio/wav")}, data=data)
            if r.status_code in (400, 422) and "prompt" in data:  # a server without "prompt": retry without it
                del data["prompt"]
                r2 = self.client.post(self.url, files={"file": ("audio.wav", to_wav_bytes(pcm), "audio/wav")},
                                      data=data)
                if r2.status_code < 400:
                    self._prompt_ok = False
                    r = r2
        if r.status_code >= 400:
            raise RemoteError(_("The service answered {code}: {body}", code=r.status_code,
                                body=_error_text(r)))
        try:
            text = r.json().get("text", "")
        except ValueError:
            text = r.text
        return STTResult(text.strip(), time.time() - t0, len(pcm) / 32000)

    def close(self) -> None:
        self.client.close()


class RemoteError(RuntimeError):
    pass


def _error_text(r: httpx.Response) -> str:
    try:
        data = r.json()
        if isinstance(data, list) and data:  # Google's interactions endpoint wraps the error in a list
            data = data[0]
        err = (data.get("error") or data.get("detail") or data) if isinstance(data, dict) else data
        if isinstance(err, dict):
            err = err.get("message") or err
        return str(err)[:300]
    except ValueError:
        return r.text.strip()[:300]


def remote_engine(provider, url: str, api_key: str, model: str, language: str = "", name: str = "",
                  terms=list) -> STTEngine:
    """The engine for a provider of stt/remote.py: OpenAI-compatible, Gemini or Deepgram."""
    if provider.kind == "gemini":
        from .cloud import GeminiSTT

        return GeminiSTT(url, api_key, model, language, name, terms)
    if provider.kind == "deepgram":
        from .cloud import DeepgramSTT

        return DeepgramSTT(url, api_key, model, language, name, terms)
    return RemoteWhisper(url, language, api_key, model, name, provider.vocab_field, terms)


def test_remote(url: str, api_key: str, model: str, language: str = "", provider=None) -> float:
    """Send one second of silence; returns the seconds it took. Raises with a readable message."""
    from . import remote

    eng = remote_engine(provider or remote.provider("custom"), url, api_key, model, language)
    try:
        t0 = time.time()
        eng.transcribe(np.zeros(16000, dtype=np.int16).tobytes())
        return time.time() - t0
    except httpx.ConnectError as exc:
        raise RemoteError(_("Could not connect to {url}", url=url)) from exc
    except httpx.TimeoutException as exc:
        raise RemoteError(_("The service did not answer in time")) from exc
    finally:
        eng.close()


class FallbackEngine(STTEngine):
    """The server or API first; Whisper in this process when it fails.

    After a failure the server is skipped for a minute, so each phrase does not wait
    for a timeout while it is down.
    """

    RETRY_AFTER = 60.0

    def __init__(self, primary: STTEngine, make_local):
        self.primary = primary
        self._make_local = make_local
        self.local: STTEngine | None = None
        self._failed_at = 0.0
        self._error: Exception | None = None
        self._lock = threading.Lock()
        self.name, self.device = primary.name, primary.device

    def transcribe(self, pcm: bytes, language: str | None = None, prompt: str = "") -> STTResult:
        if time.time() - self._failed_at > self.RETRY_AFTER:
            try:
                return self.primary.transcribe(pcm, language, prompt)
            except (httpx.HTTPError, RemoteError) as exc:
                self._failed_at, self._error = time.time(), exc
                print(f"[stt] {self.primary.url} failed, using local Whisper: {exc}")
        with self._lock:
            if self.local is None:
                try:
                    self.local = self._make_local()
                except ModelMissing:  # no local model: report the server's error instead
                    self._failed_at = 0.0
                    raise RemoteError(str(self._error)) from None
        return self.local.transcribe(pcm, language, prompt)

    def close(self) -> None:
        self.primary.close()
        if self.local:
            self.local.close()


class ModelMissing(FileNotFoundError):
    """The Whisper model is not downloaded (the UI offers to download it)."""


def integrated_gpu(ov_devices: dict) -> str:
    """The integrated GPU's OpenVINO name ("GPU" or "GPU.0"), or "" if there is none.

    A discrete NVIDIA card is left out: through OpenVINO it ran Whisper at 2x real
    time, while the integrated Intel GPU ran it at 0.06x.
    """
    gpus = [d for d in ov_devices if d == "GPU" or d.startswith("GPU.")]
    for d in gpus:
        if "igpu" in str(ov_devices[d]).lower():
            return d
    return gpus[0] if len(gpus) == 1 and "nvidia" not in str(ov_devices[gpus[0]]).lower() else ""


def device_label(device: str, ov_devices: dict) -> str:
    """A short name for people: NPU, iGPU, GPU (discrete) or CPU."""
    if device.startswith("GPU"):
        return "iGPU" if device == integrated_gpu(ov_devices) else "GPU"
    return device


def stt_device(app_cfg: AppConfig) -> tuple[str, str]:
    """Where local Whisper runs, and why when it is not the usual choice.

    AUTO uses the NPU. With a vocabulary it uses the integrated GPU instead: the NPU
    pipeline accepts no prompt, and on a Core Ultra 7 255H the iGPU was also faster
    (0.06x vs 0.32x real time) and used less energy per minute of audio (~65 J vs ~120 J).
    """
    from ..vocabulary import parse

    devs = detect().ov_devices
    if app_cfg.stt.device != "AUTO":
        return app_cfg.stt.device, ""
    igpu = integrated_gpu(devs)
    best = detect().best_stt_device("AUTO")
    if best == "NPU" and igpu and parse(app_cfg.vocabulary):
        return igpu, "vocabulary"
    if best == "GPU" and igpu:
        return igpu, ""  # not a discrete NVIDIA card: it ran Whisper slower than real time
    return best, ""


def create_engine(app_cfg: AppConfig, on_status=None) -> STTEngine:
    from ..models import whisper_path, whisper_ready
    from . import remote

    cfg = app_cfg.stt

    def local() -> STTEngine:
        if not whisper_ready(app_cfg):
            raise ModelMissing(str(whisper_path(app_cfg)))
        dev, why = stt_device(app_cfg)
        return OpenVINOWhisper(str(whisper_path(app_cfg)), dev, cfg.language, on_status, why)

    if cfg.backend == "remote":
        p = remote.provider(cfg.remote_provider)
        name = _("Local STT server") if p.id == "local-server" else (
            p.label if p.id != "custom" else _("Remote STT service"))
        from ..vocabulary import terms_for_stt

        eng = remote_engine(p, remote.url_for(cfg), remote.key_for(cfg), remote.model_for(cfg), cfg.language, name,
                            lambda: terms_for_stt(app_cfg.vocabulary))
        if cfg.fallback_local and not whisper_ready(app_cfg) and on_status:
            on_status(_("Local Whisper is set as the backup, but its model is not downloaded: if the service fails, "
                        "phrases are lost. Download it in Preferences → Speech to text."))
            time.sleep(4)  # leave it on screen before "Ready"
        return FallbackEngine(eng, local) if cfg.fallback_local else eng
    return local()


# Typical Whisper hallucinations on silence/noise.
_HALLUCINATIONS = {
    "subtítulos realizados por la comunidad de amara.org",
    "gracias por ver el video",
    "gracias por ver el vídeo",
    "suscríbete",
    "¡suscríbete!",
    "...",
    "you",
    "suscríbete al canal",
    "suscríbete a mi canal",
    "gracias por ver",
    "subtítulos por la comunidad de amara.org",
    "amara.org",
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


# ------------------------------------------------------------------ repetition loops
# Whisper decodes greedily: once it repeats a word it can keep repeating it until the
# token limit ("pues, pues, pues, …"). More likely with a prompt (the vocabulary) and on
# noisy or cut audio. These helpers find and undo such loops.
_WORD = re.compile(r"\S+")


def _norm(word: str) -> str:
    return re.sub(r"[\W_]+", "", word.lower())


def compression_ratio(text: str) -> float:
    """Whisper's own loop test: repeated text compresses far better than speech (> 2.4)."""
    raw = text.encode("utf-8")
    return len(raw) / max(1, len(zlib.compress(raw)))


def _runs(words: list[str], limit: int):
    """Yield (start, size, count) of each run of the same 1–8 word phrase repeated more than ``limit`` times."""
    norm = [_norm(w) for w in words]
    i = 0
    while i < len(words):
        best = None
        for size in range(1, 9):
            if i + size * (limit + 1) > len(words):
                break
            unit = norm[i:i + size]
            if not any(unit):
                continue
            count = 1
            while norm[i + count * size:i + (count + 1) * size] == unit:
                count += 1
            # A cut-off last repetition ("pues, pues, pu") still belongs to the run.
            if count > limit and (best is None or count * size > best[2] * best[1]):
                best = (i, size, count)
        if best:
            yield best
            i = best[0] + best[1] * best[2]
        else:
            i += 1


# People do say "no, no, no, no"; six times in a row is a loop.
MAX_REPEATS = 5


def is_looping(text: str, max_repeats: int = MAX_REPEATS) -> bool:
    words = _WORD.findall(text)
    if len(words) >= 12 and compression_ratio(text) > 2.4:
        return True
    return next(_runs(words, max_repeats), None) is not None


def collapse_repeats(text: str, keep: int = 3) -> str:
    """Cut each loop (a phrase repeated more than MAX_REPEATS times in a row) down to ``keep`` repetitions."""
    words = _WORD.findall(text)
    out, i = [], 0
    for start, size, count in _runs(words, MAX_REPEATS):
        out += words[i:start + size * keep]
        i = start + size * count
        if out:
            out[-1] = out[-1].rstrip(",;") + "…"
    rest = words[i:]
    if len(rest) == 1 and out and _norm(rest[0]) and _norm(out[-1]).startswith(_norm(rest[0])):
        rest = []  # the cut-off end of the loop ("pues, pues, pu")
    out += rest
    return " ".join(out)


def max_tokens_for(audio_seconds: float) -> int:
    """Enough tokens for very fast speech (~6 words/s), not for a 400-token loop."""
    return min(440, int(audio_seconds * 12) + 24)
