"""Desktop application startup."""
from __future__ import annotations

import locale
import shutil
import signal
import subprocess
import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

from . import APP_ID, APP_NAME
from .config import DATA_DIR, AppConfig
from .controller import Controller
from .hardware import limit_cpu_threads
from .i18n import set_language, tr as _
from .ipc import IPCServer, send
from .platforms import IS_LINUX
from .ui.icons import app_svg, state_icon
from .ui.main_window import MainWindow
from .ui.settings_dialog import SettingsDialog
from .ui.setup_dialog import DoctorDialog, SetupDialog
from .ui.tray import Tray


def _icon_path() -> str:
    p = DATA_DIR / f"{APP_ID}.svg"
    if not p.exists():
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        p.write_text(app_svg(), encoding="utf-8")
    return str(p)


_TRAY: QSystemTrayIcon | None = None  # used for notifications on Windows/macOS


def desktop_notify(title: str, body: str, urgent: bool = False) -> None:
    """Linux: notify-send (more reliable than tray balloons on Wayland). Windows/macOS: tray balloon."""
    if not IS_LINUX:
        if _TRAY is not None:
            icon = QSystemTrayIcon.Warning if urgent else QSystemTrayIcon.Information
            _TRAY.showMessage(title, body, icon, 5000)
        return
    if shutil.which("notify-send"):
        subprocess.Popen(
            ["notify-send", "-a", APP_NAME, "-i", _icon_path(), "-t", "3500",
             "-u", "critical" if urgent else "normal",
             "-h", f"string:x-canonical-private-synchronous:{APP_ID}", title, body],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )


def run(argv: list[str]) -> int:
    cfg = AppConfig.load()
    from .stt.remote import migrate_auto

    if AppConfig.exists() and migrate_auto(cfg.stt):
        cfg.save()
    set_language(cfg.ui_language)
    limit_cpu_threads(cfg.cpu_threads)

    # Before QApplication: Qt registers the app ID with the desktop portal while it is
    # constructed, and the portal refuses a second registration on the same connection.
    QApplication.setApplicationName(APP_NAME)
    QApplication.setDesktopFileName(APP_ID)
    app = QApplication(argv)
    # Qt switches the C locale to the user's (es_ES: decimal comma). OpenVINO's compile
    # cache key depends on it, so Whisper compiled in a plain process would not be
    # reused here and the NPU compile (~2 min, holding the GIL) would freeze the window.
    locale.setlocale(locale.LC_NUMERIC, "C")
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(state_icon("idle"))

    # Single instance: if one is already running, just show it.
    if send("show"):
        return 0

    if not AppConfig.exists():
        # First run for this user/machine. Shown before building the UI so the chosen language applies.
        SetupDialog(cfg, None, first_run=True).exec()
        cfg.save()

    ctl = Controller(cfg)

    def open_settings():
        dlg = SettingsDialog(cfg, win)
        lang0 = cfg.ui_language
        if dlg.exec():
            if dlg.apply():
                ctl.reload_stt()
            ctl.apply_api_server()
            if cfg.ui_language != lang0:
                QMessageBox.information(win, APP_NAME, _("The interface language changes after restarting {app}.",
                                                        app=APP_NAME))
            win.llm.reload_prompts()
            if getattr(win, "on_shortcuts_changed", None):
                win.on_shortcuts_changed()
            win.refresh_shortcuts()
            ctl.mic.source = cfg.audio.mic_source
            ctl.mic.refresh(force=True)
            for m in (win.m_mic, win.m_sys):
                m.threshold = cfg.audio.vad_threshold

    def quit_app():
        if ctl.mode in ("meeting", "dictation"):
            if QMessageBox.question(win, APP_NAME, _("A recording is in progress. Stop it and quit?")) != QMessageBox.Yes:
                return
        ctl.shutdown()
        app.quit()

    win = MainWindow(ctl, open_settings)
    tray = None
    if QSystemTrayIcon.isSystemTrayAvailable():
        tray = Tray(ctl, win, open_settings, quit_app)
        tray.show()
        global _TRAY
        _TRAY = tray

    app.applicationStateChanged.connect(
        lambda st: setattr(ctl, "own_window_active", st == Qt.ApplicationState.ApplicationActive))
    ctl.notify.connect(lambda t, b: desktop_notify(t, b, urgent=t == _("Microphone off")))
    ctl.dictation_done.connect(lambda text, how: desktop_notify(_("Dictation {how}", how=how), text[:200]))
    ctl.summary_done.connect(lambda _m, p: desktop_notify(_("Summary ready"), p))
    ctl.summary_error.connect(lambda e: desktop_notify(_("LLM error"), e[:200], urgent=True))
    ctl.stt_error.connect(lambda e: desktop_notify(_("Speech engine"), e[:200], urgent=True))

    def open_setup(first_run: bool = False):
        if SetupDialog(cfg, win, first_run=first_run).exec():
            ctl.reload_stt()
            if getattr(win, "on_shortcuts_changed", None):
                win.on_shortcuts_changed()
            win.refresh_shortcuts()

    win.on_doctor = lambda: DoctorDialog(cfg, win).exec()
    win.on_setup = lambda: open_setup(False)
    ctl.model_missing.connect(lambda _p: (win.show(), open_setup(False)))

    ipc = IPCServer()
    ipc.listen()

    def on_cmd(cmd: str):
        if cmd == "dictate":
            ctl.toggle_dictation()
        elif cmd == "meeting":
            ctl.toggle_meeting(True)
        elif cmd == "meeting-sysonly":
            ctl.toggle_meeting(False)
        elif cmd == "summary":
            ctl.summarize()
        elif cmd == "show":
            win.showNormal()
            win.raise_()
            win.activateWindow()
        elif cmd == "quit":
            quit_app()

    ipc.command.connect(on_cmd)

    # Windows/macOS: the app registers the global shortcuts itself (GNOME does it on Linux).
    from .hotkeys import HotkeyService

    hotkeys = HotkeyService(app)
    hotkeys.triggered.connect(on_cmd)
    hotkeys.reload()
    if hotkeys.error:
        desktop_notify(_("Global shortcuts unavailable"), hotkeys.error[:200], urgent=True)
    win.on_shortcuts_changed = hotkeys.reload

    hidden = "--hidden" in argv or (cfg.start_hidden and tray is not None and "--show" not in argv)
    if not hidden or tray is None:
        win.show()

    ctl.start()

    # Ctrl+C in a terminal quits cleanly.
    signal.signal(signal.SIGINT, lambda *_args: quit_app())
    signal.signal(signal.SIGTERM, lambda *_args: (ctl.shutdown(), app.quit()))
    pulse = QTimer(interval=300, timeout=lambda: None)  # lets Python handle signals
    pulse.start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(run(sys.argv))
