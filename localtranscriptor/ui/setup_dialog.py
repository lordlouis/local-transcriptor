"""First-run wizard and diagnostics dialog.

Checks dependencies, downloads the Whisper model if missing, lets the user pick the
LLM for summaries and offers global shortcuts and autostart for the current user.
"""
from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QKeySequence
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
    QFileDialog, QMessageBox, QProgressBar, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from .. import APP_NAME, desktop, fixes, models
from ..config import AppConfig
from ..doctor import FAIL, OK, WARN, run_checks
from ..i18n import LANGUAGES, language, set_language, tr as _
from ..platforms import IS_MAC, shortcut_label
from .stt_engine import STTEngineBox

COLORS = {OK: "#2ecc71", WARN: "#f39c12", FAIL: "#e74c3c"}
ICONS = {OK: "✔", WARN: "!", FAIL: "✘"}


# ---------------------------------------------------------------- shortcuts
_QT2GDK = {"Esc": "Escape", "Del": "Delete", "Ins": "Insert", "PgUp": "Page_Up", "PgDown": "Page_Down",
           "Backspace": "BackSpace", "Space": "space", "Return": "Return", "Enter": "KP_Enter",
           "Print": "Print", "Pause": "Pause", "Home": "Home", "End": "End", "Tab": "Tab"}
_GDK2QT = {v: k for k, v in _QT2GDK.items()}


def qt_to_gnome(seq: QKeySequence) -> str:
    """'Meta+Alt+D' -> '<Super><Alt>d'."""
    s = seq.toString(QKeySequence.PortableText)
    if not s:
        return ""
    parts = s.split(",")[0].split("+")
    mods = {"Ctrl": "<Control>", "Alt": "<Alt>", "Shift": "<Shift>", "Meta": "<Super>"}
    if IS_MAC:  # Qt's portable "Ctrl" is the Command key on macOS, "Meta" is Control
        mods.update({"Ctrl": "<Super>", "Meta": "<Control>"})
    key = parts[-1]
    key = key.lower() if len(key) == 1 else _QT2GDK.get(key, key)
    return "".join(mods.get(p, "") for p in parts[:-1]) + key


def gnome_to_qt(binding: str) -> QKeySequence:
    if not binding:
        return QKeySequence()
    rep = {"<Control>": "Ctrl+", "<Primary>": "Ctrl+", "<Alt>": "Alt+", "<Shift>": "Shift+", "<Super>": "Meta+"}
    if IS_MAC:
        rep.update({"<Control>": "Meta+", "<Primary>": "Meta+", "<Super>": "Ctrl+"})
    out = binding
    for k, v in rep.items():
        out = out.replace(k, v)
    mods, _sep, key = out.rpartition("+")
    key = key.upper() if len(key) == 1 else _GDK2QT.get(key, key)
    return QKeySequence(f"{mods}+{key}" if mods else key)


class ChecksTable(QTableWidget):
    def __init__(self, parent=None):
        super().__init__(0, 3, parent)
        self.setHorizontalHeaderLabels(["", _("Component"), _("Detail / fix")])
        self.verticalHeader().hide()
        self.setEditTriggers(QTableWidget.NoEditTriggers)
        self.setSelectionMode(QTableWidget.NoSelection)
        h = self.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(2, QHeaderView.Stretch)
        self.setWordWrap(True)

    def fill(self, checks) -> None:
        self.setRowCount(0)
        for ch in checks:
            r = self.rowCount()
            self.insertRow(r)
            st = QTableWidgetItem(ICONS[ch.status])
            st.setForeground(QColor(COLORS[ch.status]))
            st.setTextAlignment(Qt.AlignCenter)
            self.setItem(r, 0, st)
            self.setItem(r, 1, QTableWidgetItem(f"{ch.area}: {ch.name}"))
            txt = ch.detail
            if ch.status != OK and ch.fix:
                txt = (txt + "\n→ " if txt else "→ ") + ch.fix
            it = QTableWidgetItem(txt)
            it.setToolTip(txt)
            self.setItem(r, 2, it)
        self.resizeRowsToContents()


