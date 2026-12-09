"""Whisper split across NPU and GPU: the parts that run without the hardware."""
from __future__ import annotations

import numpy as np

from localtranscriptor.stt import split as S


def test_mel_filters():
    f = S.mel_filters(128)
    assert f.shape == (128, 201) and (f >= 0).all()
    assert (f.sum(axis=1) > 0).all()  # every band picks up some frequencies
    assert np.argmax(f[10]) < np.argmax(f[100])  # bands go up in frequency


def test_log_mel_shape_and_scale():
    t = np.arange(S.SR * 2) / S.SR
    x = (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    m = S.log_mel(x, S.mel_filters(128))
    assert m.shape == (1, 128, 3000) and m.dtype == np.float32
    assert m.max() <= 2.5 and m.min() >= m.max() - 2.0 - 1e-6  # Whisper's clamp: 8 dB in log10 units / 4
    band = np.argmax(m[0, :, 50])
    assert 10 < band < 40  # 440 Hz is a low band


def test_windows_cut_in_silence():
    loud = np.ones(S.SR, np.float32) * 0.5
    quiet = np.zeros(S.SR // 2, np.float32)
    audio = np.concatenate([np.tile(loud, 27), quiet, np.tile(loud, 20)])  # silence at 27.0-27.5 s
    parts = S.windows(audio)
    assert len(parts) == 2 and sum(len(p) for p in parts) == len(audio)
    assert 27 * S.SR <= len(parts[0]) <= 27.5 * S.SR
    assert S.windows(np.zeros(S.SR * 5, np.float32))[0].shape[0] == S.SR * 5


def test_strip_repetition():
    assert S.strip_repetition([1, 2, 3]) == ([1, 2, 3], False)
    out, looped = S.strip_repetition([9, 5, 6, 5, 6, 5, 6, 5, 6])
    assert looped and out == [9, 5, 6]
    out, looped = S.strip_repetition([7, 7, 7, 7])
    assert looped and out == [7]


def test_device_choice(monkeypatch):
    from localtranscriptor.config import AppConfig
    from localtranscriptor.stt import engines as E

    devs = {"CPU": "Intel Core Ultra", "GPU.0": "Intel(R) Arc(TM) Graphics (iGPU)",
            "GPU.1": "NVIDIA RTX PRO 500 (dGPU)", "NPU": "Intel(R) AI Boost"}
    assert E.integrated_gpu(devs) == "GPU.0"
    assert E.integrated_gpu({"GPU": "Intel(R) Graphics"}) == "GPU"
    assert E.integrated_gpu({"GPU": "NVIDIA GeForce"}) == ""
    monkeypatch.setattr(E, "detect", lambda: type("H", (), {"ov_devices": devs})())
    cfg = AppConfig()
    assert E.split_gpu(cfg) == ""  # no vocabulary: the NPU alone
    cfg.vocabulary = "EBComm"
    assert E.split_gpu(cfg) == "GPU.0"
    cfg.stt.device = "NPU"
    assert E.split_gpu(cfg) == ""  # the user chose the NPU alone
    cfg.stt.device, cfg.stt.backend = "AUTO", "remote"
    assert E.split_gpu(cfg) == ""
