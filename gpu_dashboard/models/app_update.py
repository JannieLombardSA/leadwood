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
import re
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

# GitHub's address for "the newest release of this repository".
API_URL = "https://api.github.com/repos/{repo}/releases/latest"
# GitHub's API answers at most 60 times an hour per internet address
# without an account; a shared connection (an office, a lodge) can use
# that up. The plain web address of the latest release isn't limited
# that way: it redirects to the newest release's page, whose address
# names the version. The download addresses follow from it.
LATEST_PAGE_URL = "https://github.com/{repo}/releases/latest"
DOWNLOAD_URL = "https://github.com/{repo}/releases/download/{tag}/{name}"
TARBALL_NAME = "gpu-dashboard-{version}.tar.gz"
# The API's answers when it is limiting: "403 rate limit exceeded" or
# "429 too many requests".
RATE_LIMITED = (403, 429)
# The end of a release page's address: ".../releases/tag/v0.4.2"
RELEASE_TAG = re.compile(r"/releases/tag/(v?(\d+(?:\.\d+){1,3}))$")
# install.sh leaves this empty file in the install folder. Only a copy
# installed that way updates itself, so a copy run from a download or
# a distribution package is never overwritten.
INSTALL_MARKER = ".gpu-dashboard-install"
PACKAGE = "gpu_dashboard"
# Seconds to wait: short for small answers, long for the download.
SHORT_TIMEOUT = 20
LONG_TIMEOUT = 120


class UpdateError(Exception):
    """An update problem; `key` is the words key that explains it."""

    def __init__(self, key):
        """Create the error.

        Arguments:
        key -- the words key that explains the problem to a person
        """
        super().__init__(key)
        self.key = key


@dataclass(frozen=True)
class Release:
    """A published version and where its files are."""

    version: str          # e.g. "0.3.2", without the leading "v"
    notes: str            # the release notes, as written on GitHub
    page_url: str         # the release's page, for "See what's new"
    tarball_name: str     # e.g. "gpu-dashboard-0.3.2.tar.gz"
    tarball_url: str      # where to download it
    checksums_url: str    # where to download SHA256SUMS


class Downloader:
    """Fetches files over HTTPS with the app's name as user agent."""

    def __init__(self, user_agent, opener=urllib.request.urlopen):
        """Set up the downloader.

        Arguments:
        user_agent -- the name sent with every request; GitHub refuses
                      requests without one
        opener -- opens a URL (tests pass a fake one)
        """
        self._user_agent = user_agent
        self._open = opener

    def final_address(self, url, timeout=SHORT_TIMEOUT):
        """Find where a web address leads after its redirects.

        Only the headers are fetched (a HEAD request), not the page.

        Arguments:
        url -- the address, always https
        timeout -- seconds to wait before giving up

        Returns:
        The address finally reached.
        """
        request = urllib.request.Request(url, method="HEAD", headers={
            "User-Agent": self._user_agent})
        with self._open(request, timeout=timeout) as response:
            return response.geturl()

    def get(self, url, timeout=SHORT_TIMEOUT):
        """Download a file.

        Arguments:
        url -- the address, always https
        timeout -- seconds to wait before giving up

        Returns:
        The file's contents as bytes. Network errors are raised to the
        caller, which shows them as "couldn't check" or "couldn't
        download".
        """
        request = urllib.request.Request(url, headers={
            "User-Agent": self._user_agent,
            "Accept": "application/vnd.github+json"})
        with self._open(request, timeout=timeout) as response:
            return response.read()


