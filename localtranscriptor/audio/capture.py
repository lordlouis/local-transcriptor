"""16 kHz mono PCM capture.

Linux: ``parec`` (PipeWire/PulseAudio). It works the same for microphones and output
monitors (system audio: Meet, Teams, Zoom, the browser…) and does not lock the device.

Windows/macOS: the ``soundcard`` library (WASAPI / CoreAudio). On Windows the system
audio comes from WASAPI loopback of the output device; on macOS from a virtual
device such as BlackHole (see ``devices.resolve_monitor``).
"""
from __future__ import annotations

import subprocess
import threading
from typing import Callable

import numpy as np

from .. import APP_ID
from ..config import SAMPLE_RATE
from ..platforms import IS_LINUX, IS_WINDOWS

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

    def __init__(self, device: str, on_block: Callable[[np.ndarray], None], name: str = "",
                 on_error: Callable[[str], None] | None = None):
        self.device = device
        self.on_block = on_block
        self.on_error = on_error
        self.name = name or device
        self._proc: subprocess.Popen | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.error: str | None = None

    def start(self) -> None:
        self._stop.clear()
        if not IS_LINUX:
            self._thread = threading.Thread(target=self._soundcard_loop, name=f"cap-{self.name}", daemon=True)
            self._thread.start()
            return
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
                    self._report()
                break
            self.on_block(np.frombuffer(data, dtype=np.int16))

    def _soundcard_loop(self) -> None:
        from .devices import LOOPBACK

        try:
            if IS_WINDOWS:  # soundcard uses COM; every thread must initialize it
                import ctypes

                ctypes.windll.ole32.CoInitializeEx(None, 0)
            import soundcard as sc

            if self.device.startswith(LOOPBACK):
                speaker = self.device[len(LOOPBACK):] or sc.default_speaker().name
                src = sc.get_microphone(speaker, include_loopback=True)
            else:
                src = sc.get_microphone(self.device) if self.device else sc.default_microphone()
            with src.recorder(samplerate=SAMPLE_RATE, channels=1, blocksize=BLOCK_SAMPLES) as rec:
                while not self._stop.is_set():
                    data = rec.record(numframes=BLOCK_SAMPLES)  # float32, (n, channels)
                    mono = data.mean(axis=1) if data.ndim > 1 else data
                    pcm = np.clip(mono * 32768.0, -32768, 32767).astype(np.int16)
                    for i in range(0, len(pcm) - BLOCK_SAMPLES + 1, BLOCK_SAMPLES):
                        self.on_block(pcm[i:i + BLOCK_SAMPLES])
        except Exception as exc:  # noqa: BLE001 - no device, permission denied (macOS)…
            if not self._stop.is_set():
                self.error = f"{type(exc).__name__}: {exc}"
                self._report()

    def _report(self) -> None:
        if self.on_error and self.error:
            try:
                self.on_error(f"{self.name}: {self.error}")
            except Exception:  # noqa: BLE001
                pass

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
