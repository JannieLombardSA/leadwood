"""MODEL – how each Linux distribution installs and updates the NVIDIA driver.

Each distro gets a "backend". The backend never runs anything as root itself:
it only says which commands to run. The ViewModel runs them through pkexec,
so the desktop shows its normal password dialog.

To add a distro: subclass DriverBackend, then add it to BACKENDS below.
"""

from __future__ import annotations

import re
import shlex
import shutil
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Callable

from .system import CommandResult, OsInfo, run


@dataclass(frozen=True)
class InstalledDriver:
    package: str = ""
    version: str = ""
    available_version: str = ""     # newest version in the package list, '' if unknown

    @property
    def is_installed(self) -> bool:
        return bool(self.package)

    @property
    def newer_available(self) -> bool:
        return bool(self.version and self.available_version
                    and self.available_version != self.version)


@dataclass(frozen=True)
class CheckResult:
    message: str
    recommended: str = ""


class DriverBackend(ABC):
    label = "Unknown"                 # shown in the window, e.g. "Ubuntu (ubuntu-drivers)"
    source = "–"                      # where the driver packages are downloaded from
    can_update = True

    def __init__(self, runner: Callable[[list[str]], CommandResult] = run):
        self._run = runner

    @classmethod
    @abstractmethod
    def matches(cls, os_info: OsInfo) -> bool: ...

    @abstractmethod
    def installed(self) -> InstalledDriver: ...

    def check_command(self) -> list[str] | None:
        """A non-root command that checks for updates, or None to rely on installed()."""
        return None

    def interpret_check(self, result: CommandResult, current: InstalledDriver) -> CheckResult:
        if not current.is_installed:
            return CheckResult("No NVIDIA driver from your distribution's packages is installed.")
        if current.newer_available:
            return CheckResult(f"Version {current.available_version} is available. "
                               "Click “Update driver”.")
        return CheckResult("You're up to date (according to the last package list refresh).")

    @abstractmethod
    def update_script(self, current: InstalledDriver) -> str | None:
        """Shell commands to run as root, or None when this backend can't update."""

    def update_description(self, current: InstalledDriver) -> str:
        return "This will update your NVIDIA driver."

    def busy_message(self, log: str) -> str | None:
        """If the log shows another program holds the package lock, say so."""
        return None


# ---------------------------------------------------- Ubuntu and its family ---

def _dpkg_nvidia_driver(runner) -> tuple[str, str]:
    out = runner(["dpkg-query", "-W", "-f=${Package}\t${Status}\t${Version}\n",
                  "nvidia-driver*"]).stdout
    for line in out.splitlines():
        parts = line.split("\t")
        if (len(parts) == 3 and parts[1] == "install ok installed"
                and re.fullmatch(r"nvidia-driver(-\d+.*)?", parts[0])):
            return parts[0], parts[2]
    return "", ""


def parse_apt_candidate(text: str) -> str:
    match = re.search(r"Candidate:\s*(\S+)", text)
    return match.group(1) if match and match.group(1) != "(none)" else ""


def parse_ubuntu_drivers(text: str) -> str:
    """Return the package `ubuntu-drivers devices` marks as recommended."""
    for line in text.splitlines():
        match = re.match(r"\s*driver\s*:\s*(\S+).*\brecommended\b", line)
        if match:
            return match.group(1)
    return ""


class _AptMixin:
    def busy_message(self, log: str) -> str | None:
        if "Could not get lock" in log or "Unable to acquire the dpkg frontend lock" in log:
            return ("Another program (probably Discover or Software Updater) is installing "
                    "updates. Close it, wait a minute and try again.")
        return None

    def _installed_apt(self) -> InstalledDriver:
        package, version = _dpkg_nvidia_driver(self._run)
        if not package:
            return InstalledDriver()
        available = parse_apt_candidate(self._run(["apt-cache", "policy", package]).stdout)
        return InstalledDriver(package, version, available)


class UbuntuBackend(_AptMixin, DriverBackend):
    """Ubuntu, Kubuntu, Linux Mint, Pop!_OS, Zorin… – anything with ubuntu-drivers."""
    label = "Ubuntu family (ubuntu-drivers)"
    source = "Your distribution's official Ubuntu package archive (the servers in your Software Sources)"

    @classmethod
    def matches(cls, os_info):
        return "ubuntu" in os_info.ids and bool(shutil.which("ubuntu-drivers"))

    def installed(self):
        return self._installed_apt()

    def check_command(self):
        return ["ubuntu-drivers", "devices"]

    def interpret_check(self, result, current):
        recommended = parse_ubuntu_drivers(result.stdout)
        if not recommended:
            return CheckResult("Ubuntu has no recommended NVIDIA driver for this card.")
        if not current.is_installed:
            msg = f"You can install {recommended}. Click “Update driver”."
        elif current.package != recommended:
            msg = (f"Ubuntu now recommends {recommended} (you have {current.package}). "
                   "Click “Update driver” to switch.")
        elif current.newer_available:
            msg = "A newer release of your driver is available. Click “Update driver”."
        else:
            msg = "You're up to date."
        return CheckResult(msg, recommended)

    def update_script(self, current):
        # ubuntu-drivers installs Ubuntu's pre-built, signed driver, so it works with
        # Secure Boot switched on. It also upgrades the branch you already have.
        return "apt-get update && ubuntu-drivers install"

    def update_description(self, current):
        return ("This will install the NVIDIA driver Ubuntu recommends for your card "
                "(or the newest release of it). Ubuntu's drivers are signed, so they work "
                "with Secure Boot on.")


