"""Deliver dictated text to the focused application (Wayland/X11)."""
from __future__ import annotations

import os
import re
import shutil
import subprocess

from .i18n import tr as _


def copy_to_clipboard(text: str) -> bool:
    for cmd in (["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "-ib"]):
        if shutil.which(cmd[0]):
            try:
                subprocess.run(cmd, input=text, text=True, timeout=3, check=True)
                return True
            except (subprocess.SubprocessError, OSError):
                continue
    return False


def detect_xkb() -> tuple[str, str]:
    """Active GNOME keyboard layout, e.g. ('latam', '') or ('us', 'intl')."""
    try:
        out = subprocess.run(["gsettings", "get", "org.gnome.desktop.input-sources", "mru-sources"],
                             capture_output=True, text=True, timeout=2).stdout
        if "xkb" not in out:
            out = subprocess.run(["gsettings", "get", "org.gnome.desktop.input-sources", "sources"],
                                 capture_output=True, text=True, timeout=2).stdout
        m = re.search(r"\('xkb',\s*'([^']+)'\)", out)
        if m:
            layout, _sep, variant = m.group(1).partition("+")
            return layout, variant
    except (OSError, subprocess.SubprocessError):
        pass
    return os.environ.get("XKB_DEFAULT_LAYOUT", "us"), os.environ.get("XKB_DEFAULT_VARIANT", "")


def type_text(text: str, xkb_layout: str = "", xkb_variant: str = "") -> bool:
    """Type as a virtual keyboard. dotool (uinput) handles accents with the right layout."""
    if not text:
        return True
    if not xkb_layout:
        xkb_layout, xkb_variant = detect_xkb()
    if shutil.which("dotool"):
        env = dict(os.environ, DOTOOL_XKB_LAYOUT=xkb_layout, DOTOOL_XKB_VARIANT=xkb_variant)
        cmd = "".join(f"type {line}\n" if i == 0 else f"key enter\ntype {line}\n"
                      for i, line in enumerate(text.split("\n")))
        try:
            subprocess.run(["dotool"], input=cmd, text=True, env=env, timeout=60, check=True)
            return True
        except (subprocess.SubprocessError, OSError):
            pass
    # ydotool maps characters to US keycodes: accents, ñ, ¿ come out wrong or are dropped.
    # Without dotool, non-ASCII text goes to the clipboard instead (see deliver()).
    if shutil.which("ydotool") and text.isascii():
        try:
            subprocess.run(["ydotool", "type", "--", text], timeout=60, check=True)
            return True
        except (subprocess.SubprocessError, OSError):
            pass
    if os.environ.get("XDG_SESSION_TYPE") == "x11" and shutil.which("xdotool"):
        try:
            subprocess.run(["xdotool", "type", "--clearmodifiers", "--", text], timeout=60, check=True)
            return True
        except (subprocess.SubprocessError, OSError):
            pass
    return False


def deliver(text: str, mode: str, xkb_layout: str = "", xkb_variant: str = "") -> str:
    """Return a description of what was done, for the notification."""
    done = []
    if mode in ("type", "both"):
        if type_text(text, xkb_layout, xkb_variant):
            done.append(_("typed"))
        else:
            mode = "clipboard"
    if mode in ("clipboard", "both") and copy_to_clipboard(text):
        done.append(_("copied to clipboard"))
    return _(" and ").join(done) or _("no output method available")
