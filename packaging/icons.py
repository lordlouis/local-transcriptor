"""Render data/local-transcriptor.svg into build/icons/app.ico and app.icns (needs PySide6 and Pillow)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    from PIL import Image
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication, QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    _app = QGuiApplication.instance() or QGuiApplication([])
    out = ROOT / "build" / "icons"
    out.mkdir(parents=True, exist_ok=True)
    img = QImage(1024, 1024, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    QSvgRenderer(str(ROOT / "data" / "local-transcriptor.svg")).render(p)
    p.end()
    img.save(str(out / "app.png"))
    base = Image.open(out / "app.png")
    base.save(out / "app.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
    base.save(out / "app.icns")
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
