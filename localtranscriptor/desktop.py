"""Per-user desktop integration: autostart and global shortcuts.

* Linux/GNOME: an autostart .desktop file and GNOME custom keybindings that run
  ``local-transcriptor-ctl`` (on Wayland an app cannot grab global keys itself).
* Windows: the HKCU ``Run`` registry key; shortcuts are registered by the running
  app (``hotkeys.py``) and stored in ``shortcuts.json``.
* macOS: a LaunchAgent plist; shortcuts as on Windows.

This lives in the app (not the installer) because a .deb is installed as root and
cannot touch each user's session.
"""
from __future__ import annotations

import ast
import json
import os
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

from .config import CONFIG_DIR
from .i18n import tr as _
from .platforms import IS_LINUX, IS_MAC, IS_WINDOWS, app_bundle, default_shortcut

MK = "org.gnome.settings-daemon.plugins.media-keys"
KPATH = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings"
SHORTCUTS = {
    "dictate": ("local-transcriptor-dictate", "Local Transcriptor: dictate", default_shortcut("dictate")),
    "meeting": ("local-transcriptor-meeting", "Local Transcriptor: meeting", default_shortcut("meeting")),
}
SHORTCUTS_FILE = CONFIG_DIR / "shortcuts.json"  # Windows/macOS
WIN_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
WIN_RUN_VALUE = "LocalTranscriptor"
MAC_AGENT = Path.home() / "Library/LaunchAgents/io.github.lordlouis.local-transcriptor.plist"
LINUX_AUTOSTART = (Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
                   / "autostart" / "local-transcriptor.desktop")
AUTOSTART = LINUX_AUTOSTART if IS_LINUX else (MAC_AGENT if IS_MAC else Path(WIN_RUN_KEY))


def ctl_command() -> str:
    exe = shutil.which("local-transcriptor-ctl")
    return exe or f"{Path(sys.executable).parent / 'local-transcriptor-ctl'}"


def app_argv() -> list[str]:
    """Command that starts the app without a console window."""
    if IS_WINDOWS:  # pythonw.exe sits next to python.exe in the venv
        w = Path(sys.executable).with_name("pythonw.exe")
        return [str(w if w.exists() else sys.executable), "-m", "localtranscriptor"]
    if IS_MAC and app_bundle():
        return [str(app_bundle() / "Contents/MacOS/LocalTranscriptor")]
    if IS_LINUX and shutil.which("local-transcriptor"):
        return [shutil.which("local-transcriptor")]
    return [sys.executable, "-m", "localtranscriptor"]


def app_command() -> str:
    return " ".join(f'"{a}"' if " " in a else a for a in app_argv())


# ---------------------------------------------------------------- autostart
def autostart_enabled() -> bool:
    if IS_WINDOWS:
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WIN_RUN_KEY) as k:
                winreg.QueryValueEx(k, WIN_RUN_VALUE)
            return True
        except OSError:
            return False
    return AUTOSTART.exists()


def set_autostart(enabled: bool) -> None:
    if IS_WINDOWS:
        import winreg

        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, WIN_RUN_KEY) as k:
            if enabled:
                winreg.SetValueEx(k, WIN_RUN_VALUE, 0, winreg.REG_SZ, app_command() + " --hidden")
            else:
                try:
                    winreg.DeleteValue(k, WIN_RUN_VALUE)
                except OSError:
                    pass
        return
    if not enabled:
        AUTOSTART.unlink(missing_ok=True)
        return
    AUTOSTART.parent.mkdir(parents=True, exist_ok=True)
    if IS_MAC:
        AUTOSTART.write_bytes(plistlib.dumps({
            "Label": MAC_AGENT.stem, "ProgramArguments": [*app_argv(), "--hidden"],
            "RunAtLoad": True, "ProcessType": "Interactive",
        }))
        return
    AUTOSTART.write_text(
        "[Desktop Entry]\nType=Application\nName=Local Transcriptor\nIcon=local-transcriptor\n"
        f"Exec={app_command()} --hidden\nX-GNOME-Autostart-Delay=5\nTerminal=false\n",
        encoding="utf-8",
    )


# ---------------------------------------------------------------- shortcuts
def shortcuts_available() -> bool:
    """GNOME keybindings on Linux; on Windows/macOS the app registers them itself."""
    return gnome_available() if IS_LINUX else True


def _load_app_shortcuts() -> dict:
    try:
        return json.loads(SHORTCUTS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def app_shortcuts() -> dict[str, str]:
    """Windows/macOS: {action: binding in GNOME notation} registered by hotkeys.py."""
    return {a: b for a, b in _load_app_shortcuts().items() if a in SHORTCUTS and b}


# ---------------------------------------------------------------- shortcuts
def _gs(*args: str) -> str:
    return subprocess.run(["gsettings", *args], capture_output=True, text=True, timeout=3).stdout.strip()


def gnome_available() -> bool:
    if not IS_LINUX:
        return False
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
    if not IS_LINUX:
        return app_shortcuts().get(action, "")
    kid = SHORTCUTS[action][0]
    p = f"{KPATH}/{kid}/"
    return _key(p, "binding") if p in _paths() else ""


def set_shortcut(action: str, binding: str) -> None:
    """Create/update the shortcut; an empty binding removes it."""
    if not IS_LINUX:
        data = _load_app_shortcuts()
        data[action] = binding
        SHORTCUTS_FILE.parent.mkdir(parents=True, exist_ok=True)
        SHORTCUTS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return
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
    if not gnome_available():
        return []
    return [(p, _key(p, "binding")) for p in _paths() if pattern in _key(p, "command")]


def replace_legacy(pattern: str = "dictar_global.sh") -> int:
    found = legacy_shortcuts(pattern)
    for p, _binding in found:
        _gs("set", f"{MK}.custom-keybinding:{p}", "command", f"{ctl_command()} dictate")
    return len(found)


def remove_all() -> None:
    if shortcuts_available():
        for a in SHORTCUTS:
            set_shortcut(a, "")
    set_autostart(False)
