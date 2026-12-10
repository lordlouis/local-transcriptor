"""Install speaker identification (torch + speechbrain) with a log and a cancel button."""
from __future__ import annotations

import threading

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QPlainTextEdit, QProgressBar, QVBoxLayout

from .. import extras
from ..config import AppConfig
from ..i18n import tr as _


class DiarizationInstallDialog(QDialog):
    _line = Signal(str)
    _done = Signal(str)  # "" = ok, otherwise the error

    def __init__(self, cfg: AppConfig, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.ok = False
        self._cancel = False
        self._running = True
        self.setWindowTitle(_("Speaker identification"))
        self.resize(640, 380)
        lay = QVBoxLayout(self)
        info = QLabel(_("Tells the participants apart in the system audio (Participant 1, 2…), on the CPU. "
                        "Downloads torch and speechbrain (~{mb} MB) into your user folder: it is kept when "
                        "{app} is updated and needs no administrator password.", mb=extras.DIARIZATION_MB,
                        app="Local Transcriptor"))
        info.setWordWrap(True)
        lay.addWidget(info)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        lay.addWidget(self.bar)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(400)
        lay.addWidget(self.log, 1)
        self.bb = QDialogButtonBox(QDialogButtonBox.Cancel)
        self.bb.rejected.connect(self.reject)
        lay.addWidget(self.bb)
        self._line.connect(self.log.appendPlainText)
        self._done.connect(self._finished)
        threading.Thread(target=self._work, daemon=True).start()

    def _work(self) -> None:
        try:
            extras.install_diarization(self.cfg.ecapa_path, self._line.emit, lambda: self._cancel)
            self._done.emit("")
        except Exception as exc:  # noqa: BLE001
            self._done.emit(str(exc))

    def reject(self) -> None:
        """Cancel (or Esc, or closing the window): stop the download first, close when it is over."""
        if self._running:
            self._cancel = True
            self.log.appendPlainText(_("Cancelling…"))
            return
        self.done(QDialog.Accepted if self.ok else QDialog.Rejected)

    def _finished(self, err: str) -> None:
        self._running = False
        self.bar.setRange(0, 1)
        self.bar.setValue(1)
        self.bb.setStandardButtons(QDialogButtonBox.Close)
        if err:
            self.log.appendPlainText("✘ " + err)
        else:
            self.ok = True
            self.cfg.diarization.enabled = True
            self.cfg.save()
            self.log.appendPlainText("✔ " + _("Ready: the next meeting tells the participants apart."))
