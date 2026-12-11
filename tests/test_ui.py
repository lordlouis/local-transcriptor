"""The main window and the summary flow, offscreen (no Whisper, no LLM)."""
from __future__ import annotations

import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def pump(app, cond=lambda: True, timeout=5.0):
    t0 = time.monotonic()
    while True:
        app.processEvents()
        if cond():
            return
        if time.monotonic() - t0 > timeout:
            raise TimeoutError
        time.sleep(0.01)


@pytest.fixture
def window(app, tmp_path, monkeypatch):
    from localtranscriptor import controller as C
    from localtranscriptor.audio import devices
    from localtranscriptor.config import AppConfig
    from localtranscriptor.transcript import Segment, Transcript
    from localtranscriptor.ui import main_window as MW

    monkeypatch.setattr(devices, "MicMonitor", lambda *a, **k: type("M", (), {
        "start": lambda s: None, "stop": lambda s: None, "source": "",
        "refresh": lambda s, force=False: devices.MicState(), "set_no_signal": lambda s, v: None})())
    monkeypatch.setattr(MW.desktop, "get_shortcut", lambda action: "")
    cfg = AppConfig()
    cfg.save = lambda *a, **k: None
    cfg.output_dir = str(tmp_path)
    cfg.vocabulary = "Kubernetes"
    ctl = C.Controller(cfg)
    tr = Transcript(cfg.output_path, "meeting", "en")
    for ts, ch, who, text in (("10:00:01", "mic", cfg.mic_label, "Hello, the Kubernetes cluster is up."),
                              ("10:00:05", "system", "Participant 1", "Great, hello from the other side."),
                              ("10:00:09", "system", "Participant 2", "Hello everyone.")):
        tr.add(Segment(ts, ch, who, text))
    tr.rewrite()
    ctl.last_transcript = tr
    win = MW.MainWindow(ctl, lambda: None)
    win.show()
    win._rerender()
    pump(app)
    return win, ctl, tr


def test_edit_find_replace_undo_and_save(app, window):
    win, ctl, tr = window
    win.btn_edit.setChecked(True)
    assert win.stack.currentWidget() is win.editor and win.btn_undo.isVisible()
    assert not win.btn_undo.isEnabled()  # nothing to undo yet
    win.find_bar.open(True)
    win.find_bar.find_edit.setText("Hello")
    win.find_bar.repl_edit.setText("Hi")
    win.find_bar.replace_all()
    assert win.editor.toPlainText().count("Hi") == 3 and "Hello" not in win.editor.toPlainText()
    assert win.btn_undo.isEnabled()
    win.btn_undo.click()  # one undo reverts the whole replace-all
    assert win.editor.toPlainText().count("Hello") == 2 and win.editor.toPlainText().count("Hi") == 0
    win.btn_redo.click()
    assert win.editor.toPlainText().count("Hi") == 3
    win.btn_edit.setChecked(False)  # save
    assert win.stack.currentWidget() is win.view and not win.btn_undo.isVisible()
    assert [s.text for s in tr.segments][0].startswith("Hi, the Kubernetes")
    assert "Hi everyone." in tr.path.read_text(encoding="utf-8")


def test_no_clear_button_and_icons_have_tooltips(window):
    win, _ctl, _tr = window
    assert not hasattr(win, "btn_clear")
    for b in (win.btn_speakers, win.btn_edit, win.btn_find, win.btn_copy, win.btn_copy_sum):
        assert b.toolTip() and (not b.icon().isNull() or b.text())


def test_summary_with_instructions_renames_and_copy(app, window, monkeypatch):
    from PySide6.QtGui import QGuiApplication

    from localtranscriptor import controller as C
    from localtranscriptor.llm.clients import LLMClient

    win, ctl, tr = window
    prompts = []

    class FakeLLM(LLMClient):
        label = "fake"

        def stream(self, prompt):
            prompts.append(prompt)
            yield "===RENAMES===\nParticipant 1 = Ana\n===END_RENAMES===\n"
            yield "## Summary\n- The cluster is up."

    monkeypatch.setattr(C, "create_client", lambda cfg: FakeLLM())
    win.notes.setPlainText("This was a short infra sync; keep it to one bullet.")
    done = []
    ctl.summary_done.connect(lambda m, p: done.append((m, p)))
    win.btn_sum.click()
    pump(app, lambda: done, 10)
    prompt = prompts[0]
    assert "Kubernetes" in prompt and "keep it to one bullet" in prompt
    assert prompt.index("keep it to one bullet") < prompt.index("the other side")  # before the transcript
    assert any(s.speaker == "Ana" for s in tr.segments)  # the LLM's renames are applied
    saved = tr.path.read_text(encoding="utf-8")
    assert "The cluster is up." in saved and "Ana" in saved
    QGuiApplication.clipboard().setText("")
    win.btn_copy_sum.click()
    assert QGuiApplication.clipboard().text().startswith("## Summary")


