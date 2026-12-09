from localtranscriptor import updates as U


def test_versions():
    assert U.is_newer("0.3.0", "0.2.2")
    assert U.is_newer("v1.0", "0.9.9")
    assert not U.is_newer("0.2.2", "0.2.2")
    assert not U.is_newer("0.2.1", "0.2.10")
    assert U.parse_version("0.3.0-rc1") == (0, 3, 0)


def test_installer(monkeypatch):
    assets = [{"name": "local-transcriptor_0.3.0_amd64.deb", "browser_download_url": "D"},
              {"name": "LocalTranscriptor-0.3.0-setup.exe", "browser_download_url": "E"},
              {"name": "LocalTranscriptor-0.3.0-macos-arm64.pkg", "browser_download_url": "M"}]
    for plat, want in (("linux", "D"), ("win32", "E"), ("darwin", "M")):
        monkeypatch.setattr(U.sys, "platform", plat)
        assert U._installer_for_this_system(assets) == want