class FixAllBar(QWidget):
    """"Fix everything" button: one password prompt for all system fixes, then the user ones."""

    fixed = Signal(bool, bool)  # all fixes worked, a new login is needed
    _done = Signal(bool, bool, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.checks: list = []
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        self.label = QLabel()
        self.label.setWordWrap(True)
        self.button = QPushButton(_("Fix everything"))
        self.button.setDefault(False)
        self.button.setAutoDefault(False)
        h.addWidget(self.label, 1)
        h.addWidget(self.button)
        self.button.clicked.connect(self._run)
        self._done.connect(self._on_done)

    def update_checks(self, checks) -> None:
        self.checks = checks
        todo = fixes.fixable(checks)
        system = [c for c in todo if any(a != "whisper" for a in c.actions)]
        self.setVisible(bool(todo))
        names = ", ".join(c.name for c in todo)
        self.label.setText(_("Can be fixed automatically: {items}", items=names) +
                           ("  " + _("(asks for your password once)") if system else ""))

    def _run(self) -> None:
        self.button.setEnabled(False)
        self.label.setText(_("Fixing…"))
        log: list[str] = []

        def work():
            ok, relogin = fixes.apply(self.checks, log.append)
            self._done.emit(ok, relogin, "\n".join(log))

        threading.Thread(target=work, daemon=True).start()

    def _on_done(self, ok: bool, relogin: bool, log: str) -> None:
        self.button.setEnabled(True)
        msg = _("Done.") if ok else _("Some fixes failed.")
        if relogin:
            msg += " " + _("Log out and back in to finish (tray icon).")
        if log and not ok:
            msg += "\n" + log
        self.label.setText(msg)
        self.fixed.emit(ok, relogin)


class DoctorDialog(QDialog):
    def __init__(self, cfg: AppConfig, parent=None):
        super().__init__(parent)
        self.setWindowTitle(_("Diagnostics · {app}", app=APP_NAME))
        self.resize(820, 560)
        self.cfg = cfg
        self.table = ChecksTable()
        self.fix = FixAllBar()
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(_("Dependencies, accelerators and permissions on this machine:")))
        lay.addWidget(self.table)
        lay.addWidget(self.fix)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        again = bb.addButton(_("Check again"), QDialogButtonBox.ActionRole)
        again.clicked.connect(self.refresh)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.fix.fixed.connect(lambda *_a: self.refresh(keep_message=True))
        self.refresh()

    def refresh(self, keep_message: bool = False) -> None:
        checks = run_checks(self.cfg)
        self.table.fill(checks)
        # The Whisper download lives in the setup wizard, not here.
        for ch in checks:
            ch.actions = [a for a in ch.actions if a != "whisper"]
        msg = self.fix.label.text()
        self.fix.update_checks(checks)
        if keep_message:
            self.fix.setVisible(True)
            self.fix.label.setText(msg)


