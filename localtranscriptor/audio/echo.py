"""Detect microphone segments that are only the speakers' echo.

Without headphones the laptop microphone also hears the meeting coming out of the
speakers. Whisper turns that faint, reverberant copy into phantom phrases ("Gracias.")
attributed to you. An echo segment has the same loudness envelope as the system audio,
a few tens of milliseconds later, so we correlate the two envelopes over the segment's
time span. Real speech over the meeting (double talk) does not follow the system
envelope and is kept.
"""
from __future__ import annotations

import re
import time
from collections import deque

import numpy as np

from ..config import SAMPLE_RATE

BLOCK = 512
BLOCK_SEC = BLOCK / SAMPLE_RATE  # 32 ms


def _log_rms(x: np.ndarray) -> np.ndarray:
    n = len(x) // BLOCK
    if n == 0:
        return np.zeros(0, dtype=np.float32)
    blocks = x[: n * BLOCK].astype(np.float32).reshape(n, BLOCK)
    rms = np.sqrt(np.mean(blocks**2, axis=1))
    return np.log10(rms + 1.0)


class SystemActivity:
    """Recent system-audio blocks: (monotonic end time, log RMS, speech probability)."""

    def __init__(self, seconds: float = 90.0):
        self.blocks: deque[tuple[float, float, float]] = deque(maxlen=int(seconds / BLOCK_SEC))

    def feed(self, block: np.ndarray, prob: float, t: float | None = None) -> None:
        rms = float(np.sqrt(np.mean(block.astype(np.float32) ** 2)))
        self.blocks.append((time.monotonic() if t is None else t, float(np.log10(rms + 1.0)), prob))

    def window(self, t0: float, t1: float) -> np.ndarray:
        rows = [b for b in self.blocks if t0 <= b[0] <= t1]
        return np.array(rows, dtype=np.float64).reshape(-1, 3)


def echo_score(mic_pcm: bytes, t_end: float, system: SystemActivity,
               max_lag: float = 0.5, speech_prob: float = 0.5) -> tuple[float, float]:
    """Return (correlation, fraction of the segment with system speech).

    ``t_end`` is the monotonic time when the mic segment's last block arrived.
    """
    mic = _log_rms(np.frombuffer(mic_pcm, dtype=np.int16))
    n = len(mic)
    if n < 8:
        return 0.0, 0.0
    t_mic = t_end - (n - 1 - np.arange(n)) * BLOCK_SEC
    sys = system.window(t_mic[0] - max_lag - 0.2, t_end + 0.2)
    if len(sys) < 8:
        return 0.0, 0.0
    t_sys, e_sys, p_sys = sys[:, 0], sys[:, 1], sys[:, 2]
    inside = (t_sys >= t_mic[0]) & (t_sys <= t_end)
    active = float(np.mean(p_sys[inside] >= speech_prob)) if inside.any() else 0.0
    if active == 0.0 or np.std(mic) < 1e-6:
        return 0.0, active
    best = 0.0
    # Echo reaches the mic after the system plays it; allow a little capture jitter both ways.
    for lag in np.arange(-0.1, max_lag + 1e-9, BLOCK_SEC):
        ref = np.interp(t_mic - lag, t_sys, e_sys)
        if np.std(ref) < 1e-6:
            continue
        best = max(best, float(np.corrcoef(mic, ref)[0, 1]))
    return best, active


def is_echo(mic_pcm: bytes, t_end: float, system: SystemActivity,
            min_corr: float = 0.6, min_active: float = 0.3) -> bool:
    corr, active = echo_score(mic_pcm, t_end, system)
    return active >= min_active and corr >= min_corr


# Short phrases Whisper invents from noise or echo. Dropped from the mic channel only
# while someone is speaking through the system audio.
PHANTOM_PHRASES = {
    "gracias", "muchas gracias", "bienvenidos", "chau", "adiós", "con beso",
    "thank you", "thanks", "bye", "you",
}


# From the system audio, Whisper invents these while only *you* are talking: the other side's
# microphone sends back a faint copy of your voice (no headphones there) or just noise.
SYSTEM_PHANTOM_PHRASES = PHANTOM_PHRASES | {
    "sí", "sí sí", "sí sí sí", "sí está bien", "ok", "okay", "bueno", "y", "qué", "eso", "comía",
    "suscríbete al canal", "yes", "okay okay", "right",
}


def _phrase_key(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]+", " ", text.lower()).split())


def is_phantom(text: str, phrases: set[str] = PHANTOM_PHRASES) -> bool:
    return _phrase_key(text) in phrases


def active_fraction(activity: SystemActivity, t0: float, t1: float, speech_prob: float = 0.5) -> float:
    """Fraction of [t0, t1] in which ``activity`` (another channel) had speech."""
    w = activity.window(t0, t1)
    return float(np.mean(w[:, 2] >= speech_prob)) if len(w) else 0.0
