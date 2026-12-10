"""Where Whisper runs, and recording while the engine is still loading."""
from __future__ import annotations

import threading
import time

DEVS = {"CPU": "Intel Core Ultra", "GPU.0": "Intel(R) Arc(TM) Graphics (iGPU)",
        "GPU.1": "NVIDIA RTX PRO 500 (dGPU)", "NPU": "Intel(R) AI Boost"}


def _hw(devs):
    from localtranscriptor.hardware import HardwareInfo

    hw = HardwareInfo()
    hw.ov_devices = devs
    return hw


def test_device_choice(monkeypatch):
    from localtranscriptor.config import AppConfig
    from localtranscriptor.stt import engines as E

    assert E.integrated_gpu(DEVS) == "GPU.0"
    assert E.integrated_gpu({"GPU": "Intel(R) Graphics"}) == "GPU"
    assert E.integrated_gpu({"GPU": "NVIDIA GeForce"}) == ""
    assert E.device_label("GPU.0", DEVS) == "iGPU" and E.device_label("GPU.1", DEVS) == "GPU"
    monkeypatch.setattr(E, "detect", lambda: _hw(DEVS))
    cfg = AppConfig()
    assert E.stt_device(cfg) == ("NPU", "")  # no vocabulary: the NPU
    cfg.vocabulary = "EBComm"
    assert E.stt_device(cfg) == ("GPU.0", "vocabulary")
    cfg.stt.device = "NPU"
    assert E.stt_device(cfg) == ("NPU", "")  # what the user chose
    cfg.stt.device = "AUTO"
    monkeypatch.setattr(E, "detect", lambda: _hw({"CPU": "x", "NPU": "y"}))
    assert E.stt_device(cfg) == ("NPU", "")  # no iGPU to move to
    monkeypatch.setattr(E, "detect", lambda: _hw({"CPU": "x", "GPU.0": "Intel (iGPU)", "GPU.1": "NVIDIA (dGPU)"}))
    assert E.stt_device(cfg) == ("GPU.0", "")  # never the NVIDIA card by default


def _controller(monkeypatch, tmp_path, create):
    from localtranscriptor import config
    from localtranscriptor import controller as C
    from localtranscriptor.config import AppConfig

    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(C, "create_engine", create)
    monkeypatch.setattr(C.Controller, "_load_key", lambda self: "model-NPU")
    cfg = AppConfig()
    cfg.output_dir = str(tmp_path)
    return C, C.Controller(cfg)


def test_phrases_wait_for_the_first_load(monkeypatch, tmp_path):
    from localtranscriptor.stt.engines import STTEngine, STTResult

    gate, started = threading.Event(), threading.Event()

    class Fake(STTEngine):
        name, device = "fake", "NPU"

        def transcribe(self, pcm, language=None, prompt=""):
            return STTResult("hola", 0.0, 1.0)

    def create(cfg, on_status=None):
        started.set()
        gate.wait(5)
        return Fake()

    C, ctl = _controller(monkeypatch, tmp_path, create)
    threading.Thread(target=ctl._load_stt, daemon=True).start()
    assert started.wait(5)  # a slow runner may start the load thread late; the timing below needs it running
    assert ctl.stt is None and ctl._stt_usable()  # recording may start while it loads
    fut = ctl._stt_pool.submit(ctl._stt, b"\0" * 32000)  # a phrase said meanwhile
    time.sleep(0.2)
    assert not fut.done()
    gate.set()
    assert fut.result(5) == "hola"
    assert C.load_estimate("model-NPU") > 0  # the next start shows how long it takes


def test_failed_load_refuses_to_record(monkeypatch, tmp_path):
    def create(cfg, on_status=None):
        raise RuntimeError("no device")

    _C, ctl = _controller(monkeypatch, tmp_path, create)
    ctl._load_stt()
    assert ctl.stt is None and not ctl._stt_usable()


def test_dictation_not_typed_into_own_window(monkeypatch, tmp_path):
    from concurrent.futures import Future

    def create(cfg, on_status=None):
        raise RuntimeError("unused")

    C, ctl = _controller(monkeypatch, tmp_path, create)
    sent = []
    monkeypatch.setattr(C, "deliver", lambda text, mode, *a: sent.append(mode) or mode)
    ctl.stt = object()  # loaded
    ctl.cfg.dictation.output = "type"
    for active in (True, False):
        ctl.own_window_active = active
        f = Future()
        f.set_result("hola")
        ctl._finish_dictation([f])
    assert sent == ["type"]  # own window focused: nothing typed, clipboard untouched
