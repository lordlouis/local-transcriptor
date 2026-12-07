"""How the app relaunches itself (autostart, ctl) in each installer layout."""
import sys
from pathlib import Path

from localtranscriptor import desktop, platforms


def test_app_bundle_found_from_venv(monkeypatch):
    monkeypatch.setattr(platforms, "IS_MAC", True)
    monkeypatch.setattr(sys, "prefix", "/Applications/Local Transcriptor.app/Contents/Resources/venv")
    assert platforms.app_bundle() == Path("/Applications/Local Transcriptor.app")


def test_no_bundle_outside_mac(monkeypatch):
    monkeypatch.setattr(platforms, "IS_MAC", False)
    assert platforms.app_bundle() is None


def test_mac_relaunches_through_bundle(monkeypatch):
    monkeypatch.setattr(desktop, "IS_WINDOWS", False)
    monkeypatch.setattr(desktop, "IS_MAC", True)
    monkeypatch.setattr(platforms, "IS_MAC", True)
    monkeypatch.setattr(sys, "prefix", "/Applications/Local Transcriptor.app/Contents/Resources/venv")
    assert desktop.app_argv() == [str(Path("/Applications/Local Transcriptor.app/Contents/MacOS/LocalTranscriptor"))]


def test_windows_uses_pythonw(monkeypatch, tmp_path):
    (tmp_path / "python.exe").touch()
    (tmp_path / "pythonw.exe").touch()
    monkeypatch.setattr(desktop, "IS_WINDOWS", True)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python.exe"))
    assert desktop.app_argv() == [str(tmp_path / "pythonw.exe"), "-m", "localtranscriptor"]


def test_deb_ships_the_same_udev_rule():
    from pathlib import Path

    from localtranscriptor.fixes import UDEV_RULES

    rule = Path(__file__).resolve().parents[1] / "packaging/debian/70-local-transcriptor.rules"
    assert rule.read_text() == UDEV_RULES


def test_fix_plan_groups_root_steps(monkeypatch):
    from localtranscriptor import distro
    from localtranscriptor.doctor import Check
    from localtranscriptor.fixes import fixable, root_script, user_steps

    checks = [Check("a", "npu", "warn", actions=["udev"]), Check("a", "clip", "warn", actions=["pkg:wl-clipboard"]),
              Check("a", "ok", "ok", actions=["pkg:venv"]), Check("a", "tray", "warn", actions=["appindicator"])]
    acts = {a for c in fixable(checks) for a in c.actions}
    monkeypatch.setattr(distro, "manager", lambda: "dnf")
    script = root_script(acts)
    assert "dnf install -y wl-clipboard" in script and "udevadm trigger" in script and "python3" not in script
    assert any(step[:2] == ["gnome-extensions", "enable"] for step in user_steps(acts))
    assert root_script({"appindicator"}) == ""


def test_package_names_per_distro():
    from localtranscriptor import distro

    assert distro.install_hint("pulse", "notify", pm="apt") == "sudo apt install pulseaudio-utils libnotify-bin"
    assert distro.install_hint("pulse", "notify", pm="pacman") == "sudo pacman -S --needed libpulse libnotify"
    assert distro.install_hint("venv", pm="dnf") == "sudo dnf install python3"
    assert distro.install_script(["notify"], pm="zypper") == "zypper --non-interactive install libnotify-tools"
    assert distro.install_script(["notify"], pm="") == ""
    assert set(distro.DETECT_ORDER) == set(distro.MANAGERS)


def test_shortcut_labels(monkeypatch):
    from localtranscriptor import platforms

    monkeypatch.setattr(platforms, "IS_MAC", False)
    monkeypatch.setattr(platforms, "IS_WINDOWS", False)
    assert platforms.shortcut_label("<Super><Alt>d") == "Super+Alt+D"
    assert platforms.shortcut_label("<Control><Alt>space") == "Ctrl+Alt+Space"
    assert platforms.shortcut_label("<Shift>Page_Up") == "Shift+PgUp"
    assert platforms.shortcut_label("F9") == "F9"
