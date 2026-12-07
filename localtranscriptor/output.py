"""Deliver dictated text to the focused application.

Linux (Wayland/X11): dotool, ydotool or xdotool. Windows: SendInput through pynput
(Unicode, so accents work with any layout). macOS: pynput, which needs the
Accessibility permission (System Settings → Privacy & Security → Accessibility).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess

from .i18n import tr as _
from .platforms import IS_LINUX, IS_MAC, IS_WINDOWS


def _windows_clipboard(text: str) -> bool:
    import ctypes
    from ctypes import wintypes

    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalLock.restype = wintypes.LPVOID
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    data = text.encode("utf-16-le") + b"\x00\x00"
    if not user32.OpenClipboard(None):
        return False
    try:
        user32.EmptyClipboard()
        h = kernel32.GlobalAlloc(0x0002, len(data))  # GMEM_MOVEABLE
        ptr = kernel32.GlobalLock(h)
        ctypes.memmove(ptr, data, len(data))
        kernel32.GlobalUnlock(h)
        return bool(user32.SetClipboardData(13, h))  # CF_UNICODETEXT
    finally:
        user32.CloseClipboard()


def mac_accessibility_trusted() -> bool:
    """True when this app may send keystrokes to other apps (macOS Accessibility permission)."""
    try:
        import ctypes

        lib = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
        return bool(lib.AXIsProcessTrusted())
    except OSError:
        return False


def copy_to_clipboard(text: str) -> bool:
    if IS_WINDOWS:
        try:
            return _windows_clipboard(text)
        except OSError:
            return False
    if IS_MAC:
        try:
            subprocess.run(["pbcopy"], input=text.encode("utf-8"), timeout=3, check=True,
                           env=dict(os.environ, LANG="en_US.UTF-8"))
            return True
        except (subprocess.SubprocessError, OSError):
            return False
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
    if not IS_LINUX:
        if IS_MAC and not mac_accessibility_trusted():
            return False  # keystrokes would be dropped silently: use the clipboard instead
        try:
            from pynput.keyboard import Controller

            Controller().type(text)
            return True
        except Exception:  # noqa: BLE001 - no pynput, no permission
            return False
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
