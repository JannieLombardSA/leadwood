"""MODEL: keeping GPU Dashboard itself up to date.

New versions are published as GitHub releases. Each release carries:
  * gpu-dashboard-<version>.tar.gz   the source
  * SHA256SUMS                       checksums, so a damaged download
                                     is refused

The update replaces only the app's own folder
(~/.local/share/gpu-dashboard), so it needs no password. If anything
goes wrong, the old version is put back.
"""

import hashlib
import json
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path

API_URL = "https://api.github.com/repos/{repo}/releases/latest"
INSTALL_MARKER = ".gpu-dashboard-install"     # written by install.sh
PACKAGE = "gpu_dashboard"
SHORT_TIMEOUT = 20
LONG_TIMEOUT = 120


class UpdateError(Exception):
    """An update problem; `key` is the words key that explains it."""

    def __init__(self, key):
        """Remember the words key for the problem."""
        super().__init__(key)
        self.key = key


@dataclass(frozen=True)
class Release:
    """A published version and where its files are."""

    version: str
    notes: str
    page_url: str
    tarball_name: str
    tarball_url: str
    checksums_url: str


class Downloader:
    """Fetches files over HTTPS with the app's name as user agent."""

    def __init__(self, user_agent, opener=urllib.request.urlopen):
        """Use `opener` to open URLs (tests pass a fake one)."""
        self._user_agent = user_agent
        self._open = opener

    def get(self, url, timeout=SHORT_TIMEOUT):
        """Return the bytes at `url`."""
        request = urllib.request.Request(url, headers={
            "User-Agent": self._user_agent,
            "Accept": "application/vnd.github+json"})
        with self._open(request, timeout=timeout) as response:
            return response.read()


def parse_version(text):
    """Return a version such as 'v0.3.1' as a tuple of numbers."""
    parts = []
    for piece in text.strip().lstrip("vV").split("."):
        digits = "".join(ch for ch in piece if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


def is_newer(remote, local):
    """Return True when version `remote` is newer than `local`."""
    return parse_version(remote) > parse_version(local)


def parse_release(data):
    """Return a Release from GitHub's JSON, or None if files are missing."""
    assets = {a.get("name", ""): a.get("browser_download_url", "")
              for a in data.get("assets", [])}
    tarball = next((n for n in assets
                    if n.startswith("gpu-dashboard-")
                    and n.endswith(".tar.gz")), "")
    if not tarball or "SHA256SUMS" not in assets:
        return None
    return Release(version=data.get("tag_name", "").lstrip("vV"),
                   notes=data.get("body") or "",
                   page_url=data.get("html_url", ""),
                   tarball_name=tarball,
                   tarball_url=assets[tarball],
                   checksums_url=assets["SHA256SUMS"])


def fetch_latest(repo, downloader):
    """Return the latest Release of `repo`, or None."""
    return parse_release(json.loads(downloader.get(
        API_URL.format(repo=repo))))


def managed_install_dir(package_file=None):
    """Return the folder install.sh made, if this copy runs from it."""
    source = package_file or sys.modules[PACKAGE].__file__
    root = Path(source).resolve().parent.parent
    if (root / INSTALL_MARKER).exists() and _writable(root):
        return root
    return None


def _writable(path):
    """Return True when files can be created in `path`."""
    try:
        with tempfile.NamedTemporaryFile(dir=path):
            return True
    except OSError:
        return False


def _expected_sha256(checksums, name):
    """Return the checksum listed for `name` in a SHA256SUMS file."""
    for line in checksums.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*") == name:
            return parts[0].lower()
    raise UpdateError("app_update.error.not_listed")


def _safe_extract(archive, dest):
    """Unpack `archive` into `dest`, refusing unsafe paths."""
    with tarfile.open(archive, "r:gz") as tar:
        if hasattr(tarfile, "data_filter"):
            tar.extractall(dest, filter="data")
            return
        root = str(dest.resolve())
        for member in tar.getmembers():
            target = str((dest / member.name).resolve())
            if (not target.startswith(root) or member.issym()
                    or member.islnk()):
                raise UpdateError("app_update.error.unsafe")
        tar.extractall(dest)


def install_release(release, install_dir, downloader):
    """Download, verify and swap in `release`.

    Raises UpdateError on any problem and leaves the current version
    untouched.
    """
    with tempfile.TemporaryDirectory(prefix="gpu-dashboard-") as tmp:
        work = Path(tmp)
        archive = work / release.tarball_name
        archive.write_bytes(downloader.get(release.tarball_url,
                                           LONG_TIMEOUT))
        checksums = downloader.get(release.checksums_url).decode(
            errors="replace")
        actual = hashlib.sha256(archive.read_bytes()).hexdigest()
        if actual != _expected_sha256(checksums, release.tarball_name):
            raise UpdateError("app_update.error.damaged")
        unpacked = work / "unpacked"
        unpacked.mkdir()
        _safe_extract(archive, unpacked)
        found = next(unpacked.glob(f"*/{PACKAGE}/__init__.py"), None)
        if found is None:
            raise UpdateError("app_update.error.no_app")
        _swap_in(found.parent, install_dir)


def _swap_in(new_package, install_dir):
    """Replace the installed package with `new_package`, safely."""
    current = install_dir / PACKAGE
    staged = install_dir / (PACKAGE + ".new")
    backup = install_dir / (PACKAGE + ".old")
    shutil.rmtree(staged, ignore_errors=True)
    shutil.rmtree(backup, ignore_errors=True)
    shutil.copytree(new_package, staged)
    current.rename(backup)
    try:
        staged.rename(current)
    except OSError:
        backup.rename(current)          # put the old version back
        raise
    shutil.rmtree(backup, ignore_errors=True)
