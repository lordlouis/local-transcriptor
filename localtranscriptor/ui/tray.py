"""Tray icon (StatusNotifierItem, works with Ubuntu's AppIndicator extension)."""
from __future__ import annotations

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from .. import APP_NAME
from ..controller import DICTATION, IDLE, MEETING, PROCESSING, Controller
from ..i18n import tr as _
from .icons import state_icon

TOOLTIPS = {
    IDLE: "ready",
    DICTATION: "dictating…",
    MEETING: "transcribing meeting",
    PROCESSING: "processing…",
}


class Tray(QSystemTrayIcon):
    def __init__(self, ctl: Controller, window, on_settings, on_quit):
        super().__init__(state_icon(IDLE))
        self.ctl = ctl
        self.window = window
        self._mode = IDLE
        self._muted = False

        m = QMenu()
        self.a_show = QAction(_("Open window"), m, triggered=self.show_window)
        self.a_dict = QAction(_("Dictate"), m, triggered=ctl.toggle_dictation)
        self.a_meet = QAction(_("Transcribe meeting / system"), m,
                              triggered=lambda: ctl.toggle_meeting(window.chk_mic.isChecked()))
        self.a_sum = QAction(_("Summarize the last meeting"), m, triggered=lambda: ctl.summarize())
        self.a_mic = QAction(_("Microphone: checking…"), m)
        self.a_mic.setEnabled(False)
        m.addAction(self.a_show)
        m.addSeparator()
        m.addActions([self.a_dict, self.a_meet, self.a_sum])
        m.addSeparator()
        m.addAction(self.a_mic)
        m.addAction(QAction(_("Preferences…"), m, triggered=on_settings))
        m.addAction(QAction(_("About {app}…", app=APP_NAME), m, triggered=lambda: window.show_about()))
        m.addSeparator()
        m.addAction(QAction(_("Quit"), m, triggered=on_quit))
        self._menu = m
        self.setContextMenu(m)
        self.activated.connect(self._on_activated)

        ctl.mode_changed.connect(self._on_mode)
        ctl.mic_state.connect(self._on_mic)
        self._refresh()

    def show_window(self) -> None:
        self.window.showNormal()
        self.window.raise_()
        self.window.activateWindow()

    def _on_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            if self.window.isVisible():
                self.window.hide()
            else:
                self.show_window()

    def _on_mode(self, mode: str) -> None:
        self._mode = mode
        self.a_dict.setText(_("Stop dictation") if mode == DICTATION else _("Dictate"))
        self.a_meet.setText(_("Stop meeting") if mode == MEETING else _("Transcribe meeting / system"))
        self.a_dict.setEnabled(mode in (IDLE, DICTATION))
        self.a_meet.setEnabled(mode in (IDLE, MEETING))
        self._refresh()

    def _on_mic(self, st) -> None:
        self._muted = st.is_off
        self.a_mic.setText(("🔴 " if st.is_off else "🟢 ") + st.describe())
        self._refresh()

    def _refresh(self) -> None:
        self.setIcon(state_icon(self._mode, self._muted))
        tip = f"{APP_NAME} · {_(TOOLTIPS[self._mode])}" if self._mode in TOOLTIPS else APP_NAME
        if self._muted:
            tip += " · " + _("microphone off")
        self.setToolTip(tip)
