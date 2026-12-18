"""MODEL – small helpers for talking to the operating system.

Nothing in the models package imports Qt, so it can be tested on its own.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

SECURE_BOOT_EFIVAR = Path(
    "/sys/firmware/efi/efivars/SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c")


@dataclass(frozen=True)
class CommandResult:
    returncode: int
    stdout: str


def run(cmd: list[str], timeout: float = 10) -> CommandResult:
    """Run a command without root. Never raises: a missing program gives returncode 127."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return CommandResult(r.returncode, r.stdout.strip())
    except FileNotFoundError:
        return CommandResult(127, "")
    except (OSError, subprocess.TimeoutExpired):
        return CommandResult(1, "")


def read_text(path: Path | str) -> str:
    try:
        return Path(path).read_text().strip()
    except OSError:
        return ""


def parse_os_release(text: str) -> dict[str, str]:
    """Turn /etc/os-release into a dict, e.g. {'ID': 'ubuntu', 'ID_LIKE': 'debian'}."""
    info = {}
    for line in text.splitlines():
        if "=" in line and not line.startswith("#"):
            key, value = line.split("=", 1)
            info[key.strip()] = value.strip().strip('"').strip("'")
    return info


@dataclass(frozen=True)
class OsInfo:
    name: str
    ids: frozenset[str]          # ID plus everything in ID_LIKE

    @classmethod
    def from_release(cls, release: dict[str, str]) -> "OsInfo":
        ids = {release.get("ID", "").lower()}
        ids.update(release.get("ID_LIKE", "").lower().split())
        ids.discard("")
        return cls(release.get("PRETTY_NAME") or release.get("NAME") or "Linux", frozenset(ids))

    @classmethod
    def current(cls) -> "OsInfo":
        text = read_text("/etc/os-release") or read_text("/usr/lib/os-release")
        return cls.from_release(parse_os_release(text))


def secure_boot_state() -> str:
    """'enabled', 'disabled' or 'unknown' – read straight from the firmware, no root needed."""
    try:
        data = SECURE_BOOT_EFIVAR.read_bytes()
    except OSError:
        return "unknown"
    return "enabled" if data and data[-1] == 1 else "disabled"


def prime_mode(runner=run) -> str:
    """Hybrid-graphics mode on Ubuntu-family laptops: 'on-demand', 'nvidia', 'intel' or ''."""
    return runner(["prime-select", "query"]).stdout.strip()
