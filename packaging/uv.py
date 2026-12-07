"""Fetch the uv binary that the installers bundle, at a fixed version.

    python packaging/uv.py linux|windows|macos DEST_DIR

uv creates the app's Python environment while installing: it downloads a standalone
Python 3.12 and the pinned packages in packaging/requirements/.
"""
from __future__ import annotations

import hashlib
import io
import json
import stat
import sys
import urllib.request
import zipfile
from pathlib import Path

UV_VERSION = "0.13.13"
WHEEL_TAG = {
    "linux": "manylinux2014_x86_64",
    "windows": "win_amd64",
    "macos": "macosx_11_0_arm64",
}


def fetch(target: str, dest: Path) -> Path:
    meta = json.load(urllib.request.urlopen(f"https://pypi.org/pypi/uv/{UV_VERSION}/json"))
    url = next(u for u in meta["urls"] if WHEEL_TAG[target] in u["filename"])
    data = urllib.request.urlopen(url["url"]).read()

    if hashlib.sha256(data).hexdigest() != url["digests"]["sha256"]:
        raise SystemExit(f"checksum mismatch for {url['filename']}")
    name = "uv.exe" if target == "windows" else "uv"
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        member = next(m for m in z.namelist() if m.endswith(f".data/scripts/{name}"))
        dest.mkdir(parents=True, exist_ok=True)
        out = dest / name
        out.write_bytes(z.read(member))
    out.chmod(out.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return out


if __name__ == "__main__":
    print(fetch(sys.argv[1], Path(sys.argv[2])))
