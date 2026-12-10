"""End-to-end tests: real Whisper on this machine's NPU/iGPU, synthetic voices fed as
microphone and system audio, isolated settings.

    COQUI_TOS_AGREED=1 python tests/e2e/make_voices.py     # once, ~5 minutes
    LT_E2E=1 python -m pytest tests/e2e -v                  # ~5 minutes

Skipped unless LT_E2E=1. The Whisper model comes from LT_E2E_MODEL (default: the
user's models folder); compiled models are cached in ~/.cache/local-transcriptor-tests.
Settings, transcripts and prompts go to a temporary folder: the user's are untouched.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import time
import unicodedata
import wave
from pathlib import Path

import numpy as np
import pytest

ROOT = Path.home() / ".cache" / "local-transcriptor-tests"
VOICES = Path(os.environ.get("LT_E2E_VOICES", ROOT / "voices"))
MODEL = Path(os.environ.get("LT_E2E_MODEL", Path.home() / "entorno-ia/models_llm/whisper-large-v3-turbo-int8-ov"))
SCRIPT = json.loads((Path(__file__).parent / "script.json").read_text(encoding="utf-8"))
ENABLED = os.environ.get("LT_E2E") == "1"

if ENABLED:
    # Before anything imports the app: its folders come from these at import time.
    _tmp = tempfile.mkdtemp(prefix="lt-e2e-")
    os.environ["XDG_CONFIG_HOME"] = f"{_tmp}/config"
    os.environ["XDG_DATA_HOME"] = str(ROOT / "data")  # compiled Whisper models, reused between runs
    os.environ["LOCALTRANSCRIPTOR_LANG"] = "en"
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def pytest_collection_modifyitems(config, items):
    reason = None
    if not ENABLED:
        reason = "end-to-end tests: set LT_E2E=1"
    elif not VOICES.is_dir() or not MODEL.is_dir():
        reason = f"needs voices in {VOICES} (tests/e2e/make_voices.py) and the model in {MODEL}"
    if reason:
        for item in items:
            if "e2e" in str(item.fspath):
                item.add_marker(pytest.mark.skip(reason=reason))


SR = 16000
BLOCK = 512


def voice(line_id: str) -> np.ndarray:
    with wave.open(str(VOICES / f"{line_id}.wav")) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).copy()


def silence(sec: float) -> np.ndarray:
    return np.zeros(int(sec * SR), np.int16)


def text_of(line_id: str) -> str:
    for line in SCRIPT["dictation"] + SCRIPT["meeting"]:
        if line["id"] == line_id:
            return line["text"]
    raise KeyError(line_id)


def norm(text: str) -> list[str]:
    t = unicodedata.normalize("NFKD", text.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.findall(r"[a-z0-9]+", t)


def wer(ref: str, hyp: str) -> float:
    r, h = norm(ref), norm(hyp)
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            prev, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
    return d[len(h)] / max(1, len(r))


def has_term(text: str, term: str) -> bool:
    return " ".join(norm(term)) in " ".join(norm(text))


class FakeMic:
    """Stands in for devices.MicMonitor: an available microphone at 60 %."""

    def __init__(self):
        from localtranscriptor.audio.devices import MicState

        self.state = MicState(source="test-mic", volume_pct=60)
        self.source = ""

    def start(self):
        pass

    def stop(self):
        pass

    def refresh(self, force=False):
        return self.state

    def set_no_signal(self, value):
        self.state.no_signal = value


class Feeder:
    """Plays prepared tracks into the controller's captures, one 32 ms block at a time.

    All channels advance together from one thread, like real devices. ``speed`` > 1 plays
    faster than real time (the echo filter needs real time: it compares timestamps).
    """

    def __init__(self, tracks: dict[str, np.ndarray], speed: float = 1.0):
        self.tracks = tracks
        self.speed = speed
        self.captures: dict[str, object] = {}
        self.done = threading.Event()

    def capture_class(self):
        feeder = self

        class FakeCapture:
            def __init__(self, device, on_block, name="", on_error=None):
                self.device, self.on_block, self.name = device, on_block, name or device
                self.error = None

            def start(self):
                feeder.captures[self.device] = self
                if len(feeder.captures) == len([k for k in feeder.tracks if k in feeder.expected]):
                    threading.Thread(target=feeder._run, daemon=True).start()

            def stop(self):
                feeder.captures.pop(self.device, None)

        return FakeCapture

    expected: tuple[str, ...] = ("mic", "system")

    def _run(self):
        n = max(len(t) for t in self.tracks.values())
        t0 = time.monotonic()
        for k, i in enumerate(range(0, n - BLOCK + 1, BLOCK)):
            for dev, cap in list(self.captures.items()):
                track = self.tracks.get(dev)
                block = track[i:i + BLOCK] if track is not None and i + BLOCK <= len(track) else np.zeros(BLOCK, np.int16)
                cap.on_block(block)
            wait = t0 + (k + 1) * BLOCK / SR / self.speed - time.monotonic()
            if wait > 0:
                time.sleep(wait)
        self.done.set()


@pytest.fixture
def cfg(tmp_path):
    from localtranscriptor.config import AppConfig

    c = AppConfig()
    c.save = lambda *a, **k: None  # never written to disk
    c.models_dir = str(MODEL.parent)
    c.stt.model_path = str(MODEL)
    c.stt.language = "es"
    c.output_dir = str(tmp_path / "transcripts")
    c.llm.auto_summary = False
    c.api_server = False
    c.check_updates = False
    return c


_ENGINES: dict = {}


def engine(c):
    """One loaded Whisper per device for the whole run (loading takes 10-30 s)."""
    from localtranscriptor.stt.engines import create_engine, stt_device

    key = stt_device(c)[0]
    if key not in _ENGINES:
        _ENGINES[key] = create_engine(c)
    return _ENGINES[key]


@pytest.fixture
def make_controller(monkeypatch):
    """A Controller with fake devices; ``preload`` hands it an already loaded engine."""
    from localtranscriptor import controller as C
    from localtranscriptor.audio import devices

    made = []

    def make(c, tracks=None, speed=1.0, preload=True, expected=("mic", "system")):
        feeder = Feeder(tracks or {}, speed)
        feeder.expected = expected
        monkeypatch.setattr(C, "AudioCapture", feeder.capture_class())
        monkeypatch.setattr(devices, "resolve_mic", lambda name="": "mic")
        monkeypatch.setattr(devices, "resolve_monitor", lambda sink="": "system")
        monkeypatch.setattr(devices, "MicMonitor", lambda *a, **k: FakeMic())
        qt_app()
        ctl = C.Controller(c)
        if preload:
            ctl.stt = engine(c)
            ctl._stt_loaded.set()
        made.append(ctl)
        return ctl, feeder

    yield make
    for ctl in made:
        ctl.stt = None  # shared engines stay loaded
        ctl._stt_pool.shutdown(wait=False, cancel_futures=True)
        ctl._pipe_pool.shutdown(wait=False, cancel_futures=True)


def qt_app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def pump(sec: float = 0.0) -> None:
    """Deliver queued signals (the controller emits from worker threads, as in the app)."""
    app = qt_app()
    t0 = time.monotonic()
    while True:
        app.processEvents()
        if time.monotonic() - t0 >= sec:
            return
        time.sleep(0.02)


def wait_until(cond, timeout=180.0, step=0.1):
    t0 = time.monotonic()
    while not cond():
        if time.monotonic() - t0 > timeout:
            raise TimeoutError("condition not met in time")
        pump(step)
    pump()
