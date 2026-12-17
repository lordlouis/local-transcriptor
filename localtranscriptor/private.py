"""Files only the user can read: the config (API keys) and the transcripts.

On Linux and macOS files are created 0600 and folders 0700, whatever the umask. Windows
keeps its own ACLs (the user's profile is already private), so the modes are a no-op there.
"""
from __future__ import annotations

import os
from pathlib import Path

FILE_MODE = 0o600
DIR_MODE = 0o700


def private_dir(path: str | Path, tighten: bool = True) -> Path:
    """Create ``path`` (and its parents) and leave it 0700.

    ``tighten=False`` leaves a folder that already existed as it was: for a folder the user
    picked (it may be shared on purpose), only one this call creates is made private.
    """
    path = Path(path).expanduser()
    existed = path.is_dir()
    path.mkdir(parents=True, exist_ok=True, mode=DIR_MODE)
    if tighten or not existed:
        try:
            os.chmod(path, DIR_MODE)  # mkdir's mode is cut by the umask
        except OSError:
            pass
    return path


def open_private(path: str | Path, mode: str = "w", encoding: str = "utf-8"):
    """``open(path, mode)`` for text, but a new file is created 0600 and an existing one made 0600."""
    flags = {"w": os.O_WRONLY | os.O_CREAT | os.O_TRUNC, "a": os.O_WRONLY | os.O_CREAT | os.O_APPEND}[mode]
    fd = os.open(path, flags | getattr(os, "O_CLOEXEC", 0), FILE_MODE)
    try:
        if hasattr(os, "fchmod"):
            os.fchmod(fd, FILE_MODE)  # a file from an earlier version may still be 0644
    except OSError:
        pass
    return os.fdopen(fd, mode, encoding=encoding)


def write_private(path: str | Path, text: str, encoding: str = "utf-8") -> None:
    with open_private(path, "w", encoding=encoding) as f:
        f.write(text)
