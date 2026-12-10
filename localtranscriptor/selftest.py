"""End-to-end check of a build, meant for CI runners without a microphone or a screen.

    local-transcriptor selftest [--wav speech.wav --expect word ...] [--model whisper-base-int8-ov]

Checks, in order: Qt widgets (offscreen), the bundled Silero VAD, audio device
enumeration, the global-shortcut backend, LLM detection, and, with ``--wav``, a
real Whisper transcription on the CPU. Exit code 0 only when every required step
passes. Developer-facing, so its output is not translated.
"""
from __future__ import annotations

import locale

import os
import sys
import time
import traceback
import wave
from pathlib import Path

import numpy as np


def _make_video(wav: str, out: str) -> None:
    import av
    import numpy as np

    pcm = np.frombuffer(_read_wav_16k(wav), dtype=np.int16)
    with av.open(out, "w") as c:
        a = c.add_stream("aac", rate=16000, layout="mono")
        v = c.add_stream("mpeg4", rate=10)
        v.width, v.height, v.pix_fmt = 64, 64, "yuv420p"
        for i in range(0, len(pcm), 1024):
            fr = av.AudioFrame.from_ndarray(pcm[i:i + 1024].reshape(1, -1), format="s16", layout="mono")
            fr.sample_rate = 16000
            for p in a.encode(fr):
                c.mux(p)
        for i in range(int(len(pcm) / 16000 * 10)):
            img = av.VideoFrame.from_ndarray(np.full((64, 64, 3), i * 9 % 255, np.uint8), format="rgb24")
            for p in v.encode(img.reformat(format="yuv420p")):
                c.mux(p)
        for s in (a, v):
            for p in s.encode(None):
                c.mux(p)


def _read_wav_16k(path: str) -> bytes:
    with wave.open(path, "rb") as wf:
        sr, ch, width = wf.getframerate(), wf.getnchannels(), wf.getsampwidth()
        raw = wf.readframes(wf.getnframes())
    if width != 2:
        raise ValueError(f"{path}: need 16-bit PCM, got {8 * width}-bit")
    x = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    if sr != 16000:  # linear resampling is enough for a smoke test
        n = int(len(x) * 16000 / sr)
        x = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x)
    return np.clip(x, -32768, 32767).astype(np.int16).tobytes()


def run(args) -> int:
    from . import __version__
    from .platforms import app_bundle

    results: list[tuple[str, bool, str]] = []

    def step(name: str, required: bool = True):
        def deco(fn):
            t0 = time.time()
            try:
                detail = fn() or ""
                ok = True
            except Exception as exc:  # noqa: BLE001
                detail = f"{type(exc).__name__}: {exc}"
                if os.environ.get("SELFTEST_TRACE"):
                    traceback.print_exc()
                ok = False
            mark = "PASS" if ok else ("FAIL" if required else "warn")
            print(f"[{mark}] {name} ({time.time() - t0:.1f}s) {detail}", flush=True)
            results.append((name, ok or not required, detail))
            return fn
        return deco

    print(f"Local Transcriptor {__version__} selftest · Python {sys.version.split()[0]} · "
          f"{sys.platform} · {sys.prefix}" + (f" · bundle {app_bundle()}" if app_bundle() else ""), flush=True)

    @step("Qt widgets (offscreen)")
    def _qt():
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        from .config import AppConfig
        from .controller import Controller
        from .ui.main_window import MainWindow

        app = QApplication.instance() or QApplication([])
        locale.setlocale(locale.LC_NUMERIC, "C")  # as app.py does
        win = MainWindow(Controller(AppConfig()), lambda: None)
        win.show()
        app.processEvents()
        return f"{win.windowTitle()!r}, platform {app.platformName()}"

    @step("Silero VAD (ONNX)")
    def _vad():
        from .audio.vad import SileroOnnxVAD, create_vad

        vad = create_vad()
        if not isinstance(vad, SileroOnnxVAD):
            raise RuntimeError(f"fell back to {vad.name}")
        prob = vad(np.zeros(512, dtype=np.int16))
        return f"{vad.name}, silence prob {prob:.2f}"

    @step("Audio devices", required=False)  # CI runners usually have none
    def _audio():
        from .audio import devices

        mics = devices.list_sources()
        return f"mic={devices.resolve_mic()!r} system={devices.resolve_monitor()!r} inputs={len(mics)}"

    @step("Global shortcuts backend")
    def _keys():
        from .hotkeys import HotkeyService, to_pynput
        from .platforms import default_shortcut

        combo = to_pynput(default_shortcut("dictate"))
        if HotkeyService.supported():
            from pynput import keyboard

            keyboard.HotKey.parse(combo)
        return combo

    @step("LLM detection", required=False)
    def _llm():
        from .config import AppConfig
        from .llm.backends import detect

        return ", ".join(f"{k}={'yes' if v.available else 'no'}" for k, v in detect(AppConfig().llm).items())

    engine = []

    def _engine():
        if not engine:
            from . import models
            from .config import AppConfig
            from .stt.engines import OpenVINOWhisper

            cfg = AppConfig()
            cfg.stt.model_id = args.model
            if args.models_dir:
                cfg.models_dir = args.models_dir
            path = models.whisper_path(cfg)
            if not models.is_valid_model_dir(path):
                models.download_whisper(cfg)
            engine.append(OpenVINOWhisper(str(path), "CPU", args.language))
        return engine[0]

    def _check(res) -> str:
        missing = [w for w in args.expect if w.lower() not in res.text.lower()]
        if missing:
            raise AssertionError(f"{res.text!r} lacks {missing}")
        return f"{res.text!r} in {res.seconds:.1f}s for {res.audio_seconds:.1f}s of audio on {engine[0].device}"

    if args.wav:
        @step("Whisper transcription (CPU)")
        def _stt():
            return _check(_engine().transcribe(_read_wav_16k(args.wav), args.language))

    if args.media:
        @step("Audio/video file (FFmpeg decoding)")
        def _media():
            from .audio.decode import decode_all, duration

            if args.media == "auto":  # a video made from --wav: AAC audio + MPEG-4 video in .mp4
                import tempfile

                args.media = str(Path(tempfile.mkdtemp()) / "speech.mp4")
                _make_video(args.wav, args.media)
            pcm = decode_all(args.media)
            if not len(pcm):
                raise AssertionError("no audio decoded")
            return f"{duration(args.media):.1f}s · " + _check(_engine().transcribe(pcm.tobytes(), args.language))

    failed = [n for n, ok, _d in results if not ok]
    print("selftest:", "OK" if not failed else f"FAILED ({', '.join(failed)})", flush=True)
    return 1 if failed else 0


def add_parser(sub) -> None:
    s = sub.add_parser("selftest", help="check this build end to end (for CI)")
    s.add_argument("--wav", help="speech recording to transcribe (16-bit PCM WAV)")
    s.add_argument("--media", help="audio or video file to decode and transcribe (any FFmpeg format); "
                                   "'auto' makes an .mp4 from --wav")
    s.add_argument("--expect", nargs="*", default=[], help="words the transcription must contain")
    s.add_argument("--model", default="whisper-base-int8-ov")
    s.add_argument("--models-dir", default="")
    s.add_argument("--language", default="en")


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    add_parser(p.add_subparsers(dest="cmd"))
    sys.exit(run(p.parse_args(["selftest", *sys.argv[1:]])))
