"""Help → About: version, links and the details worth pasting into a bug report."""
from __future__ import annotations

import platform
import sys

from PySide6.QtCore import Qt, QUrl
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
        bb.rejected.connect(self.reject)

        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addWidget(QLabel(_("Details for bug reports:")))
        lay.addWidget(self.info, 1)
        lay.addWidget(bb)
