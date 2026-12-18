"""MODEL: small helpers for talking to the operating system.

Nothing in the models package imports Qt, so it can be tested on its own.
"""

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

SECURE_BOOT_EFIVAR = Path(
    "/sys/firmware/efi/efivars/"
    "SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c")
NOT_FOUND = 127

# Ways to ask each package manager for the installed Mesa version.
MESA_QUERIES = (
    ("dpkg-query", "-W", "-f=${Status} ${Version}", "mesa-libgallium"),
    ("dpkg-query", "-W", "-f=${Status} ${Version}", "libgl1-mesa-dri"),
    ("rpm", "-q", "--qf", "%{VERSION}", "mesa-dri-drivers"),
    ("pacman", "-Q", "mesa"),
)


@dataclass(frozen=True)
class CommandResult:
    """What a command printed and how it ended."""

    returncode: int
    stdout: str


def run(cmd, timeout=10):
    """Run a command without root and return a CommandResult.

    Never raises: a missing program gives return code 127.
    """
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        return CommandResult(NOT_FOUND, "")
    except (OSError, subprocess.TimeoutExpired):
        return CommandResult(1, "")
    return CommandResult(result.returncode, result.stdout.strip())


def read_text(path):
    """Return the stripped text of a small file, or '' if missing."""
    try:
        return Path(path).read_text().strip()
    except OSError:
        return ""


def parse_os_release(text):
    """Return /etc/os-release as a dict, e.g. {'ID': 'ubuntu'}."""
    info = {}
    for line in text.splitlines():
        if "=" in line and not line.startswith("#"):
            key, value = line.split("=", 1)
            info[key.strip()] = value.strip().strip('"').strip("'")
    return info


@dataclass(frozen=True)
class OsInfo:
    """The distribution's name and the IDs it is based on."""

    name: str
    ids: frozenset

    @classmethod
    def from_release(cls, release):
        """Return an OsInfo built from a parsed os-release dict."""
        ids = {release.get("ID", "").lower()}
        ids.update(release.get("ID_LIKE", "").lower().split())
        ids.discard("")
        name = release.get("PRETTY_NAME") or release.get("NAME") or "Linux"
        return cls(name, frozenset(ids))

    @classmethod
    def current(cls):
        """Return the OsInfo of the computer this runs on."""
        text = (read_text("/etc/os-release")
                or read_text("/usr/lib/os-release"))
        return cls.from_release(parse_os_release(text))


def secure_boot_state():
    """Return 'enabled', 'disabled' or 'unknown', read from firmware."""
    try:
        data = SECURE_BOOT_EFIVAR.read_bytes()
    except OSError:
        return "unknown"
    if data and data[-1] == 1:
        return "enabled"
    return "disabled"


def prime_mode(runner=run):
    """Return the hybrid-graphics mode ('on-demand', 'nvidia', ...)."""
    return runner(["prime-select", "query"]).stdout.strip()


def kernel_release():
    """Return the running Linux kernel version, e.g. '6.17.0-8'."""
    return os.uname().release


def mesa_version(runner=run):
    """Return the installed Mesa version, or '' if it can't be found."""
    for query in MESA_QUERIES:
        version = _version_from(query[0], runner(list(query)))
        if version:
            return version
    return ""


def _version_from(tool, result):
    """Return the version in one package tool's answer, or ''."""
    if result.returncode != 0 or not result.stdout:
        return ""
    if tool == "dpkg-query":
        status, _, version = result.stdout.rpartition(" ")
        return version if status.endswith(" installed") else ""
    return result.stdout.split()[-1]
