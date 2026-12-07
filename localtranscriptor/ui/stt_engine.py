"""Where speech becomes text: Whisper in this app, or a server/API (OpenAI-compatible).

Shared by the setup wizard and Preferences → Speech to text.
"""
from __future__ import annotations

import threading

from PySide6.QtCore import Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QRadioButton, QVBoxLayout, QWidget,
)

from ..config import STTConfig
from ..i18n import language, tr as _
from ..stt import remote


class STTEngineBox(QGroupBox):
    changed = Signal()
    _tested = Signal(str, bool)

    def __init__(self, stt: STTConfig, parent=None):
        super().__init__(_("Speech-to-text engine"), parent)
        self._stt = stt
        lay = QVBoxLayout(self)
        self.rb_local = QRadioButton(_("Local, in this app (recommended)"))
        self.rb_local.setToolTip(_("Whisper runs on this machine's NPU, GPU or CPU. The audio never leaves it."))
        self.rb_remote = QRadioButton(_("Server or API"))
        self.rb_remote.setToolTip(_("A Whisper server shared with other apps, or a cloud service."))
        grp = QButtonGroup(self)
        grp.addButton(self.rb_local)
        grp.addButton(self.rb_remote)
        row = QHBoxLayout()
        row.addWidget(self.rb_local)
        row.addWidget(self.rb_remote)
        row.addStretch(1)
        lay.addLayout(row)

        self.remote = QWidget()
        f = QFormLayout(self.remote)
        f.setContentsMargins(0, 0, 0, 0)
        self.cb_provider = QComboBox()
        for p in remote.providers():
            self.cb_provider.addItem(p.label, p.id)
        self.ed_url = QLineEdit(stt.remote_url)
        self.ed_url.setPlaceholderText("https://…/v1/audio/transcriptions")
        self.ed_key = QLineEdit(stt.remote_api_key)
        self.ed_key.setEchoMode(QLineEdit.PasswordEchoOnEdit)
        self.cb_model = QComboBox()
        self.cb_model.setEditable(True)
        self.btn_test = QPushButton(_("Test connection"))
        self.lbl_test = QLabel()
        self.lbl_test.setWordWrap(True)
        test_row = QHBoxLayout()
        test_row.addWidget(self.btn_test)
        test_row.addWidget(self.lbl_test, 1)
        self.lbl_privacy = QLabel("⚠ " + _("With an API, the audio of your dictations and meetings is sent to "
                                           "that provider."))
        self.lbl_privacy.setWordWrap(True)
        self.lbl_privacy.setStyleSheet("color: #d35400;")
        self.chk_fallback = QCheckBox(_("If the server fails, use local Whisper"))
        self.chk_fallback.setChecked(stt.fallback_local)
        self.btn_prompt = QPushButton(_("Copy prompt"))
        self.btn_prompt.setToolTip(_("Copies a question to paste into any AI assistant: which cloud services "
                                     "offer this, their models, prices and limits."))
        help_row = QHBoxLayout()
        help_lbl = QLabel(_("Which service to use? Ask your assistant:"))
        help_lbl.setWordWrap(True)
        help_row.addWidget(help_lbl, 1)
        help_row.addWidget(self.btn_prompt)
        f.addRow(_("Provider"), self.cb_provider)
        f.addRow(_("URL"), self.ed_url)
        f.addRow(_("API key"), self.ed_key)
        f.addRow(_("Model"), self.cb_model)
        f.addRow(test_row)
        f.addRow(self.lbl_privacy)
        f.addRow(self.chk_fallback)
        f.addRow(help_row)
        lay.addWidget(self.remote)

        (self.rb_remote if stt.backend == "remote" else self.rb_local).setChecked(True)
        self.cb_provider.setCurrentIndex(max(0, self.cb_provider.findData(stt.remote_provider)))
        self._fill_provider(keep=True)
        if stt.remote_model:
            self.cb_model.setCurrentText(stt.remote_model)
        self._update()

        self.rb_remote.toggled.connect(self._update)
        self.cb_provider.currentIndexChanged.connect(lambda _i: self._fill_provider(keep=False))
        self.btn_test.clicked.connect(self._test)
        self.btn_prompt.clicked.connect(self._copy_prompt)
        self._tested.connect(self._on_tested)
        self.ed_key.textChanged.connect(lambda _t: self._key_hint())
        for sig in (self.rb_remote.toggled, self.cb_provider.currentIndexChanged, self.ed_url.textChanged,
                    self.ed_key.textChanged, self.cb_model.currentTextChanged):
            sig.connect(lambda *_a: self.changed.emit())

    # ------------------------------------------------------------
    def is_remote(self) -> bool:
        return self.rb_remote.isChecked()

    def _fill_provider(self, keep: bool) -> None:
        p = remote.provider(self.cb_provider.currentData())
        if not keep and p.url:
            self.ed_url.setText(p.url)
        self.ed_url.setReadOnly(p.id not in ("custom", "local-server"))
        self.cb_model.clear()
        self.cb_model.addItems(list(p.models))
        self.cb_model.lineEdit().setPlaceholderText(_("as the server decides") if not p.models else "")
        if not keep:
            self.ed_key.setText(p.key_env)  # the usual variable name; the user may paste the key instead
        self.ed_key.setPlaceholderText(_("not needed") if not p.key_env else
                                       _("the key, or the variable that holds it ({env})", env=p.key_env))
        self.lbl_test.clear()
        self._update()

    def _update(self) -> None:
        self.remote.setVisible(self.is_remote())
        self.lbl_privacy.setVisible(self.cb_provider.currentData() != "local-server")
        self._key_hint()

    def _key_hint(self) -> None:
        val = self.ed_key.text().strip()
        if remote.is_env_name(val):
            self.ed_key.setToolTip(_("Read from {env}: {state}", env=val,
                                     state=_("found") if remote.resolve_key(val) else _("not set")))
        else:
            self.ed_key.setToolTip("")

    def _test(self) -> None:
        self.btn_test.setEnabled(False)
        self.lbl_test.setText(_("Sending one second of silence…"))
        url, key, model = self.ed_url.text().strip(), remote.resolve_key(self.ed_key.text()), self._model()
        lang = self._stt.language

        def work():
            from ..stt.engines import test_remote

            try:
                secs = test_remote(url, key, model, lang)
                self._tested.emit(_("✔ It works · answered in {ms} ms", ms=round(secs * 1000)), True)
            except Exception as exc:  # noqa: BLE001
                self._tested.emit("✘ " + str(exc), False)

        threading.Thread(target=work, daemon=True).start()

    def _on_tested(self, text: str, ok: bool) -> None:
        self.btn_test.setEnabled(True)
        self.lbl_test.setStyleSheet("color: #27ae60;" if ok else "color: #c0392b;")
        self.lbl_test.setText(text)

    def _copy_prompt(self) -> None:
        QGuiApplication.clipboard().setText(remote.HELP_PROMPT.get(language(), remote.HELP_PROMPT["en"]))
        self.btn_prompt.setText(_("Copied ✔"))

    def _model(self) -> str:
        p = remote.provider(self.cb_provider.currentData())
        return self.cb_model.currentText().strip() or next(iter(p.models), "") or "whisper"

    def apply(self, stt: STTConfig) -> None:
        stt.backend = "remote" if self.is_remote() else "local"
        stt.remote_provider = self.cb_provider.currentData()
        stt.remote_url = self.ed_url.text().strip()
        stt.remote_api_key = self.ed_key.text().strip()
        p = remote.provider(stt.remote_provider)
        model = self.cb_model.currentText().strip()
        stt.remote_model = "" if model == next(iter(p.models), "") else model
        stt.fallback_local = self.chk_fallback.isChecked()
