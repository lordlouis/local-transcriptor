"""How the app relaunches itself (autostart, ctl) in each installer layout."""
import sys

from localtranscriptor import desktop, platforms


def test_app_bundle_found_from_venv(monkeypatch):
    monkeypatch.setattr(platforms, "IS_MAC", True)
    monkeypatch.setattr(sys, "prefix", "/Applications/Local Transcriptor.app/Contents/Resources/venv")
    assert str(platforms.app_bundle()) == "/Applications/Local Transcriptor.app"


def test_no_bundle_outside_mac(monkeypatch):
    monkeypatch.setattr(platforms, "IS_MAC", False)
    assert platforms.app_bundle() is None


def test_mac_relaunches_through_bundle(monkeypatch):
    monkeypatch.setattr(desktop, "IS_WINDOWS", False)
    monkeypatch.setattr(desktop, "IS_MAC", True)
    monkeypatch.setattr(platforms, "IS_MAC", True)
    monkeypatch.setattr(sys, "prefix", "/Applications/Local Transcriptor.app/Contents/Resources/venv")
    assert desktop.app_argv() == ["/Applications/Local Transcriptor.app/Contents/MacOS/LocalTranscriptor"]


def test_windows_uses_pythonw(monkeypatch, tmp_path):
    (tmp_path / "python.exe").touch()
    (tmp_path / "pythonw.exe").touch()
    monkeypatch.setattr(desktop, "IS_WINDOWS", True)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python.exe"))
    assert desktop.app_argv() == [str(tmp_path / "pythonw.exe"), "-m", "localtranscriptor"]
