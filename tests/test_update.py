import hashlib
import io

import pytest

from poe2_overlay import update


def release_json(**asset_changes):
    data = b"test installer"
    asset = {"name": "PoE2RouteSetup.exe", "state": "uploaded", "size": len(data),
             "browser_download_url": f"https://github.com/{update.REPO}/releases/download/v0.2.10/PoE2RouteSetup.exe",
             "digest": "sha256:" + hashlib.sha256(data).hexdigest()}
    asset.update(asset_changes)
    return {"tag_name": "v0.2.10", "draft": False, "prerelease": False, "assets": [asset]}, data


def test_only_newer_complete_stable_project_release():
    info, _ = release_json()
    assert update.select_release(info, "0.2.9")
    assert not update.select_release(info, "0.2.10")
    assert not update.select_release(info, "0.2.11")
    assert not update.select_release({**info, "prerelease": True}, "0.2.9")
    assert not update.select_release({**info, "draft": True}, "0.2.9")


@pytest.mark.parametrize("changes", [
    {"digest": None}, {"size": update.MAX_INSTALLER + 1}, {"name": "other.exe"},
    {"browser_download_url": "https://github.com/other/project/releases/download/v0.2.10/PoE2RouteSetup.exe"},
])
def test_rejects_wrong_assets(changes):
    info, _ = release_json(**changes)
    assert not update.select_release(info, "0.2.9")


def test_verified_download_and_partial_cleanup(tmp_path, monkeypatch):
    info, data = release_json()
    release = update.select_release(info, "0.2.9")
    monkeypatch.setattr(update, "open_url", lambda _: io.BytesIO(data))
    assert update.download(release, tmp_path).read_bytes() == data
    for bad in (b"", data + b"extra", b"X" * len(data)):
        monkeypatch.setattr(update, "open_url", lambda _, bad=bad: io.BytesIO(bad))
        with pytest.raises(ValueError):
            update.download(release, tmp_path)
        assert not list(tmp_path.glob("*.part"))


@pytest.mark.parametrize("url", [
    "http://github.com/download", "https://github.com.evil.invalid/asset",
    "https://github.com@evil.invalid/asset",
])
def test_untrusted_redirect(url):
    with pytest.raises(ValueError):
        update.GitHubRedirects().redirect_request(None, None, 302, "", {}, url)
