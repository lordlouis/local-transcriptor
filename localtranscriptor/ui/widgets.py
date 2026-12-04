"""Helper widgets: level meter and microphone indicator."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from ..i18n import tr as _


class LevelMeter(QWidget):
    def __init__(self, label: str, parent=None):
        super().__init__(parent)
        self.label = label
        self.level = 0.0
        self.prob = 0.0
        self.threshold = 0.5
        self.setMinimumSize(160, 22)
        self._decay = QTimer(self, interval=80, timeout=self._fade)
        self._decay.start()

    def set_values(self, level: float, prob: float) -> None:
        self.level = max(level, self.level * 0.6)
        self.prob = prob
        self.update()

    def _fade(self) -> None:
        if self.level > 0.01:
            self.level *= 0.85
            self.prob *= 0.85
            self.update()

    def paintEvent(self, _event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        pal = self.palette()
        p.setPen(Qt.NoPen)
        p.setBrush(pal.alternateBase())
        p.drawRoundedRect(r, 6, 6)
        voice = self.prob >= self.threshold
        col = QColor("#2ecc71" if voice else "#4f8cff")
        p.setBrush(col)
        w = r.width() * min(1.0, self.level)
        p.drawRoundedRect(QRectF(r.x(), r.y(), w, r.height()), 6, 6)
        p.setPen(pal.text().color())
        p.drawText(r.adjusted(8, 0, -8, 0), Qt.AlignVCenter | Qt.AlignLeft,
                   f"{'● ' if voice else ''}{self.label}")
        p.drawText(r.adjusted(8, 0, -8, 0), Qt.AlignVCenter | Qt.AlignRight, _("voice {pct}%", pct=int(self.prob * 100)))


class MicIndicator(QWidget):
    """Green/red pill showing the real microphone state."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 4, 10, 4)
        self.dot = QLabel("●")
        self.text = QLabel(_("Microphone: checking…"))
        lay.addWidget(self.dot)
        lay.addWidget(self.text)
        self.set_state(None)

    def set_state(self, st) -> None:
        if st is None:
            color, txt = "#95a5a6", _("Microphone: checking…")
        elif st.is_off:
            color, txt = "#e74c3c", st.describe()
        else:
            color, txt = "#2ecc71", st.describe()
        self.dot.setStyleSheet(f"color:{color}; font-size:16px;")
        self.text.setText(txt)
        self.setStyleSheet(f"MicIndicator{{border:1px solid {color}; border-radius:12px;}}")
        self.setToolTip(getattr(st, "source", "") if st else "")
