"""The local model is freed when idle and loads again on the next use."""
from __future__ import annotations

import time


def test_unload_and_reload(monkeypatch, tmp_path):
    from localtranscriptor import controller as C
    from localtranscriptor.config import AppConfig
    from localtranscriptor.stt.engines import STTEngine, STTResult

    loads, closed = [], []

    class Fake(STTEngine):
        name = "fake"

        def transcribe(self, pcm, language=None, prompt=""):
            return STTResult("hola", 0.0, 1.0)

        def close(self):
            closed.append(self)

    def create(cfg, on_status=None):
        time.sleep(0.2)  # loading takes a moment
        loads.append(1)
        return Fake()

    monkeypatch.setattr(C, "create_engine", create)
    monkeypatch.setattr(C.Controller, "_is_local", staticmethod(lambda stt: True))
    cfg = AppConfig()
    cfg.output_dir = str(tmp_path)
    cfg.stt.unload_after_min = 15
    ctl = C.Controller(cfg)
    ctl._load_stt()
    assert ctl.stt is not None and not ctl._maybe_unload()  # used just now
    ctl._last_use -= 16 * 60
    assert ctl._maybe_unload() and ctl.stt is None and closed
    assert ctl._stt_usable()  # starting a dictation now wakes it instead of refusing
    assert ctl._stt(b"\0" * 32000) == "hola"  # waits for the reload
    assert len(loads) == 2 and ctl.stt is not None
    cfg.stt.unload_after_min = 0  # never
    ctl._last_use -= 99 * 60
    assert not ctl._maybe_unload()


def test_compile_cache_cleanup(monkeypatch, tmp_path):
    import os

    from localtranscriptor import config
    from localtranscriptor.stt import engines as E

    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    root = tmp_path / "openvino-cache"
    sub = E.compile_cache_dir("/models/whisper-large-v3-turbo-int8-ov", "NPU")
    assert sub == root / "whisper-large-v3-turbo-int8-ov-NPU"
    sub.mkdir(parents=True)
    for name in ("old.blob", "x.ready"):  # 0.2.x flat layout
        (root / name).write_bytes(b"0")
        os.chmod(root / name, 0o440)
    (sub / "stale.blob").write_bytes(b"0")
    os.utime(sub / "stale.blob", (1000, 1000))
    (sub / "new.blob").write_bytes(b"0")
    E._clean_cache(sub)
    assert sorted(p.name for p in root.iterdir()) == [sub.name] and len(list(sub.iterdir())) == 2
    E._clean_cache(sub, before=2000)
    assert [p.name for p in sub.iterdir()] == ["new.blob"]
