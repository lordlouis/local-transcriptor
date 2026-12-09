"""Is there a newer release on GitHub? (one anonymous request; nothing about the user is sent)"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass

import httpx

from . import __version__

REPO = "lordlouis/local-transcriptor"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
CHECK_EVERY = 24 * 3600


@dataclass
class Release:
    version: str
    url: str  # release page
    installer: str  # direct link to this system's installer ("" if none)
    notes: str


def parse_version(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v.split("-")[0].split("+")[0])[:3])


def is_newer(latest: str, current: str = __version__) -> bool:
    return parse_version(latest) > parse_version(current)


def _installer_for_this_system(assets: list[dict]) -> str:
    ext = ".exe" if sys.platform == "win32" else ".pkg" if sys.platform == "darwin" else ".deb"
    return next((a["browser_download_url"] for a in assets if a.get("name", "").endswith(ext)), "")


def latest(timeout: float = 10.0) -> Release:
    r = httpx.get(API, timeout=timeout, follow_redirects=True,
                  headers={"Accept": "application/vnd.github+json", "User-Agent": f"local-transcriptor/{__version__}"})
    r.raise_for_status()
    d = r.json()
    return Release(d.get("tag_name", "").lstrip("v"), d.get("html_url", f"https://github.com/{REPO}/releases"),
                   _installer_for_this_system(d.get("assets", [])), d.get("body") or "")
