"""Per-user GNOME integration: autostart and global shortcuts.

This lives in the app (not the installer) because a .deb is installed as root and
cannot touch each user's session.
"""
from __future__ import annotations

import ast
import os
import shutil
import subprocess
from pathlib import Path

from .i18n import tr as _

AUTOSTART = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "autostart" / "local-transcriptor.desktop"
MK = "org.gnome.settings-daemon.plugins.media-keys"
KPATH = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings"
SHORTCUTS = {
    "dictate": ("local-transcriptor-dictate", "Local Transcriptor: dictate", "<Super><Alt>d"),
    "meeting": ("local-transcriptor-meeting", "Local Transcriptor: meeting", "<Super><Alt>r"),
}


def ctl_command() -> str:
    exe = shutil.which("local-transcriptor-ctl")
    return exe or f"{Path(os.sys.executable).parent / 'local-transcriptor-ctl'}"


def app_command() -> str:
    return shutil.which("local-transcriptor") or f"{Path(os.sys.executable).parent / 'local-transcriptor'}"


# ---------------------------------------------------------------- autostart
def autostart_enabled() -> bool:
    return AUTOSTART.exists()


def set_autostart(enabled: bool) -> None:
    if not enabled:
        AUTOSTART.unlink(missing_ok=True)
        return
    AUTOSTART.parent.mkdir(parents=True, exist_ok=True)
    AUTOSTART.write_text(
        "[Desktop Entry]\nType=Application\nName=Local Transcriptor\nIcon=local-transcriptor\n"
        f"Exec={app_command()} --hidden\nX-GNOME-Autostart-Delay=5\nTerminal=false\n",
        encoding="utf-8",
    )


# ---------------------------------------------------------------- shortcuts
def _gs(*args: str) -> str:
    return subprocess.run(["gsettings", *args], capture_output=True, text=True, timeout=3).stdout.strip()


def gnome_available() -> bool:
    return bool(shutil.which("gsettings")) and MK in _gs("list-schemas")


def _paths() -> list[str]:
    raw = _gs("get", MK, "custom-keybindings")
    raw = raw.removeprefix("@as ")
    try:
        return list(ast.literal_eval(raw))
    except (ValueError, SyntaxError):
        return []


def _key(path: str, field: str) -> str:
    return _gs("get", f"{MK}.custom-keybinding:{path}", field).strip("'")


def get_shortcut(action: str) -> str:
    kid = SHORTCUTS[action][0]
    p = f"{KPATH}/{kid}/"
    return _key(p, "binding") if p in _paths() else ""


def set_shortcut(action: str, binding: str) -> None:
    """Create/update the shortcut; an empty binding removes it."""
    kid, name, _default = SHORTCUTS[action]
    p = f"{KPATH}/{kid}/"
    paths = _paths()
    if not binding:
        if p in paths:
            paths.remove(p)
            _gs("set", MK, "custom-keybindings", str(paths))
        _gs("reset-recursively", f"{MK}.custom-keybinding:{p}")
        return
    schema = f"{MK}.custom-keybinding:{p}"
    _gs("set", schema, "name", _(name))
    _gs("set", schema, "command", f"{ctl_command()} {action}")
    _gs("set", schema, "binding", binding)
    if p not in paths:
        _gs("set", MK, "custom-keybindings", str(paths + [p]))


def legacy_shortcuts(pattern: str = "dictar_global.sh") -> list[tuple[str, str]]:
    """Existing shortcuts that run the old script: [(path, binding)]."""
    return [(p, _key(p, "binding")) for p in _paths() if pattern in _key(p, "command")]


def replace_legacy(pattern: str = "dictar_global.sh") -> int:
    found = legacy_shortcuts(pattern)
    for p, _binding in found:
        _gs("set", f"{MK}.custom-keybinding:{p}", "command", f"{ctl_command()} dictate")
    return len(found)


def remove_all() -> None:
    for a in SHORTCUTS:
        set_shortcut(a, "")
    set_autostart(False)