class SetupDialog(QDialog):
    """First run (or missing model)."""

    _progress = Signal(int, int, str)
    _finished = Signal(str)

    def __init__(self, cfg: AppConfig, parent=None, first_run: bool = True):
        super().__init__(parent)
        self.cfg = cfg
        self._cancel = False
        self._thread = None
        # Changes to the model are only kept if the user presses Finish.
        self._orig_model = (cfg.stt.model_id, cfg.stt.model_path)
        self.setWindowTitle(_("Set up {app}", app=APP_NAME))
        self.resize(880, 760)
        lay = QVBoxLayout(self)
        if first_run:
            text = ("<h2>" + _("Welcome to {app}", app=APP_NAME) + "</h2>" +
                    _("Let's check this machine and download what is needed."))
        elif models.whisper_ready(cfg):
            text = "<h3>" + _("Speech model") + "</h3>" + _("Choose the Whisper model this app loads.")
        elif cfg.stt.backend == "remote":
            text = ("<h3>" + _("Using a speech server") + "</h3>" +
                    _("Transcription runs on the service at {url}. A local model is optional: it is only "
                      "used when that service fails.", url=cfg.stt.remote_url))
        else:
            text = "<h3>" + _("The speech model is missing") + "</h3>" + _("Download it or choose an existing one.")
        intro = QLabel(text)
        intro.setWordWrap(True)
        top = QHBoxLayout()
        top.addWidget(intro, 1)
        self.cb_lang = QComboBox()
        for code, name in LANGUAGES.items():
            self.cb_lang.addItem(name, code)
        self.cb_lang.setCurrentIndex(max(0, self.cb_lang.findData(language())))
        self.cb_lang.setToolTip(_("Interface language (applies after restarting the app)"))
        if first_run:
            top.addWidget(self.cb_lang, 0, Qt.AlignTop)
        lay.addLayout(top)

        self.table = ChecksTable()
        checks = run_checks(cfg)
        self.table.fill(checks)
        self.fix = FixAllBar()
        self.fix.update_checks(checks)
        self.fix.button.clicked.connect(self._fix_all_download)
        self.fix.fixed.connect(lambda *_a: self._recheck())
        if first_run:
            lay.addWidget(self.table, 1)
            lay.addWidget(self.fix)

        # --- engine: local Whisper or a server/API
        self.engine = STTEngineBox(cfg.stt)
        self.engine.changed.connect(self._update_model_state)
        lay.addWidget(self.engine)

        # --- modelo
        box = QGroupBox(_("Speech model (Whisper OpenVINO)"))
        f = QFormLayout(box)
        self.cb_model = QComboBox()
        for m in models.WHISPER_MODELS:
            self.cb_model.addItem(f"{m.description}  ·  {m.size_mb} MB", ("id", m.id))
        found = [str(p) for p in models.find_existing_models([str(cfg.models_path)])]
        if cfg.stt.model_path and cfg.stt.model_path not in found:
            found.insert(0, cfg.stt.model_path)  # always offer the folder already configured
        for p in found:
            self.cb_model.addItem(_("Use existing: {path}", path=p), ("path", p))
        cur = ("path", cfg.stt.model_path) if cfg.stt.model_path else ("id", cfg.stt.model_id)
        # findData() does not match tuples (Qt stores them as lists), so compare by hand
        idx = next((i for i in range(self.cb_model.count()) if tuple(self.cb_model.itemData(i)) == cur), 0)
        self.cb_model.setCurrentIndex(idx)
        self.lbl_model = QLabel()
        self.bar = QProgressBar()
        self.bar.setVisible(False)
        row = QHBoxLayout()
        self.btn_dl = QPushButton(_("Download"))
        self.btn_cancel_dl = QPushButton(_("Cancel download"))
        self.btn_cancel_dl.setVisible(False)
        self.btn_pick = QPushButton(_("Use existing folder…"))
        self.btn_pick.clicked.connect(self._pick_existing)
        row.addWidget(self.lbl_model, 1)
        row.addWidget(self.btn_pick)
        row.addWidget(self.btn_dl)
        row.addWidget(self.btn_cancel_dl)
        f.addRow(_("Model"), self.cb_model)
        f.addRow(row)
        f.addRow(self.bar)
        lay.addWidget(box)

        # --- LLM
        if first_run:
            from .llm_panel import LLMPanel

            self.llm = LLMPanel(cfg)
            self.llm.setTitle(_("LLM for summaries (detected on this machine)"))
            lay.addWidget(self.llm)

        # --- desktop integration
        self.chk_auto = QCheckBox(_("Start {app} with the session (hidden in the tray)", app=APP_NAME))
        self.chk_keys = QCheckBox(_("Create global shortcuts: {dictate} dictation · {meeting} meeting",
                                    dictate=shortcut_label(desktop.SHORTCUTS["dictate"][2]),
                                    meeting=shortcut_label(desktop.SHORTCUTS["meeting"][2])))
        self.chk_legacy = QCheckBox()
        legacy = desktop.legacy_shortcuts()
        if legacy:
            self.chk_legacy.setText(_("Reuse your current dictar_global.sh shortcut ({key}) for {app}", key=legacy[0][1],
                                       app=APP_NAME))
            self.chk_legacy.setChecked(True)
        if first_run:
            ibox = QGroupBox(_("Desktop integration"))
            il = QVBoxLayout(ibox)
            self.chk_auto.setChecked(True)
            self.chk_keys.setChecked(desktop.shortcuts_available())
            self.chk_keys.setEnabled(desktop.shortcuts_available())
            il.addWidget(self.chk_auto)
            il.addWidget(self.chk_keys)
            if legacy:
                il.addWidget(self.chk_legacy)
            lay.addWidget(ibox)

        self.bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.bb.button(QDialogButtonBox.Ok).setText(_("Finish"))
        self.bb.accepted.connect(self._finish)
        self.bb.rejected.connect(self.reject)
        lay.addWidget(self.bb)

        self.cb_model.currentIndexChanged.connect(self._update_model_state)
        self.btn_dl.clicked.connect(self._download)
        self.btn_cancel_dl.clicked.connect(lambda: setattr(self, "_cancel", True))
        self._progress.connect(self._on_progress)
        self._finished.connect(self._on_finished)
        self._update_model_state()

    # ------------------------------------------------------------
    def _fix_all_download(self) -> None:
        """"Fix everything" also downloads the chosen speech model if it is missing."""
        self._apply_model_choice()
        if not models.whisper_ready(self.cfg) and self.btn_dl.isEnabled() and not self.engine.is_remote():
            self._download()

    def _recheck(self) -> None:
        msg = self.fix.label.text()
        checks = run_checks(self.cfg)
        self.table.fill(checks)
        self.fix.update_checks(checks)
        self.fix.setVisible(True)
        self.fix.label.setText(msg)

    def _apply_model_choice(self) -> None:
        kind, val = self.cb_model.currentData()
        if kind == "id":
            self.cfg.stt.model_id, self.cfg.stt.model_path = val, ""
        else:
            self.cfg.stt.model_path = val

    def _pick_existing(self) -> None:
        d = QFileDialog.getExistingDirectory(self, _("OpenVINO Whisper model folder"), str(Path.home()))
        if not d:
            return
        if not models.is_valid_model_dir(Path(d)):
            QMessageBox.warning(self, APP_NAME, _("That folder does not contain an OpenVINO Whisper model "
                                                  "(openvino_encoder_model.xml / decoder / tokenizer missing)."))
            return
        self.cb_model.addItem(_("Use existing: {path}", path=d), ("path", d))
        self.cb_model.setCurrentIndex(self.cb_model.count() - 1)

    def _update_model_state(self) -> None:
        self._apply_model_choice()
        ready = models.whisper_ready(self.cfg)
        self.lbl_model.setText(_("✔ Ready at {path}", path=models.whisper_path(self.cfg)) if ready
                               else _("Will be saved to {path}", path=models.whisper_path(self.cfg)))
        self.btn_dl.setEnabled(not ready)
        self.bb.button(QDialogButtonBox.Ok).setEnabled(ready or self.engine.is_remote())

    def _download(self) -> None:
        self._apply_model_choice()
        self._cancel = False
        self.bar.setVisible(True)
        self.btn_dl.setEnabled(False)
        self.btn_cancel_dl.setVisible(True)
        self.cb_model.setEnabled(False)

        def work():
            try:
                models.download_whisper(self.cfg, self._progress.emit, lambda: self._cancel)
                self._finished.emit("")
            except models.DownloadCancelled:
                self._finished.emit(_("Download cancelled (it will resume where it stopped)"))
            except Exception as exc:  # noqa: BLE001
                self._finished.emit(_("Error: {error}", error=exc))

        self._thread = threading.Thread(target=work, daemon=True)
        self._thread.start()

    def _on_progress(self, done: int, total: int, name: str) -> None:
        self.bar.setMaximum(max(1, total // 1_000_000))
        self.bar.setValue(done // 1_000_000)
        self.bar.setFormat(f"%p%  ·  {done / 1e6:.0f} / {total / 1e6:.0f} MB  ·  {name}")

    def _on_finished(self, err: str) -> None:
        self.btn_cancel_dl.setVisible(False)
        self.cb_model.setEnabled(True)
        if err:
            self.lbl_model.setText(err)
            self.btn_dl.setEnabled(True)
        else:
            self.bar.setVisible(False)
            self._update_model_state()
            self._recheck()

    def _finish(self) -> None:
        self._apply_model_choice()
        self.engine.apply(self.cfg.stt)
        lang = self.cb_lang.currentData()
        if lang != language():
            self.cfg.ui_language = lang
            set_language(lang)
        if self.chk_auto.isChecked():
            desktop.set_autostart(True)
        if self.chk_keys.isChecked():
            desktop.set_shortcut("dictate", desktop.SHORTCUTS["dictate"][2])
            desktop.set_shortcut("meeting", desktop.SHORTCUTS["meeting"][2])
        if self.chk_legacy.isChecked() and self.chk_legacy.text():
            desktop.replace_legacy()
        self.cfg.save()
        self.accept()

    def reject(self) -> None:
        self._cancel = True
        self.cfg.stt.model_id, self.cfg.stt.model_path = self._orig_model
        super().reject()
