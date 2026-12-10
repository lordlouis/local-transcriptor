"""State icons drawn at runtime (sharp at any scale)."""
from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

COLORS = {
    "idle": "#4f8cff",
    "dictation": "#e53935",
    "meeting": "#8e44ad",
    "processing": "#f39c12",
    "muted": "#7f8c8d",
    "error": "#c0392b",
}


def _draw_mic(p: QPainter, s: float, color: QColor, slashed: bool) -> None:
    pen = QPen(color, s * 0.08, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawRoundedRect(QRectF(s * 0.37, s * 0.12, s * 0.26, s * 0.46), s * 0.13, s * 0.13)
    p.setBrush(Qt.NoBrush)
    p.setPen(pen)
    path = QPainterPath()
    path.moveTo(s * 0.25, s * 0.45)
    path.cubicTo(s * 0.25, s * 0.78, s * 0.75, s * 0.78, s * 0.75, s * 0.45)
    p.drawPath(path)
    p.drawLine(QPointF(s * 0.5, s * 0.70), QPointF(s * 0.5, s * 0.86))
    p.drawLine(QPointF(s * 0.36, s * 0.88), QPointF(s * 0.64, s * 0.88))
    if slashed:
        p.setPen(QPen(QColor("#ffffff"), s * 0.16, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(s * 0.2, s * 0.15), QPointF(s * 0.82, s * 0.85))
        p.setPen(QPen(color, s * 0.08, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(s * 0.2, s * 0.15), QPointF(s * 0.82, s * 0.85))


@lru_cache(maxsize=32)
def state_icon(state: str, muted: bool = False) -> QIcon:
    icon = QIcon()
    color = QColor(COLORS["muted"] if muted and state == "idle" else COLORS.get(state, COLORS["idle"]))
    for size in (16, 22, 24, 32, 48, 64, 128, 256):
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        _draw_mic(p, float(size), color, muted)
        if state in ("dictation", "meeting"):  # recording dot
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#ff1744"))
            r = size * 0.15
            p.drawEllipse(QPointF(size - r - 1, r + 1), r, r)
        p.end()
        icon.addPixmap(pm)
    return icon


def app_svg() -> str:
    """Application icon SVG (for the .desktop launcher)."""
    return """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">
  <defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="#4f8cff"/><stop offset="1" stop-color="#8e44ad"/></linearGradient></defs>
  <rect x="8" y="8" width="240" height="240" rx="56" fill="url(#g)"/>
  <rect x="98" y="44" width="60" height="110" rx="30" fill="#fff"/>
  <path d="M70 120c0 80 116 80 116 0" fill="none" stroke="#fff" stroke-width="16" stroke-linecap="round"/>
  <path d="M128 182v26M96 212h64" stroke="#fff" stroke-width="16" stroke-linecap="round"/>
  <path d="M196 70v40M212 80v20M180 80v20" stroke="#fff" stroke-width="8" stroke-linecap="round" opacity=".8"/>
</svg>
"""


def set_icon(button, theme: str, text: str) -> None:
    """A theme icon on the button, or its text where the desktop has no such icon (Windows, macOS)."""
    from PySide6.QtWidgets import QToolButton

    icon = QIcon()
    for name in (theme, theme + "-symbolic"):  # some themes ship only the symbolic one (Yaru: document-edit)
        icon = QIcon.fromTheme(name)
        if not icon.isNull():
            break
    button.setText(text)
    if icon.isNull():
        button.setIcon(QIcon())
        button.setToolButtonStyle(Qt.ToolButtonTextOnly)
    else:
        button.setIcon(icon)
        button.setToolButtonStyle(Qt.ToolButtonIconOnly)
    if isinstance(button, QToolButton):
        button.setAutoRaise(True)


def icon_button(theme: str, text: str, tip: str = ""):
    from PySide6.QtWidgets import QToolButton

    b = QToolButton()
    set_icon(b, theme, text)
    b.setToolTip(tip or text)
    return b