def parse_version(text):
    """Turn a version into numbers that compare correctly.

    Compared as text, "0.10.0" would come before "0.9.0"; as numbers,
    (0, 10, 0) correctly comes after (0, 9, 0).

    Arguments:
    text -- e.g. "v0.3.1"; letters inside a part are ignored ("1rc2"
            counts as 12) and an empty part counts as 0

    Returns:
    A tuple of numbers, e.g. (0, 3, 1).
    """
    parts = []
    for piece in text.strip().lstrip("vV").split("."):
        digits = "".join(ch for ch in piece if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


def is_newer(remote, local):
    """Compare two versions.

    Arguments:
    remote -- the version on GitHub
    local -- the version running now

    Returns:
    True when `remote` is newer.
    """
    return parse_version(remote) > parse_version(local)


def parse_release(data):
    """Read GitHub's description of a release.

    Arguments:
    data -- the release as decoded JSON from GitHub's API

    Returns:
    A Release, or None when it doesn't carry both the download and
    its SHA256SUMS file (an update can't be checked without them, so
    it isn't offered).
    """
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
    """Ask GitHub for the newest release.

    Arguments:
    repo -- "owner/repository"
    downloader -- a Downloader

    Returns:
    The Release, or None if it is incomplete. When the API is
    limiting requests, the release is found through its web page
    instead (release_from_page), so the check still works.
    """
    try:
        return parse_release(json.loads(downloader.get(
            API_URL.format(repo=repo))))
    except urllib.error.HTTPError as error:
        if error.code not in RATE_LIMITED:
            raise
        return release_from_page(repo, downloader)


def release_from_page(repo, downloader):
    """Find the newest release through GitHub's web pages.

    Arguments:
    repo -- "owner/repository"
    downloader -- a Downloader

    Returns:
    The Release (without notes: those come from the API only), or
    None when the address doesn't name a version.
    """
    page = downloader.final_address(LATEST_PAGE_URL.format(repo=repo))
    match = RELEASE_TAG.search(page)
    if match is None:
        return None
    tag, version = match.group(1), match.group(2)
    name = TARBALL_NAME.format(version=version)
    return Release(version=version, notes="", page_url=page,
                   tarball_name=name,
                   tarball_url=DOWNLOAD_URL.format(repo=repo, tag=tag,
                                                   name=name),
                   checksums_url=DOWNLOAD_URL.format(repo=repo, tag=tag,
                                                     name="SHA256SUMS"))


def managed_install_dir(package_file=None):
    """Find the install folder, if this copy may update itself.

    Arguments:
    package_file -- the package's __init__.py (tests pass a pretend
                    one); by default, the one actually running

    Returns:
    The folder install.sh made (holding INSTALL_MARKER), or None when
    this copy wasn't installed that way or the folder can't be written.
    """
    source = package_file or sys.modules[PACKAGE].__file__
    root = Path(source).resolve().parent.parent
    if (root / INSTALL_MARKER).exists() and _writable(root):
        return root
    return None


def _writable(path):
    """Test whether new files can be made in a folder.

    Trying is the only reliable test; permission bits don't show
    read-only file systems or other restrictions.

    Arguments:
    path -- the folder

    Returns:
    True if a test file could be created (it is deleted at once).
    """
    try:
        with tempfile.NamedTemporaryFile(dir=path):
            return True
    except OSError:
        return False


def _expected_sha256(checksums, name):
    """Find the published checksum of a file.

    Arguments:
    checksums -- the SHA256SUMS file's text; each line reads
                 "<64 hex digits>  <file name>" (a * before the name
                 means binary mode and is ignored)
    name -- the file to look for

    Returns:
    The checksum in lower case.

    Raises UpdateError when the file isn't listed.
    """
    for line in checksums.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*") == name:
            return parts[0].lower()
    raise UpdateError("app_update.error.not_listed")


def _safe_extract(archive, dest):
    """Unpack a downloaded archive without letting it escape its folder.

    A harmful archive can hold names like "../../.bashrc" or links
    that point elsewhere, to write outside the folder it is unpacked
    into. Those are refused.

    Arguments:
    archive -- the .tar.gz file
    dest -- the folder to unpack into

    Raises UpdateError when the archive holds an unsafe entry.
    """
    with tarfile.open(archive, "r:gz") as tar:
        # Python 3.12 and later (and patched older versions) have the
        # "data" filter, which does all these checks itself.
        if hasattr(tarfile, "data_filter"):
            tar.extractall(dest, filter="data")
            return
        # Older Python: check every entry ourselves before unpacking.
        root = str(dest.resolve())
        for member in tar.getmembers():
            target = str((dest / member.name).resolve())
            if (not target.startswith(root) or member.issym()
                    or member.islnk()):
                raise UpdateError("app_update.error.unsafe")
        tar.extractall(dest)


def install_release(release, install_dir, downloader):
    """Download, check and install a new version.

    Everything happens in a temporary folder first; the installed
    version is only touched at the very end, by _swap_in().

    Arguments:
    release -- the Release to install
    install_dir -- the folder from managed_install_dir()
    downloader -- a Downloader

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
        # The download must match its published checksum exactly; one
        # changed byte (damage or tampering) gives a different one.
        actual = hashlib.sha256(archive.read_bytes()).hexdigest()
        if actual != _expected_sha256(checksums, release.tarball_name):
            raise UpdateError("app_update.error.damaged")
        unpacked = work / "unpacked"
        unpacked.mkdir()
        _safe_extract(archive, unpacked)
        # The archive holds one top folder ("gpu-dashboard-0.3.2/")
        # with the package inside it.
        found = next(unpacked.glob(f"*/{PACKAGE}/__init__.py"), None)
        if found is None:
            raise UpdateError("app_update.error.no_app")
        _swap_in(found.parent, install_dir)


def _swap_in(new_package, install_dir):
    """Replace the installed version with the new one, safely.

    The new copy is put next to the old one first. Then two renames
    swap them: renaming within one folder is instant, so the app is
    never left half-copied. If the second rename fails, the first is
    undone.

    Arguments:
    new_package -- the unpacked new gpu_dashboard folder
    install_dir -- the install folder
    """
    current = install_dir / PACKAGE
    staged = install_dir / (PACKAGE + ".new")
    backup = install_dir / (PACKAGE + ".old")
    # Leftovers from an earlier update that was interrupted.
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
