"""Whisper split across two devices: encoder on the NPU, decoder on the GPU.

Why: on the NPU, OpenVINO GenAI's Whisper decoder is compiled with room for exactly the
four start tokens, so it rejects a prompt (the user's vocabulary) of any length
("KV slice [0, 7) is out of range for extent 4", OpenVINO GenAI 2026.5). The encoder
does most of the work (32 of large-v3-turbo's 36 layers) and never sees the prompt,
so it stays on the NPU; the small decoder runs on the GPU, which accepts any prompt.

Measured with 13 Spanish sentences and 31 technical terms: 22/31 terms right on the
NPU without vocabulary, 28/31 here with it, at ~0.24x real time.

This module reimplements what GenAI's WhisperPipeline does for our case: log-mel
features, encoder, greedy decoding with Whisper's suppressed tokens, language
detection, 30-second windows and a guard against repetition loops.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import numpy as np

from ..i18n import tr as _
from .engines import STTEngine, STTResult, _precompile, compile_cache_dir

SR = 16000
WINDOW = 30 * SR  # Whisper sees 30 s at a time
N_FFT, HOP, N_FRAMES = 400, 160, 3000

# Child process that compiles the encoder for the NPU (holds the GIL ~3 minutes the first time).
_COMPILE_ENCODER = (
    "import sys, openvino as ov; c = ov.Core(); "
    "m = c.read_model(sys.argv[1] + '/openvino_encoder_model.xml'); "
    "m.reshape({'input_features': [1, 128, 3000]}); "
    "c.compile_model(m, sys.argv[2], {'CACHE_DIR': sys.argv[3]})"
)


# ------------------------------------------------------------------ features
def mel_filters(n_mels: int, sr: int = SR, n_fft: int = N_FFT) -> np.ndarray:
    """Slaney-style mel filterbank, as in Whisper's feature extractor (librosa defaults)."""
    def hz_to_mel(f):
        f = np.asarray(f, dtype=np.float64)
        return np.where(f >= 1000.0, 15.0 + np.log(np.maximum(f, 1e-10) / 1000.0) / (np.log(6.4) / 27.0),
                        f / (200.0 / 3))

    def mel_to_hz(m):
        m = np.asarray(m, dtype=np.float64)
        return np.where(m >= 15.0, 1000.0 * np.exp((np.log(6.4) / 27.0) * (m - 15.0)), m * (200.0 / 3))

    fft_f = np.linspace(0, sr / 2, n_fft // 2 + 1)
    pts = mel_to_hz(np.linspace(hz_to_mel(0.0), hz_to_mel(sr / 2), n_mels + 2))
    ramps = pts[:, None] - fft_f[None, :]
    lower = -ramps[:-2] / np.diff(pts)[:-1, None]
    upper = ramps[2:] / np.diff(pts)[1:, None]
    w = np.maximum(0, np.minimum(lower, upper)) * (2.0 / (pts[2:] - pts[:-2]))[:, None]
    return w.astype(np.float32)


_WIN = np.hanning(N_FFT + 1)[:-1].astype(np.float32)  # periodic Hann


def log_mel(audio: np.ndarray, filters: np.ndarray) -> np.ndarray:
    """(1, n_mels, 3000) features of up to 30 s of float32 audio, padded with silence."""
    x = np.zeros(WINDOW, np.float32)
    x[:min(len(audio), WINDOW)] = audio[:WINDOW]
    x = np.pad(x, N_FFT // 2, mode="reflect")
    frames = np.lib.stride_tricks.sliding_window_view(x, N_FFT)[::HOP]
    power = np.abs(np.fft.rfft(frames * _WIN, axis=-1)) ** 2
    lm = np.log10(np.maximum(filters @ power[:-1].T, 1e-10))
    lm = np.maximum(lm, lm.max() - 8.0)
    return ((lm + 4.0) / 4.0)[None].astype(np.float32)


def windows(audio: np.ndarray) -> list[np.ndarray]:
    """Cut long audio into pieces of at most 30 s, at the quietest moment of the last 5 s."""
    out, pos = [], 0
    while len(audio) - pos > WINDOW:
        tail = audio[pos + WINDOW - 5 * SR: pos + WINDOW]
        frame = SR // 10
        rms = [float(np.mean(tail[i:i + frame] ** 2)) for i in range(0, len(tail) - frame + 1, frame)]
        cut = pos + WINDOW - 5 * SR + int(np.argmin(rms)) * frame + frame // 2
        out.append(audio[pos:cut])
        pos = cut
    out.append(audio[pos:])
    return [w for w in out if len(w) > SR // 10]


def strip_repetition(tokens: list[int], min_repeats: int = 4, max_len: int = 12) -> tuple[list[int], bool]:
    """Whisper can loop ("gracias gracias gracias…"): cut a tail that repeats ``min_repeats`` times."""
    n = len(tokens)
    for size in range(1, max_len + 1):
        if n < size * min_repeats:
            break
        unit = tokens[n - size:]
        if all(tokens[n - size * (k + 1): n - size * k] == unit for k in range(1, min_repeats)):
            return tokens[: n - size * (min_repeats - 1)], True
    return tokens, False


# ------------------------------------------------------------------ engine
class SplitWhisper(STTEngine):
    def __init__(self, model_path: str, language: str = "es", on_status=None, enc_device: str = "NPU",
                 dec_device: str = "GPU"):
        import openvino as ov
        import openvino_genai as ov_genai

        t0 = time.time()
        path = Path(model_path)
        enc_cache = compile_cache_dir(model_path, f"{enc_device}-encoder")
        _precompile(model_path, enc_device, on_status, code=_COMPILE_ENCODER, cache_name=f"{enc_device}-encoder")
        if on_status:
            on_status(_("Loading speech engine…"))
        core = ov.Core()
        enc = core.read_model(path / "openvino_encoder_model.xml")
        enc.reshape({"input_features": [1, 128, N_FRAMES]})
        self._enc = core.compile_model(enc, enc_device, {"CACHE_DIR": str(enc_cache)}).create_infer_request()
        dec_cache = compile_cache_dir(model_path, f"{dec_device}-decoder")
        dec_cache.mkdir(parents=True, exist_ok=True)
        self._dec_model = core.compile_model(str(path / "openvino_decoder_model.xml"), dec_device,
                                             {"CACHE_DIR": str(dec_cache)})
        self._dec = self._dec_model.create_infer_request()
        self._tok = ov_genai.Tokenizer(str(path))

        added = json.loads((path / "added_tokens.json").read_text(encoding="utf-8"))
        gen = json.loads((path / "generation_config.json").read_text(encoding="utf-8"))
        n_mels = json.loads((path / "preprocessor_config.json").read_text(encoding="utf-8")).get("feature_size", 80)
        self._filters = mel_filters(n_mels)
        self._sot, self._eot = added["<|startoftranscript|>"], added["<|endoftext|>"]
        # Language tokens sit between <|startoftranscript|> and <|translate|>: <|en|>, <|es|>, <|haw|>…
        self._lang_ids = {k[2:-2]: v for k, v in added.items() if self._sot < v < added["<|translate|>"]}
        self._sot, self._eot = added["<|startoftranscript|>"], added["<|endoftext|>"]
        self._transcribe, self._nots = added["<|transcribe|>"], added["<|notimestamps|>"]
        self._prev = added["<|startofprev|>"]
        self._suppress = np.array(gen.get("suppress_tokens", []), dtype=np.int64)
        self._begin_suppress = np.array(gen.get("begin_suppress_tokens", [220, self._eot]), dtype=np.int64)
        self._max_len = int(gen.get("max_length", 448))

        self.language = language
        self.device = f"{enc_device}+{dec_device}"
        self.name = f"Whisper OpenVINO ({enc_device} + {dec_device})"
        self.load_seconds = time.time() - t0
        self._lock = threading.Lock()
        self.transcribe(np.zeros(SR, dtype=np.int16).tobytes())  # warm-up: first GPU runs compile kernels

    # ---------------------------------------------------------- decoding
    def _step(self, ids: list[int], hidden: np.ndarray) -> np.ndarray:
        self._dec.infer({"input_ids": np.array([ids], dtype=np.int64), "encoder_hidden_states": hidden,
                         "beam_idx": np.array([0], dtype=np.int32)})
        return self._dec.get_tensor("logits").data[0, -1].copy()

    def _detect_language(self, hidden: np.ndarray) -> int:
        self._dec.reset_state()
        logits = self._step([self._sot], hidden)
        ids = np.array(list(self._lang_ids.values()))
        return int(ids[np.argmax(logits[ids])])

    def _decode(self, hidden: np.ndarray, lang_id: int, prompt_ids: list[int]) -> str:
        prefix = ([self._prev] + prompt_ids[-(self._max_len // 2 - 1):] if prompt_ids else [])
        prefix += [self._sot, lang_id, self._transcribe, self._nots]
        self._dec.reset_state()
        out: list[int] = []
        ids = prefix
        for step in range(self._max_len - len(prefix)):
            logits = self._step(ids, hidden)
            logits[self._suppress] = -np.inf
            logits[self._sot:] = -np.inf  # special and timestamp tokens (everything after <|endoftext|>)
            if step == 0:
                logits[self._begin_suppress] = -np.inf
            nxt = int(np.argmax(logits))
            if nxt == self._eot:
                break
            out.append(nxt)
            out, looped = strip_repetition(out)
            if looped:
                break
            ids = [nxt]
        return self._tok.decode(out, skip_special_tokens=True).strip()

    def transcribe(self, pcm: bytes, language: str | None = None, prompt: str = "") -> STTResult:
        audio = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
        lang = language or self.language
        prompt_ids = list(self._tok.encode(" " + prompt.strip(), add_special_tokens=False).input_ids.data[0]) \
            if prompt.strip() else []
        t0 = time.time()
        texts = []
        with self._lock:
            for piece in windows(audio):
                self._enc.infer({"input_features": log_mel(piece, self._filters)})
                hidden = self._enc.get_output_tensor(0).data.copy()
                lang_id = self._lang_ids.get(lang) if lang else None
                if lang_id is None:
                    lang_id = self._detect_language(hidden)
                try:
                    text = self._decode(hidden, lang_id, prompt_ids)
                except RuntimeError as exc:
                    # Seen once while the NPU was compiling: "[GPU] CL_OUT_OF_RESOURCES". A new
                    # request on the same compiled model recovers; a second failure goes up.
                    print(f"[stt] decoder failed, retrying once: {str(exc).splitlines()[-1][:120]}")
                    self._dec = self._dec_model.create_infer_request()
                    text = self._decode(hidden, lang_id, prompt_ids)
                if text:
                    texts.append(text)
        return STTResult(" ".join(texts), time.time() - t0, len(audio) / SR)

    def close(self) -> None:
        with self._lock:
            self._enc = self._dec = self._dec_model = None
