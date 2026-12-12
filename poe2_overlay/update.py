"""Auto-update installed Windows builds from this project's GitHub Releases."""

from __future__ import annotations

import configparser
import ctypes
from dataclasses import dataclass
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from threading import Thread
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

REPO = "Herta83Love/Poe2-route"
APP_MUTEX = r"Local\PoE2RouteInstalled"
LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
MAX_INSTALLER = 180 * 1024 * 1024
ASSET = "PoE2RouteSetup.exe"
VERSION = re.compile(r"(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})")
TRUSTED_HOSTS = {"api.github.com", "github.com", "release-assets.githubusercontent.com",
                 "objects.githubusercontent.com"}
log = logging.getLogger(__name__)


def trusted_url(url: str) -> bool:
    p = urlsplit(url)
    return p.scheme == "https" and p.netloc in TRUSTED_HOSTS


class GitHubRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not trusted_url(newurl):
            raise ValueError("Untrusted update redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def open_url(url, **kwargs):
    if not trusted_url(url):
        raise ValueError("Untrusted update URL")
    request = Request(url, headers={"User-Agent": "Poe2-route-Windows-Updater",
                                    "X-GitHub-Api-Version": "2022-11-28"})
    return build_opener(GitHubRedirects()).open(request, timeout=20, **kwargs)


def version_tuple(value: str) -> tuple[int, int, int]:
    if not VERSION.fullmatch(value):
        raise ValueError("Invalid version")
    return tuple(map(int, value.split(".")))


def installed_version() -> str | None:
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return None
    marker = Path(sys.executable).with_name("installed-release.ini")
    try:
        cfg = configparser.ConfigParser(interpolation=None)
        cfg.read(marker, encoding="ascii")
        version = cfg["Release"]["Version"]
        version_tuple(version)
        return version
    except (OSError, ValueError, KeyError, configparser.Error):
        return None


@dataclass(frozen=True)
class Release:
    url: str
    digest: str
    size: int


def select_release(data: dict, current: str) -> Release | None:
    if data.get("draft") is not False or data.get("prerelease") is not False:
        return None
    tag = data.get("tag_name", "")
    if not isinstance(tag, str) or not tag.startswith("v"):
        return None
    try:
        if version_tuple(tag[1:]) <= version_tuple(current):
            return None
    except ValueError:
        return None
    expected = f"https://github.com/{REPO}/releases/download/{tag}/{ASSET}"
    released = [a for a in data.get("assets", []) if a.get("name") == ASSET]
    if len(released) != 1:
        return None
    a = released[0]
    digest, size = a.get("digest"), a.get("size")
    if (a.get("state") != "uploaded" or a.get("browser_download_url") != expected
            or not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest)
            or type(size) is not int or not 1 <= size <= MAX_INSTALLER):
        return None
    return Release(expected, digest[7:], size)


def download(release: Release, directory: Path) -> Path:
    directory.mkdir(exist_ok=True, parents=True)
    target = directory / "pending-setup.exe"
    fd, name = tempfile.mkstemp(prefix="setup-", suffix=".part", dir=directory)
    part = Path(name)
    try:
        digest = hashlib.sha256()
        count = 0
        with os.fdopen(fd, "wb") as out, open_url(release.url) as response:
            while block := response.read(256 * 1024):
                count += len(block)
                if count > release.size:
                    raise ValueError("Update larger than advertised")
                digest.update(block)
                out.write(block)
        if count != release.size or digest.hexdigest() != release.digest:
            raise ValueError("Update size/checksum verification failed")
        part.replace(target)
        return target
    finally:
        part.unlink(missing_ok=True)


def check_in_background(current: str, directory: Path, report) -> None:
    def run():
        result = None
        try:
            with open_url(LATEST) as response:
                raw = response.read(512 * 1024 + 1)
            if len(raw) <= 512 * 1024:
                release = select_release(json.loads(raw), current)
                if release:
                    result = (download(release, directory), release)
        except (OSError, ValueError, TypeError, AttributeError):
            log.warning("Unable to prepare PoE2 Route update", exc_info=True)
        report(result)
    Thread(target=run, name="GitHubUpdate", daemon=True).start()


def acquire_app_mutex():
    """The launcher owns this until process exit; Setup waits for it before swapping files."""
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.CreateMutexW(None, False, APP_MUTEX)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    if ctypes.get_last_error() == 183:
        kernel.CloseHandle(handle)
        return None
    return handle


def launch_installer(path: Path, release: Release, *, restart: bool) -> bool:
    try:
        if path.stat().st_size != release.size:
            return False
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != release.digest:
                return False
        # PyInstaller's DLL search override must not spill into an external installer.
        ctypes.windll.kernel32.SetDllDirectoryW(None)
        env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
        subprocess.Popen([str(path), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
                          "/NOCLOSEAPPLICATIONS", "/NORESTARTAPPLICATIONS",
                          "/AUTOUPDATE=1", f"/RELAUNCH={int(restart)}",
                          f"/DIR={Path(sys.executable).parent}"],
                         env=env, cwd=str(path.parent))
        return True
    except OSError:
        log.warning("Unable to launch PoE2 Route update", exc_info=True)
        return False
