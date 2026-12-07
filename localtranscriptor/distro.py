"""Linux package managers: which one this distro uses and what each package is called.

The single place to edit when adding a distro family or a system dependency. Used by
``doctor`` (fix hints), ``fixes`` (automatic install) and ``install.sh``, which runs
this file directly with the system Python before the app's environment exists::

    python3 localtranscriptor/distro.py manager                 # apt
    python3 localtranscriptor/distro.py install pulse notify    # sudo apt install pulseaudio-utils …

It must stay importable on its own: standard library only, no relative imports.
"""
from __future__ import annotations

import shutil
import sys

# Package manager id -> (detection binary, interactive install command, non-interactive install command).
MANAGERS: dict[str, tuple[str, str, str]] = {
    "apt": ("apt-get", "sudo apt install", "DEBIAN_FRONTEND=noninteractive apt-get install -y"),
    "dnf": ("dnf", "sudo dnf install", "dnf install -y"),
    "yum": ("yum", "sudo yum install", "yum install -y"),
    "zypper": ("zypper", "sudo zypper install", "zypper --non-interactive install"),
    "pacman": ("pacman", "sudo pacman -S --needed", "pacman -S --needed --noconfirm"),
    "apk": ("apk", "sudo apk add", "apk add"),
}
# Checked in this order (dnf before yum: Fedora/RHEL ship both names).
DETECT_ORDER = ["apt", "dnf", "yum", "zypper", "pacman", "apk"]

# Logical dependency -> package name per manager. A missing manager falls back to "*".
PACKAGES: dict[str, dict[str, str]] = {
    "pulse": {"*": "pulseaudio-utils", "pacman": "libpulse"},  # pactl, parec
    "notify": {"*": "libnotify", "apt": "libnotify-bin", "zypper": "libnotify-tools"},  # notify-send
    "wl-clipboard": {"*": "wl-clipboard"},  # wl-copy
    "venv": {"*": "python3", "apt": "python3-venv", "pacman": "python"},  # python3 -m venv
    "ydotool": {"*": "ydotool"},
    "appindicator": {"*": "gnome-shell-extension-appindicator"},
}


def manager() -> str:
    """Id of this system's package manager, or "" if none is known."""
    for pm in DETECT_ORDER:
        if shutil.which(MANAGERS[pm][0]):
            return pm
    return ""


def package(dep: str, pm: str | None = None) -> str:
    names = PACKAGES[dep]
    return names.get(pm if pm is not None else manager(), names["*"])


def packages(deps, pm: str | None = None) -> list[str]:
    pm = manager() if pm is None else pm
    out: list[str] = []
    for d in deps:
        name = package(d, pm)
        if name not in out:
            out.append(name)
    return out


def install_hint(*deps: str, pm: str | None = None) -> str:
    """Command for the user to type, e.g. "sudo dnf install libnotify wl-clipboard"."""
    pm = manager() if pm is None else pm
    cmd = MANAGERS[pm][1] if pm else "sudo apt install"  # unknown distro: Debian names as a reference
    return f"{cmd} {' '.join(packages(deps, pm or 'apt'))}"


def install_script(deps, pm: str | None = None) -> str:
    """Root shell line that installs without questions ("" if no manager is known)."""
    pm = manager() if pm is None else pm
    if not pm or not deps:
        return ""
    import shlex

    return f"{MANAGERS[pm][2]} {' '.join(shlex.quote(p) for p in packages(deps, pm))}"


def _main(argv: list[str]) -> int:
    if argv[:1] == ["manager"]:
        print(manager())
        return 0
    if argv[:1] == ["install"] and len(argv) > 1:
        print(install_hint(*argv[1:]))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