class DebianBackend(_AptMixin, DriverBackend):
    """Debian with the nvidia-driver package from non-free."""
    label = "Debian (apt)"
    source = "Debian's official non-free repository (the servers in /etc/apt/sources.list)"

    @classmethod
    def matches(cls, os_info):
        return bool({"debian", "ubuntu"} & os_info.ids) and bool(shutil.which("apt-get"))

    def installed(self):
        return self._installed_apt()

    def update_script(self, current):
        if not current.is_installed:
            return None
        return ("apt-get update && apt-get install --only-upgrade -y "
                + shlex.quote(current.package))

    def update_description(self, current):
        return (f"This will update {current.package} to the newest version in your "
                "Debian package list.")


# ------------------------------------------------------------------ Fedora ---

def parse_dnf_check_update(text: str, package: str) -> str:
    """Return the new version from `dnf check-update <package>` output, '' if none."""
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0].split(".")[0] == package:
            return parts[1]
    return ""


class FedoraBackend(DriverBackend):
    """Fedora with RPM Fusion's akmod-nvidia."""
    label = "Fedora (RPM Fusion)"
    source = "RPM Fusion's nonfree repository (rpmfusion.org)"

    def __init__(self, runner=run, secure_boot: Callable[[], str] | None = None):
        super().__init__(runner)
        from .system import secure_boot_state
        self._secure_boot = secure_boot or secure_boot_state

    @classmethod
    def matches(cls, os_info):
        return "fedora" in os_info.ids and bool(shutil.which("dnf"))

    def installed(self):
        out = self._run(["rpm", "-q", "--qf", "%{NAME}\t%{VERSION}-%{RELEASE}\n",
                         "akmod-nvidia"]).stdout
        parts = out.split("\t")
        if len(parts) == 2:
            return InstalledDriver(parts[0], parts[1].strip())
        return InstalledDriver()

    def check_command(self):
        return ["dnf", "-q", "check-update", "akmod-nvidia"]

    def interpret_check(self, result, current):
        if not current.is_installed:
            return CheckResult("akmod-nvidia isn't installed. Follow RPM Fusion's NVIDIA "
                               "guide (rpmfusion.org/Howto/NVIDIA) to install it first.")
        new = parse_dnf_check_update(result.stdout, "akmod-nvidia")
        if result.returncode == 100 and new:
            return CheckResult(f"Version {new} is available. Click “Update driver”.")
        if result.returncode == 0:
            return CheckResult("You're up to date.")
        return CheckResult("Couldn't check for updates (no internet, or dnf is busy).")

    def update_script(self, current):
        if not current.is_installed:
            return None
        # akmods --force builds the new kernel module now. Rebooting before that
        # build finishes is the classic cause of "the driver broke" on Fedora.
        return ("dnf upgrade -y --refresh 'akmod-nvidia*' 'xorg-x11-drv-nvidia*' "
                "&& akmods --force")

    def update_description(self, current):
        text = ("This will update the NVIDIA driver from RPM Fusion and then build it for "
                "your kernel. The build takes a few minutes – the window tells you when "
                "it's safe to restart.")
        if self._secure_boot() == "enabled":
            text += ("\n\nSecure Boot is on: the driver only loads if you've already enrolled "
                     "your akmods signing key (rpmfusion.org/Howto/Secure Boot).")
        return text

    def busy_message(self, log):
        if "Waiting for process" in log or "is locked" in log:
            return "Another program is installing updates. Wait for it to finish and try again."
        return None


# -------------------------------------------------------------------- Arch ---

class ArchBackend(DriverBackend):
    """Arch, EndeavourOS, Manjaro… Arch only supports updating the whole system."""
    label = "Arch family (pacman)"
    source = "Your distribution's official repositories (the mirrors in /etc/pacman.d/mirrorlist)"

    @classmethod
    def matches(cls, os_info):
        return "arch" in os_info.ids and bool(shutil.which("pacman"))

    def installed(self):
        parts = self._run(["pacman", "-Q", "nvidia-utils"]).stdout.split()
        if len(parts) == 2:
            return InstalledDriver(parts[0], parts[1])
        return InstalledDriver()

    def check_command(self):
        return ["checkupdates"] if shutil.which("checkupdates") else None

    def interpret_check(self, result, current):
        if not current.is_installed:
            return CheckResult("nvidia-utils isn't installed. See the Arch wiki's NVIDIA page.")
        for line in result.stdout.splitlines():
            if line.startswith("nvidia-utils "):
                return CheckResult(f"Update available: {line}. Click “Update driver”.")
        return CheckResult("You're up to date.")

    def update_script(self, current):
        if not current.is_installed:
            return None
        return "pacman -Syu --noconfirm"

    def update_description(self, current):
        return ("Arch only supports full system upgrades, so this updates ALL your packages, "
                "not just the driver (pacman -Syu). Check archlinux.org/news first for "
                "anything that needs manual steps.")

    def busy_message(self, log):
        if "unable to lock database" in log:
            return "Another program is using pacman. Wait for it to finish and try again."
        return None


# ------------------------------------------------------------- fallback ---

class UnsupportedBackend(DriverBackend):
    label = "Not supported yet"
    can_update = False

    @classmethod
    def matches(cls, os_info):
        return True

    def installed(self):
        return InstalledDriver()

    def interpret_check(self, result, current):
        return CheckResult("Driver updates aren't supported on this distribution yet – "
                           "use your system's own updater. Contributions welcome!")

    def update_script(self, current):
        return None


BACKENDS: list[type[DriverBackend]] = [
    UbuntuBackend, DebianBackend, FedoraBackend, ArchBackend, UnsupportedBackend,
]


def pick_backend(os_info: OsInfo, runner=run) -> DriverBackend:
    for backend in BACKENDS:
        if backend.matches(os_info):
            return backend(runner)
    return UnsupportedBackend(runner)
