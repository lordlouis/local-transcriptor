"""Transcribing a file: decode, cut phrases, keep file order and timestamps, save."""
from __future__ import annotations

import time
import wave

import numpy as np
import pytest

pytest.importorskip("av")


def _wav(path, parts):
    sr = 16000
    pcm = np.concatenate([(np.sin(np.arange(int(sr * d)) * 2 * np.pi * 300 / sr) * 8000 * on).astype(np.int16)
                          for on, d in parts])
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def test_transcribe_file(tmp_path, monkeypatch):
    from localtranscriptor import controller as C
    from localtranscriptor.audio.vad import EnergyVAD
    from localtranscriptor.config import AppConfig
    from localtranscriptor.stt.engines import STTEngine, STTResult

    class Fake(STTEngine):
        n = 0

        def transcribe(self, pcm, language=None, prompt=""):
            Fake.n += 1
            time.sleep(0.05 * (3 - Fake.n))  # finish out of order
            return STTResult(f"frase {len(pcm) // 32000}s", 0.01, len(pcm) / 32000)

    monkeypatch.setattr(C, "create_vad", lambda: EnergyVAD())
    cfg = AppConfig()
    cfg.output_dir = str(tmp_path / "out")
    cfg.diarization.enabled = False
    cfg.llm.auto_summary = False
    cfg.stt.language = "es"
    ctl = C.Controller(cfg)
    ctl.stt = Fake()
    progress = []
    from PySide6.QtCore import Qt

    # Emitted from the worker thread; there is no event loop here to deliver queued signals.
    ctl.file_progress.connect(lambda d, t: progress.append((d, t)), Qt.DirectConnection)
    src = tmp_path / "grabación de prueba.wav"
    _wav(src, [(1, 1.0), (0, 2.0), (1, 2.0), (0, 1.5)])
    ctl.transcribe_file(str(src))
    for _ in range(200):
        if ctl.mode == C.IDLE:
            break
        time.sleep(0.05)
    tr = ctl.last_transcript
    assert tr is not None and [s.ts for s in tr.segments] == ["00:00:00", "00:00:02"]
    assert tr.path.name.startswith("grabación de prueba_transcripcion_")
    assert "[00:00:02] [Sistema] frase " in tr.path.read_text(encoding="utf-8")
    assert progress and progress[-1][1] == pytest.approx(6.5, abs=0.1)
