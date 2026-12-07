"""Fix what ``doctor`` finds, in one step.

Each fixable :class:`~localtranscriptor.doctor.Check` carries ``actions``:

=====================  =============================================================
``udev``               device access for the user at the seat: the Intel NPU
                       (/dev/accel) and /dev/uinput (typing). Takes effect at once,
                       no group change or new login needed.
``pkg:<dep>``          install a system package with the distro's package manager
                       (names per distro in distro.PACKAGES)
``ydotool``            enable and start the ydotoold user service
``appindicator``       enable GNOME's AppIndicator extension (tray icon)
``whisper``            download the speech model (done by the wizard itself)
=====================  =============================================================

Everything that needs root runs in a single ``pkexec`` call, so the user types the
password once.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from collections.abc import Callable

from .i18n import tr as _

# 70 < 73-seat-late.rules, which turns the uaccess tag into an ACL for the active user.
UDEV_RULE_NAME = "70-local-transcriptor.rules"
UDEV_RULES = """\
# Local Transcriptor: the user at the seat may use the Intel NPU and create a virtual
# keyboard (to type the dictation), without joining the render or input groups.
SUBSYSTEM=="accel", KERNEL=="accel*", TAG+="uaccess"
KERNEL=="uinput", SUBSYSTEM=="misc", TAG+="uaccess", OPTIONS+="static_node=uinput"
"""
# Ubuntu ships the AppIndicator extension under its own id; other distros package upstream's.
APPINDICATOR_UUIDS = ("ubuntu-appindicators@ubuntu.com", "appindicatorsupport@rgcjonas.gmail.com")


def appindicator_uuid() -> str:
    """Id of the installed AppIndicator extension (the distro's usual one if none is installed yet)."""
    try:
        listed = subprocess.run(["gnome-extensions", "list"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        listed = ""
    for uuid in APPINDICATOR_UUIDS:
        if uuid in listed:
            return uuid
    return APPINDICATOR_UUIDS[0] if shutil.which("apt-get") else APPINDICATOR_UUIDS[1]


def fixable(checks) -> list:
    return [c for c in checks if c.status != "ok" and c.actions]


def root_script(actions: set[str]) -> str:
    """Shell script for everything that needs root ("" if nothing does)."""
    lines = []
    from . import distro

    deps = sorted(a.split(":", 1)[1] for a in actions if a.startswith("pkg:"))
    install = distro.install_script(deps)
    if install:
        lines.append(install)
    if "udev" in actions:
        lines += [
            f"cat > /etc/udev/rules.d/{UDEV_RULE_NAME} <<'EOF'\n{UDEV_RULES}EOF",
            "modprobe uinput 2>/dev/null || true",
            "udevadm control --reload-rules",
            "udevadm trigger --action=change --subsystem-match=accel",
            "udevadm trigger --action=change --subsystem-match=misc --sysname-match=uinput",
            "udevadm settle || true",
        ]
    return "set -e\n" + "\n".join(lines) + "\n" if lines else ""


def user_steps(actions: set[str]) -> list[list[str]]:
    steps = []
    if "ydotool" in actions or ("udev" in actions and shutil.which("ydotoold")):
        steps.append(["systemctl", "--user", "enable", "--now", "ydotool.service"])
        steps.append(["systemctl", "--user", "restart", "ydotool.service"])  # pick up /dev/uinput access
    if "appindicator" in actions:
        steps.append(["gnome-extensions", "enable", appindicator_uuid()])
    return steps


def apply(checks, log: Callable[[str], None] = print) -> tuple[bool, bool]:
    """Run every fix except the Whisper download.

    Returns (all fixes worked, a new login is needed for something to take effect).
    """
    actions = {a for c in fixable(checks) for a in c.actions if a != "whisper"}
    ok, relogin = True, False
    script = root_script(actions)
    if script:
        log(_("Asking for the administrator password…"))
        with tempfile.NamedTemporaryFile("w", suffix=".sh", delete=False) as f:
            f.write(script)
            path = f.name
        try:
            r = subprocess.run(["pkexec", "/bin/sh", path], capture_output=True, text=True)
        except FileNotFoundError:
            r = subprocess.CompletedProcess([], 127, "", "pkexec not found")
        finally:
            os.unlink(path)
        if r.returncode != 0:
            ok = False
            log(_("The administrator step failed: {error}", error=(r.stderr or r.stdout).strip()[-400:]
                  or _("cancelled")))
    for argv in user_steps(actions):
        if not shutil.which(argv[0]):
            continue
        r = subprocess.run(argv, capture_output=True, text=True)
        if r.returncode != 0:
            if argv[0] == "gnome-extensions":
                relogin = True  # the extension was just installed: GNOME sees it after a new login
            elif argv[2] != "restart":
                ok = False
                log(f"{' '.join(argv)}: {r.stderr.strip()[:300]}")
    return ok, relogin
