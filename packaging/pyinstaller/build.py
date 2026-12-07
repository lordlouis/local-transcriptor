"""Build the Windows or macOS binary of Local Transcriptor.

    pip install .[npu,build]
    python packaging/pyinstaller/build.py

Output in dist/:
  Windows  LocalTranscriptor-<version>-windows-x64.zip   (unzip, run LocalTranscriptor.exe)
  macOS    LocalTranscriptor-<version>-macos-<arch>.dmg  (drag the app to Applications)

The binaries are not signed: Windows SmartScreen and macOS Gatekeeper warn the first time.
"""
from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIST, BUILD = ROOT / "dist", ROOT / "build"


def version() -> str:
    v = os.environ.get("VERSION") or re.search(r'^version = "(.+)"', (ROOT / "pyproject.toml").read_text(),
                                                re.M).group(1)
    return v.removeprefix("v")


def make_icons() -> None:
    """Render data/local-transcriptor.svg into .ico (Windows) and .icns (macOS)."""
    from PIL import Image
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication, QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    _app = QGuiApplication.instance() or QGuiApplication([])
    out = BUILD / "icons"
    out.mkdir(parents=True, exist_ok=True)
    renderer = QSvgRenderer(str(ROOT / "data" / "local-transcriptor.svg"))
    img = QImage(1024, 1024, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    renderer.render(p)
    p.end()
    png = out / "app.png"
    img.save(str(png))
    base = Image.open(png)
    base.save(out / "app.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
    if sys.platform == "darwin":
        base.save(out / "app.icns")


def package(ver: str) -> Path:
    if sys.platform == "win32":
        name = f"LocalTranscriptor-{ver}-windows-x64"
        archive = shutil.make_archive(str(DIST / name), "zip", DIST, "LocalTranscriptor")
        return Path(archive)
    if sys.platform == "darwin":
        arch = "arm64" if platform.machine() == "arm64" else "x64"
        dmg = DIST / f"LocalTranscriptor-{ver}-macos-{arch}.dmg"
        stage = BUILD / "dmg"
        shutil.rmtree(stage, ignore_errors=True)
        stage.mkdir(parents=True)
        shutil.copytree(DIST / "Local Transcriptor.app", stage / "Local Transcriptor.app", symlinks=True)
        (stage / "Applications").symlink_to("/Applications")
        dmg.unlink(missing_ok=True)
        subprocess.check_call(["hdiutil", "create", "-volname", "Local Transcriptor", "-srcfolder", str(stage),
                               "-ov", "-format", "UDZO", str(dmg)])
        return dmg
    raise SystemExit("Linux uses packaging/build-deb.sh")


def main() -> int:
    ver = version()
    print(f"==> Local Transcriptor {ver} for {sys.platform}/{platform.machine()}")
    make_icons()
    env = dict(os.environ, LT_VERSION=ver)
    subprocess.check_call([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                           "--distpath", str(DIST), "--workpath", str(BUILD / "pyinstaller"),
                           str(ROOT / "packaging" / "pyinstaller" / "local-transcriptor.spec")], env=env)
    out = package(ver)
    print(f"==> {out} ({out.stat().st_size / 1e6:.0f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
