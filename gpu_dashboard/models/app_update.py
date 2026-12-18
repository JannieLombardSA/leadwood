"""MODEL – keeping GPU Dashboard itself up to date.

New versions are published as GitHub releases. Each release carries:
  * gpu-dashboard-<version>.tar.gz   the source
  * SHA256SUMS                       checksums, so a damaged download is refused

The update replaces only the app's own folder (~/.local/share/gpu-dashboard),
so it needs no password. If anything goes wrong, the old version is put back.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

API_URL = "https://api.github.com/repos/{repo}/releases/latest"
INSTALL_MARKER = ".gpu-dashboard-install"     # written by install.sh
PACKAGE = "gpu_dashboard"


@dataclass(frozen=True)
class Release:
    version: str
    notes: str
    page_url: str
    tarball_name: str
    tarball_url: str
    checksums_url: str


def parse_version(text: str) -> tuple[int, ...]:
    parts = []
    for piece in text.strip().lstrip("vV").split("."):
        digits = "".join(ch for ch in piece if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


def is_newer(remote: str, local: str) -> bool:
    return parse_version(remote) > parse_version(local)


def parse_release(data: dict) -> Release | None:
    """Turn GitHub's release JSON into a Release, or None if it lacks our files."""
    assets = {a.get("name", ""): a.get("browser_download_url", "") for a in data.get("assets", [])}
    tarball = next((n for n in assets if n.startswith("gpu-dashboard-") and n.endswith(".tar.gz")), "")
    if not tarball or "SHA256SUMS" not in assets:
        return None
    return Release(version=data.get("tag_name", "").lstrip("vV"),
                   notes=data.get("body") or "",
                   page_url=data.get("html_url", ""),
                   tarball_name=tarball,
                   tarball_url=assets[tarball],
                   checksums_url=assets["SHA256SUMS"])


Opener = Callable[..., object]


def _get(url: str, opener: Opener, user_agent: str, timeout: float = 20) -> bytes:
    request = urllib.request.Request(url, headers={
        "User-Agent": user_agent, "Accept": "application/vnd.github+json"})
    with opener(request, timeout=timeout) as response:
        return response.read()


def fetch_latest(repo: str, user_agent: str, opener: Opener = urllib.request.urlopen) -> Release | None:
    data = json.loads(_get(API_URL.format(repo=repo), opener, user_agent))
    return parse_release(data)


def managed_install_dir(package_file: str | None = None) -> Path | None:
    """The folder install.sh created, if we're running from it and can write to it."""
    package_dir = Path(package_file or sys.modules[PACKAGE].__file__).resolve().parent
    root = package_dir.parent
    if (root / INSTALL_MARKER).exists() and _writable(root):
        return root
    return None


def _writable(path: Path) -> bool:
    try:
        probe = tempfile.NamedTemporaryFile(dir=path, delete=True)
        probe.close()
        return True
    except OSError:
        return False


def _expected_sha256(checksums: str, name: str) -> str:
    for line in checksums.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*") == name:
            return parts[0].lower()
    raise ValueError(f"{name} isn't listed in SHA256SUMS")


def _safe_extract(archive: Path, dest: Path) -> None:
    with tarfile.open(archive, "r:gz") as tar:
        if hasattr(tarfile, "data_filter"):
            tar.extractall(dest, filter="data")
            return
        for member in tar.getmembers():          # older Python: check paths ourselves
            target = (dest / member.name).resolve()
            if not str(target).startswith(str(dest.resolve())) or member.issym() or member.islnk():
                raise ValueError(f"Unsafe path in archive: {member.name}")
        tar.extractall(dest)


def install_release(release: Release, install_dir: Path, user_agent: str,
                    opener: Opener = urllib.request.urlopen) -> None:
    """Download, verify and swap in the new version. Raises on any problem,
    leaving the current version untouched."""
    with tempfile.TemporaryDirectory(prefix="gpu-dashboard-update-") as tmp:
        tmp = Path(tmp)
        archive = tmp / release.tarball_name
        archive.write_bytes(_get(release.tarball_url, opener, user_agent, timeout=120))
        checksums = _get(release.checksums_url, opener, user_agent).decode(errors="replace")

        actual = hashlib.sha256(archive.read_bytes()).hexdigest()
        if actual != _expected_sha256(checksums, release.tarball_name):
            raise ValueError("The download is damaged (checksum mismatch). Nothing was changed.")

        unpacked = tmp / "unpacked"
        unpacked.mkdir()
        _safe_extract(archive, unpacked)
        new_package = next(unpacked.glob(f"*/{PACKAGE}/__init__.py"), None)
        if new_package is None:
            raise ValueError("The download doesn't contain the app. Nothing was changed.")

        current = install_dir / PACKAGE
        staged = install_dir / f"{PACKAGE}.new"
        backup = install_dir / f"{PACKAGE}.old"
        shutil.rmtree(staged, ignore_errors=True)
        shutil.rmtree(backup, ignore_errors=True)
        shutil.copytree(new_package.parent, staged)
        current.rename(backup)
        try:
            staged.rename(current)
        except OSError:
            backup.rename(current)               # put the old version back
            raise
        shutil.rmtree(backup, ignore_errors=True)
