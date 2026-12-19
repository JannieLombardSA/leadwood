"""MODEL: small helpers for talking to the operating system.

Nothing in the models package imports Qt, so it can be tested on its own.
"""

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

# The firmware variable that holds the Secure Boot switch. The long
# number is the EFI "global variable" GUID, the same on every computer.
SECURE_BOOT_EFIVAR = Path(
    "/sys/firmware/efi/efivars/"
    "SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c")
# The exit code shells use for "command not found".
NOT_FOUND = 127

# Ways to ask each package manager for the installed Mesa version,
# tried in order until one answers: Debian/Ubuntu (two package names,
# newest first), Fedora, then Arch.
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
    """Run a command as the current user (never as root).

    Never raises: a missing program gives return code 127, and any
    other failure (no permission, too slow) gives 1 with no output.
    Callers can therefore always just look at the result.

    Arguments:
    cmd -- the command and its arguments, as a list
    timeout -- seconds to wait before giving up

    Returns:
    A CommandResult with the exit code and the printed text, trimmed.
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
    """Read a small text file such as one under /sys or /etc.

    Arguments:
    path -- the file to read

    Returns:
    The text without surrounding spaces, or '' when the file is
    missing or can't be read.
    """
    try:
        return Path(path).read_text().strip()
    except OSError:
        return ""


def parse_os_release(text):
    """Read the distribution's description file.

    Arguments:
    text -- the contents of /etc/os-release (KEY=value lines)

    Returns:
    A dict, e.g. {"ID": "ubuntu", "PRETTY_NAME": "Ubuntu 26.04 LTS"},
    with any quotes around the values removed.
    """
    info = {}
    for line in text.splitlines():
        if "=" in line and not line.startswith("#"):
            key, value = line.split("=", 1)
            info[key.strip()] = value.strip().strip('"').strip("'")
    return info


@dataclass(frozen=True)
class OsInfo:
    """The distribution's name and the IDs it is based on.

    `ids` holds the distribution's own ID plus everything in ID_LIKE,
    so Linux Mint gives {"linuxmint", "ubuntu", "debian"} and backends
    can simply ask "is ubuntu in ids?".
    """

    name: str
    ids: frozenset

    @classmethod
    def from_release(cls, release):
        """Build an OsInfo from a parsed os-release file.

        Arguments:
        release -- the dict from parse_os_release()

        Returns:
        The OsInfo.
        """
        ids = {release.get("ID", "").lower()}
        ids.update(release.get("ID_LIKE", "").lower().split())
        ids.discard("")
        name = release.get("PRETTY_NAME") or release.get("NAME") or "Linux"
        return cls(name, frozenset(ids))

    @classmethod
    def current(cls):
        """Describe the computer this runs on.

        Returns:
        The OsInfo. /usr/lib/os-release is the standard fallback when
        /etc/os-release is missing.
        """
        text = (read_text("/etc/os-release")
                or read_text("/usr/lib/os-release"))
        return cls.from_release(parse_os_release(text))


def secure_boot_state():
    """Read whether Secure Boot is switched on in the firmware.

    Returns:
    "enabled", "disabled" or "unknown" (older computers without EFI,
    or the variable can't be read).
    """
    try:
        data = SECURE_BOOT_EFIVAR.read_bytes()
    except OSError:
        return "unknown"
    # The file is 4 bytes of attributes followed by the value; the
    # last byte is 1 when Secure Boot is on.
    if data and data[-1] == 1:
        return "enabled"
    return "disabled"


def prime_mode(runner=run):
    """Read the hybrid-graphics mode on Ubuntu-family systems.

    Arguments:
    runner -- runs a command (tests pass a fake one)

    Returns:
    "on-demand", "nvidia" or "intel", or '' when prime-select isn't
    installed (other distributions).
    """
    return runner(["prime-select", "query"]).stdout.strip()


def kernel_release():
    """Read the running Linux kernel's version.

    Returns:
    The version, e.g. "6.17.0-8-generic".
    """
    return os.uname().release


def mesa_version(runner=run):
    """Find the installed Mesa version with the system's package tool.

    Arguments:
    runner -- runs a command (tests pass a fake one)

    Returns:
    The version, or '' if no package tool knows it.
    """
    for query in MESA_QUERIES:
        version = _version_from(query[0], runner(list(query)))
        if version:
            return version
    return ""


def _version_from(tool, result):
    """Take the version out of one package tool's answer.

    Arguments:
    tool -- the program that answered, e.g. "dpkg-query"
    result -- its CommandResult

    Returns:
    The version, or ''.
    """
    if result.returncode != 0 or not result.stdout:
        return ""
    if tool == "dpkg-query":
        # "install ok installed 25.2.3-1ubuntu1": the version is the
        # last word, and only counts if the status says "installed"
        # (not "deinstall ok config-files", a removed package).
        status, _, version = result.stdout.rpartition(" ")
        return version if status.endswith(" installed") else ""
    # rpm prints just the version; pacman prints "mesa 1:25.2.3-1".
    return result.stdout.split()[-1]