def test_engine_loading_indicator(app, window):
    win, ctl, _tr = window
    ctl.stt_loading.emit(20.0)
    pump(app)
    assert win.load_bar.isVisible() and "s" in win.lbl_engine.text()
    ctl.stt = type("E", (), {"reason": "vocabulary", "name": "Whisper · iGPU (vocabulary)", "device": "GPU.0"})()
    ctl.stt_ready.emit(ctl.stt.name, "GPU.0")
    pump(app)
    assert not win.load_bar.isVisible() and "iGPU" in win.lbl_engine.text()
    assert "vocabulary" in win.lbl_engine.toolTip()


def test_every_preference_explains_itself(app, monkeypatch):
    from PySide6.QtWidgets import QLabel

    from localtranscriptor.audio import devices
    from localtranscriptor.config import AppConfig

    monkeypatch.setattr(devices, "list_sources", lambda: [])  # no PulseAudio on CI runners
    from localtranscriptor.ui.settings_dialog import SettingsDialog

    d = SettingsDialog(AppConfig())
    assert len(d.findChildren(QLabel, "hint")) >= 25
    for w in (d.device, d.language, d.vad, d.silence, d.threads, d.output, d.temperature, d.autostart):
        assert w.toolTip()


def test_reopening_the_window_keeps_the_live_transcript(app, window):
    from localtranscriptor import controller as C
    from localtranscriptor.transcript import Segment, Transcript

    win, ctl, tr = window
    live = Transcript(ctl.cfg.output_path, "meeting", "en")
    ctl.transcript = live
    win._on_mode(C.MEETING)  # a meeting starts: the view starts empty
    for i in range(3):
        s = Segment(f"11:00:0{i}", "system", "Participant 1", f"phrase number {i}")
        live.add(s)
        win._on_segment(s)
    win.close()  # closing hides the window to the tray; the meeting keeps recording
    pump(app)
    win.show()  # opened again from the tray
    pump(app)
    text = win.view.toPlainText()
    assert all(f"phrase number {i}" in text for i in range(3))
    s = Segment("11:00:09", "system", "Participant 1", "said while it was hidden")
    win._on_segment(s)
    assert "phrase number 0" in win.view.toPlainText() and "said while it was hidden" in win.view.toPlainText()


def test_stopping_from_the_tray_with_the_window_hidden_writes_the_minutes(app, window, monkeypatch):
    from localtranscriptor import controller as C
    from localtranscriptor.llm.clients import LLMClient
    from localtranscriptor.transcript import Segment, Transcript

    win, ctl, tr = window

    class FakeLLM(LLMClient):
        label = "fake"

        def stream(self, prompt):
            yield "===RENAMES===\n===END_RENAMES===\n## Minutes\n- Agreed on the plan."

    monkeypatch.setattr(C, "create_client", lambda cfg: FakeLLM())
    assert ctl.cfg.llm.auto_summary  # on by default
    live = Transcript(ctl.cfg.output_path, "meeting", "en")
    live.add(Segment("12:00:01", "system", "Participant 1", "Let's agree on the plan."))
    ctl.transcript = live
    ctl._stt_loaded.set()  # the speech engine already loaded (none is needed here)
    ctl._set_mode(C.MEETING)
    win.close()  # only the tray icon is left
    done = []
    ctl.summary_done.connect(lambda m, p: done.append(p))
    ctl.stop_meeting()  # what the tray's «Stop meeting» calls through toggle_meeting
    pump(app, lambda: done, 10)
    assert not win.isVisible()
    assert "Agreed on the plan." in live.path.read_text(encoding="utf-8")
