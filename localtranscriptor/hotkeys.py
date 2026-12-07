"""Global shortcuts registered by the app itself (Windows and macOS).

On Linux GNOME runs ``local-transcriptor-ctl`` instead (see desktop.py): Wayland does
not let applications grab global keys. Bindings are stored in GNOME notation
(``<Control><Alt>d``) on every platform so the settings dialog is the same.

macOS: listening to global keys needs the Accessibility / Input Monitoring permission.
"""
from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from . import desktop
from .platforms import IS_LINUX

_MODS = {"<Control>": "<ctrl>", "<Primary>": "<ctrl>", "<Alt>": "<alt>", "<Shift>": "<shift>", "<Super>": "<cmd>"}


def to_pynput(binding: str) -> str:
    """'<Control><Alt>d' -> '<ctrl>+<alt>+d'; '<Super>F9' -> '<cmd>+<f9>'."""
    parts, rest = [], binding
    while rest.startswith("<"):
        tag, _sep, rest = rest.partition(">")
        mod = _MODS.get(tag + ">")
        if mod is None:
            raise ValueError(f"unknown modifier in {binding!r}")
        parts.append(mod)
    if not rest:
        raise ValueError(f"no key in {binding!r}")
    parts.append(rest.lower() if len(rest) == 1 else f"<{rest.lower()}>")
    return "+".join(parts)


class HotkeyService(QObject):
    """Emits ``triggered(action)`` in the Qt thread when a shortcut is pressed."""

    triggered = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._listener = None
        self.error = ""

    @staticmethod
    def supported() -> bool:
        return not IS_LINUX

    def reload(self) -> None:
        self.stop()
        bindings = desktop.app_shortcuts()
        if not bindings or not self.supported():
            return
        try:
            from pynput import keyboard

            mapping = {to_pynput(b): (lambda a=a: self.triggered.emit(a)) for a, b in bindings.items()}
            self._listener = keyboard.GlobalHotKeys(mapping)
            self._listener.daemon = True
            self._listener.start()
            self.error = ""
        except Exception as exc:  # noqa: BLE001 - no pynput, bad binding, no permission
            self.error = f"{type(exc).__name__}: {exc}"

    def stop(self) -> None:
        if self._listener is not None:
            self._listener.stop()
            self._listener = None
