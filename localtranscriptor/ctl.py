"""``local-transcriptor-ctl <command>``: for keyboard shortcuts and scripts.

Commands: dictate | meeting | meeting-sysonly | summary | show | quit | ping
If the app is not running it is started in the background and the command is resent.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time


def main() -> int:
    from PySide6.QtCore import QCoreApplication

    from .ipc import COMMANDS, send

    cmd = sys.argv[1] if len(sys.argv) > 1 else "dictate"
    if cmd not in COMMANDS:
        print(__doc__)
        return 2
    QCoreApplication(sys.argv[:1])
    if send(cmd):
        return 0
    if cmd in ("quit", "ping"):
        return 1
    # Start the app and retry (the STT engine loads in the background).
    from .desktop import app_argv

    subprocess.Popen([*app_argv(), "--hidden"], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=open(os.devnull, "w"))
    for _ in range(40):
        time.sleep(0.25)
        if send(cmd):
            return 0
    print("Could not reach Local Transcriptor", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
