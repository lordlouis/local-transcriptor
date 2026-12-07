"""Build the light installer for Windows or macOS (Linux uses packaging/build-deb.sh).

    pip install .[build]     # Pillow and PySide6, for the icons
    python packaging/build-installer.py

The installer carries only the app's wheel, uv and the pinned requirements (~20 MB).
Python 3.12 and the dependencies (~450 MB) are downloaded while installing.

  Windows  dist/LocalTranscriptor-<version>-windows-x64-setup.exe   (Inno Setup 6, per user)
  macOS    dist/LocalTranscriptor-<version>-macos-arm64.pkg         (installs in /Applications)

Neither is signed: SmartScreen and Gatekeeper warn the first time.
"""
from __future__ import annotations

import os
import plistlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST, BUILD = ROOT / "dist", ROOT / "build"
sys.path.insert(0, str(ROOT / "packaging"))


def version() -> str:
    v = os.environ.get("VERSION") or re.search(r'^version = "(.+)"', (ROOT / "pyproject.toml").read_text(),
                                                re.M).group(1)
    return v.removeprefix("v")


def build_wheel(dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    subprocess.check_call([sys.executable, "-m", "pip", "wheel", "--no-deps", "-q", "-w", str(dest), str(ROOT)])
    return next(dest.glob("local_transcriptor-*.whl"))


def stage(target: str, dest: Path) -> None:
    import icons
    import uv

    shutil.rmtree(dest, ignore_errors=True)
    build_wheel(dest / "wheels")
    uv.fetch(target, dest)
    req = {"windows": "windows-x64.txt", "macos": "macos-arm64.txt"}[target]
    shutil.copy(ROOT / "packaging" / "requirements" / req, dest / "requirements.txt")
    icons.main()


def iscc() -> str:
    for c in (shutil.which("iscc"), shutil.which("ISCC"),
              r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe", r"C:\Program Files\Inno Setup 6\ISCC.exe",
              os.path.expandvars(r"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe")):
        if c and Path(c).exists():
            return c
    raise SystemExit("Inno Setup 6 not found (choco install innosetup, or winget install JRSoftware.InnoSetup)")


def windows(ver: str) -> Path:
    st = BUILD / "installer" / "windows"
    stage("windows", st)
    shutil.copy(BUILD / "icons" / "app.ico", st / "app.ico")
    subprocess.check_call([iscc(), f"/DAppVersion={ver}", str(ROOT / "packaging" / "windows" / "local-transcriptor.iss")])
    return DIST / f"LocalTranscriptor-{ver}-windows-x64-setup.exe"


BUNDLE_ID = "io.github.lordlouis.local-transcriptor"


def info_plist(ver: str) -> dict:
    return {
        "CFBundleName": "Local Transcriptor",
        "CFBundleDisplayName": "Local Transcriptor",
        "CFBundleIdentifier": BUNDLE_ID,
        "CFBundleExecutable": "LocalTranscriptor",
        "CFBundleIconFile": "app.icns",
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": ver,
        "CFBundleVersion": ver,
        "LSMinimumSystemVersion": "12.0",
        "NSHighResolutionCapable": True,
        "NSMicrophoneUsageDescription": "Local Transcriptor records your microphone to transcribe it on this Mac.",
    }


# pkgbuild component list: always install in /Applications (not wherever another copy
# with the same bundle id is found) and replace the previous version.
COMPONENT_PLIST = [{
    "RootRelativeBundlePath": "Local Transcriptor.app",
    "BundleIsRelocatable": False,
    "BundleIsVersionChecked": False,
    "BundleHasStrictIdentifier": False,
    "BundleOverwriteAction": "upgrade",
}]


def macos(ver: str) -> Path:
    mac = ROOT / "packaging" / "macos"
    root = BUILD / "installer" / "macos-root"
    shutil.rmtree(root, ignore_errors=True)
    contents = root / "Local Transcriptor.app" / "Contents"
    res = contents / "Resources"
    stage("macos", res)
    (contents / "MacOS").mkdir(parents=True)
    shutil.copy(mac / "LocalTranscriptor", contents / "MacOS" / "LocalTranscriptor")
    shutil.copy(mac / "install-env.sh", res / "install-env.sh")
    shutil.copy(BUILD / "icons" / "app.icns", res / "app.icns")
    with open(contents / "Info.plist", "wb") as f:
        plistlib.dump(info_plist(ver), f)
    for f in (contents / "MacOS" / "LocalTranscriptor", res / "install-env.sh", res / "uv"):
        f.chmod(0o755)
    DIST.mkdir(exist_ok=True)
    component = BUILD / "installer" / "local-transcriptor-component.pkg"
    component_plist = BUILD / "installer" / "component.plist"
    with open(component_plist, "wb") as f:
        plistlib.dump(COMPONENT_PLIST, f)
    subprocess.check_call(["pkgbuild", "--root", str(root), "--component-plist", str(component_plist),
                           "--scripts", str(mac / "scripts"), "--identifier", BUNDLE_ID,
                           "--version", ver, "--install-location", "/Applications", str(component)])
    out = DIST / f"LocalTranscriptor-{ver}-macos-arm64.pkg"
    subprocess.check_call(["productbuild", "--package", str(component), str(out)])
    return out


def main() -> int:
    ver = version()
    print(f"==> Local Transcriptor {ver} installer for {sys.platform}")
    if sys.platform == "win32":
        out = windows(ver)
    elif sys.platform == "darwin":
        out = macos(ver)
    else:
        raise SystemExit("Linux uses packaging/build-deb.sh")
    print(f"==> {out} ({out.stat().st_size / 1e6:.0f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
