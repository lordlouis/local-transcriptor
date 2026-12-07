"""Operating-system differences in one place: paths and what each desktop offers.

Linux keeps the XDG layout (~/.config, ~/.local/share). Windows uses %APPDATA% and
%LOCALAPPDATA%; macOS uses ~/Library/Application Support.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")

APP_DIR_NAME = "Local Transcriptor"


def config_dir(app_id: str) -> Path:
    if IS_WINDOWS:
        return Path(os.environ.get("APPDATA", Path.home() / "AppData/Roaming")) / APP_DIR_NAME
    if IS_MAC:
        return Path.home() / "Library/Application Support" / APP_DIR_NAME
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / app_id


def data_dir(app_id: str) -> Path:
    if IS_WINDOWS:
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / APP_DIR_NAME
    if IS_MAC:
        return Path.home() / "Library/Application Support" / APP_DIR_NAME / "data"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / app_id


def goose_config_dir() -> Path:
    """Goose keeps its config in ~/.config/goose on Linux and macOS, %APPDATA%\\Block\\goose\\config on Windows."""
    if IS_WINDOWS:
        return Path(os.environ.get("APPDATA", Path.home() / "AppData/Roaming")) / "Block/goose/config"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "goose"


def app_bundle() -> Path | None:
    """macOS installer layout: the .app whose Contents/Resources/venv runs this Python."""
    if not IS_MAC:
        return None
    for parent in Path(sys.prefix).parents:
        if parent.suffix == ".app":
            return parent
    return None


def resource_path(*parts: str) -> Path:
    """A file shipped inside the package (works from source and wheels)."""
    return Path(__file__).resolve().parent.joinpath(*parts)


def default_shortcut(action: str) -> str:
    """Default global shortcut in GNOME notation (<Control><Alt>d).

    Super+Alt is free on GNOME; on Windows Win+Alt+D opens the taskbar clock and on
    macOS Cmd+Option+D hides the Dock, so Ctrl+Alt is used there.
    """
    key = {"dictate": "d", "meeting": "r"}[action]
    return f"<Super><Alt>{key}" if IS_LINUX else f"<Control><Alt>{key}"


def shortcut_label(binding: str) -> str:
    """Human label: <Control><Alt>d -> Ctrl+Alt+D (Ctrl+Option+D on macOS)."""
    names = {"<Control>": "Ctrl+", "<Primary>": "Ctrl+", "<Alt>": "Option+" if IS_MAC else "Alt+",
             "<Shift>": "Shift+", "<Super>": "Cmd+" if IS_MAC else ("Win+" if IS_WINDOWS else "Super+")}
    out = binding
    for k, v in names.items():
        out = out.replace(k, v)
    head, _sep, key = out.rpartition("+")
    key = _KEY_NAMES.get(key, key.upper() if len(key) == 1 else key[:1].upper() + key[1:].replace("_", " "))
    return f"{head}+{key}" if head else key


# GDK key names -> what keyboards print on the key
_KEY_NAMES = {"space": "Space", "Return": "Enter", "KP_Enter": "Enter", "Escape": "Esc", "BackSpace": "Backspace",
              "Delete": "Del", "Insert": "Ins", "Page_Up": "PgUp", "Page_Down": "PgDn", "Print": "PrtSc",
              "Tab": "Tab", "Home": "Home", "End": "End"}
