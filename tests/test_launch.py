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


def test_fix_plan_groups_root_steps():
    from localtranscriptor.doctor import Check
    from localtranscriptor.fixes import fixable, root_script, user_steps

    checks = [Check("a", "npu", "warn", actions=["udev"]), Check("a", "clip", "warn", actions=["apt:wl-clipboard"]),
              Check("a", "ok", "ok", actions=["apt:x"]), Check("a", "tray", "warn", actions=["appindicator"])]
    acts = {a for c in fixable(checks) for a in c.actions}
    script = root_script(acts)
    assert "apt-get install -y wl-clipboard" in script and "udevadm trigger" in script and " x" not in script
    assert ["gnome-extensions", "enable", "ubuntu-appindicators@ubuntu.com"] in user_steps(acts)
    assert root_script({"appindicator"}) == ""
