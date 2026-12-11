"""Where speech becomes text: Whisper in this app, or a server or cloud service.

Shared by the setup wizard and Preferences → Speech to text.
"""
from __future__ import annotations

import html
import threading

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QRadioButton, QVBoxLayout, QWidget,
)

from ..config import STTConfig
from ..i18n import tr as _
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
        self.rb_remote = QRadioButton(_("Cloud service or server"))
        self.rb_remote.setToolTip(_("For computers where local Whisper is slow: a cloud service transcribes "
                                    "the audio. Several have a free plan; you only paste a key."))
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
        self._form = f
        self.cb_provider = QComboBox()
        for p in remote.providers():
            self.cb_provider.addItem(p.label, p.id)
        self.lbl_info = QLabel()  # free plan or price, vocabulary, privacy, where to get a key
        self.lbl_info.setWordWrap(True)
        self.lbl_info.setTextFormat(Qt.RichText)
        self.lbl_info.setOpenExternalLinks(True)
        self.lbl_info.setObjectName("providerInfo")
        self.lbl_info.setStyleSheet("#providerInfo { background: palette(alternate-base); border-radius: 6px;"
                                    " padding: 8px; }")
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
        self.chk_fallback = QCheckBox(_("If the service fails, use local Whisper"))
        self.chk_fallback.setChecked(stt.fallback_local)
        self.chk_fallback.setToolTip(_("Needs the local model downloaded. On a slow computer the phrases take "
                                       "longer, but none is lost."))
        f.addRow(_("Provider"), self.cb_provider)
        f.addRow(self.lbl_info)
        f.addRow(_("URL"), self.ed_url)
        f.addRow(_("API key"), self.ed_key)
        f.addRow(_("Model"), self.cb_model)
        f.addRow(test_row)
        f.addRow(self.chk_fallback)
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
        if not keep:
            if p.id == "local-server":
                self.ed_url.setText(p.url)
            if remote.is_env_name(self.ed_key.text()):
                self.ed_key.clear()  # an older version wrote the variable name here
        self._form.setRowVisible(self.ed_url, not p.fixed_url)  # a listed service needs only its key
        self._form.setRowVisible(self.ed_key, p.id != "local-server")
        self.cb_model.clear()
        self.cb_model.addItems(list(p.models))
        self.cb_model.lineEdit().setPlaceholderText(_("as the server decides") if not p.models else "")
        self.ed_key.setPlaceholderText(
            _("paste your key here (or leave it empty if {env} is set)", env=p.key_env) if p.key_env
            else _("paste your key here, if the service asks for one"))
        self.lbl_info.setText(self._info(p))
        self.lbl_test.clear()
        self._update()

    @staticmethod
    def _info(p) -> str:
        def row(title: str, text: str) -> str:
            return f"<b>{html.escape(title)}:</b> {html.escape(text)}<br>" if text else ""

        out = row(_("Cost"), p.cost) + row(_("Vocabulary"), p.vocab)
        if p.privacy:
            color = "#2e7d32" if p.id == "local-server" else "#d35400"
            out += f'<span style="color:{color}">{html.escape(p.privacy)}</span><br>'
        if p.key_url:
            out += (f'<a href="{p.key_url}">{html.escape(_("Get a key at {site} →", site=p.key_url.split("/")[2]))}'
                    "</a> " + html.escape(_("(sign in, create the key and paste it below)")))
        return out.removesuffix("<br>")

    def _update(self) -> None:
        self.remote.setVisible(self.is_remote())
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
        p = remote.provider(self.cb_provider.currentData())
        url = p.url if p.fixed_url else self.ed_url.text().strip()
        key = remote.resolve_key(self.ed_key.text()) or remote.resolve_key(p.key_env)
        model, lang = self._model(), self._stt.language
        if p.key_env and not key:
            self._on_tested(_("✘ Paste the key first. {where}", where=_("Get one at {site}.",
                                                                        site=p.key_url.split("/")[2])), False)
            return

        def work():
            from ..stt.engines import test_remote

            try:
                secs = test_remote(url, key, model, lang, p)
                self._tested.emit(_("✔ It works · answered in {ms} ms", ms=round(secs * 1000)), True)
            except Exception as exc:  # noqa: BLE001
                self._tested.emit("✘ " + str(exc), False)

        threading.Thread(target=work, daemon=True).start()

    def _on_tested(self, text: str, ok: bool) -> None:
        self.btn_test.setEnabled(True)
        self.lbl_test.setStyleSheet("color: #27ae60;" if ok else "color: #c0392b;")
        self.lbl_test.setText(text)

    def _model(self) -> str:
        p = remote.provider(self.cb_provider.currentData())
        return self.cb_model.currentText().strip() or next(iter(p.models), "") or "whisper"

    def apply(self, stt: STTConfig) -> None:
        stt.backend = "remote" if self.is_remote() else "local"
        stt.remote_provider = self.cb_provider.currentData()
        if not remote.provider(stt.remote_provider).fixed_url:
            stt.remote_url = self.ed_url.text().strip()
        stt.remote_api_key = self.ed_key.text().strip()
        p = remote.provider(stt.remote_provider)
        model = self.cb_model.currentText().strip()
        stt.remote_model = "" if model == next(iter(p.models), "") else model
        stt.fallback_local = self.chk_fallback.isChecked()
