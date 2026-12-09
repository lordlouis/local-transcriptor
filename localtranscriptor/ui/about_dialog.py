"""Help → About: version, links and the details worth pasting into a bug report."""
from __future__ import annotations

import platform
import sys

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QPlainTextEdit, QVBoxLayout

from .. import APP_NAME, __version__
from ..config import CONFIG_DIR, DATA_DIR
from ..i18n import tr as _
from .icons import state_icon

REPO = "https://github.com/lordlouis/local-transcriptor"


def system_info() -> str:
    from PySide6 import __version__ as pyside

    try:
        import openvino

        ov = openvino.__version__.split("-")[0]
    except Exception:  # noqa: BLE001
        ov = _("not installed")
    try:
        from ..hardware import detect

        devices = ", ".join(detect().ov_devices) or "CPU"
    except Exception:  # noqa: BLE001
        devices = "?"
    return "\n".join([
        f"{APP_NAME} {__version__}",
        f"{platform.system()} {platform.release()} ({platform.machine()})",
        f"Python {platform.python_version()} · {sys.prefix}",
        f"PySide6 {pyside} · OpenVINO {ov} · {devices}",
        f"{_('Settings')}: {CONFIG_DIR}",
        f"{_('Data and models')}: {DATA_DIR}",
    ])


class AboutDialog(QDialog):
    _checked = Signal(object)  # Release or the error text

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(_("About {app}", app=APP_NAME))
        self.resize(560, 440)
        icon = QLabel()
        icon.setPixmap(state_icon("idle").pixmap(72, 72))
        icon.setAlignment(Qt.AlignTop)
        desc = _("Local dictation and meeting transcription with Whisper on your NPU, GPU or CPU, "
                 "and summaries with the LLM you choose. Your audio never leaves this computer.")
        text = QLabel(
            f"<h2>{APP_NAME}</h2>"
            f"<p><b>{_('Version {version}', version=__version__)}</b></p>"
            f"<p>{desc}</p>"
            f"<p><a href='{REPO}'>{_('Source code')}</a> · "
            f"<a href='{REPO}/releases'>{_('Releases and updates')}</a> · "
            f"<a href='{REPO}/issues'>{_('Report a problem')}</a></p>"
            f"<p>{_('License: {license}', license='MIT')} · © Luis García</p>")
        text.setWordWrap(True)
        text.setTextFormat(Qt.RichText)
        text.setOpenExternalLinks(False)
        text.linkActivated.connect(lambda url: QDesktopServices.openUrl(QUrl(url)))
        top = QHBoxLayout()
        top.addWidget(icon)
        top.addWidget(text, 1)

        self.info = QPlainTextEdit(system_info())
        self.info.setReadOnly(True)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        copy = bb.addButton(_("Copy details"), QDialogButtonBox.ActionRole)
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.info.toPlainText()))
        self.btn_check = bb.addButton(_("Check for updates"), QDialogButtonBox.ActionRole)
        self.btn_check.clicked.connect(self._check)
        self.update_lbl = QLabel()
        self.update_lbl.setWordWrap(True)
        self.update_lbl.setTextFormat(Qt.RichText)
        self.update_lbl.linkActivated.connect(lambda url: QDesktopServices.openUrl(QUrl(url)))
        self._checked.connect(self._show_check)
        bb.rejected.connect(self.reject)

        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addWidget(self.update_lbl)
        lay.addWidget(QLabel(_("Details for bug reports:")))
        lay.addWidget(self.info, 1)
        lay.addWidget(bb)

    def _check(self) -> None:
        import threading

        from .. import updates

        self.btn_check.setEnabled(False)
        self.update_lbl.setText(_("Checking…"))

        def work():
            try:
                self._checked.emit(updates.latest())
            except Exception as exc:  # noqa: BLE001
                self._checked.emit(str(exc) or type(exc).__name__)

        threading.Thread(target=work, daemon=True).start()

    def _show_check(self, rel) -> None:
        from .. import updates

        self.btn_check.setEnabled(True)
        if isinstance(rel, str):
            self.update_lbl.setText(_("Could not check: {error}", error=rel))
        elif updates.is_newer(rel.version):
            links = f"<a href='{rel.url}'>{_('What is new')}</a>"
            if rel.installer:
                links = f"<a href='{rel.installer}'>{_('Download the installer')}</a> · " + links
            self.update_lbl.setText("<b>" + _("Version {version} is available.", version=rel.version) + "</b> "
                                    + links)
        else:
            self.update_lbl.setText(_("You have the latest version ({version}).", version=__version__))
