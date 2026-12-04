"""16 kHz mono PCM capture from PipeWire with ``parec``.

``parec`` works the same for microphones and output monitors (system audio: Meet,
Teams, Zoom, the browser…) and does not lock the device.
"""
from __future__ import annotations

import subprocess
import threading
from typing import Callable

import numpy as np

from .. import APP_ID
from ..config import SAMPLE_RATE

BLOCK_SAMPLES = 512  # 32 ms: native Silero VAD block size at 16 kHz
BLOCK_BYTES = BLOCK_SAMPLES * 2


class SignalWatchdog:
    """Detect a dead digital signal (hardware microphone switch)."""

    def __init__(self, dead_sec: float, on_change: Callable[[bool], None]):
        self.dead_blocks = max(1, int(dead_sec * SAMPLE_RATE / BLOCK_SAMPLES))
        self.on_change = on_change
        self._zeros = 0
        self.dead = False

    def feed(self, block: np.ndarray) -> None:
        if not block.any():
            self._zeros += 1
            if not self.dead and self._zeros >= self.dead_blocks:
                self.dead = True
                self.on_change(True)
        else:
            self._zeros = 0
            if self.dead:
                self.dead = False
                self.on_change(False)


class AudioCapture:
    """Read int16 blocks from a device and call ``on_block(np.int16[512])``."""

    def __init__(self, device: str, on_block: Callable[[np.ndarray], None], name: str = ""):
        self.device = device
        self.on_block = on_block
        self.name = name or device
        self._proc: subprocess.Popen | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.error: str | None = None

    def start(self) -> None:
        self._stop.clear()
        self._proc = subprocess.Popen(
            [
                "parec",
                f"--device={self.device}",
                f"--rate={SAMPLE_RATE}",
                "--channels=1",
                "--format=s16le",
                "--latency-msec=32",
                f"--client-name={APP_ID}-{self.name}",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        self._thread = threading.Thread(target=self._loop, name=f"cap-{self.name}", daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        assert self._proc and self._proc.stdout
        read = self._proc.stdout.read
        while not self._stop.is_set():
            data = read(BLOCK_BYTES)
            if len(data) < BLOCK_BYTES:
                if not self._stop.is_set() and self._proc.stderr:
                    self.error = self._proc.stderr.read().decode(errors="ignore").strip() or "parec exited"
                break
            self.on_block(np.frombuffer(data, dtype=np.int16))

    def stop(self) -> None:
        self._stop.set()
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=2)


def to_wav_bytes(pcm: bytes | np.ndarray) -> bytes:
    import io
    import wave

    if isinstance(pcm, np.ndarray):
        pcm = pcm.astype(np.int16).tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm)
    return buf.getvalue()
