"""MODEL: how each Linux distribution installs and updates graphics drivers.

There are two kinds of driver:
  * nvidia  the NVIDIA driver, a separate package on every distribution
  * mesa    the graphics library that, with the kernel, drives AMD and
            Intel graphics; it comes with normal system updates

Each distribution gets a "backend" per kind. A backend never runs
anything as root itself: it only says which commands to run. The
ViewModel runs them through pkexec, so the desktop shows its normal
password window. Every message is a words key, never a sentence.

To add a distribution: write one backend class per kind and add it to
NVIDIA_BACKENDS and MESA_BACKENDS below.
"""

import re
import shlex
import shutil
from dataclasses import dataclass

from .system import read_text, run, secure_boot_state

APT_LOCK_TEXT = ("Could not get lock", "Unable to acquire the dpkg")
# Servers that belong to a distribution's own archive, and who packs it.
OFFICIAL_APT_HOSTS = (
    ("archive.ubuntu.com", "packager.ubuntu"),
    ("security.ubuntu.com", "packager.ubuntu"),
    ("ports.ubuntu.com", "packager.ubuntu"),
    ("linuxmint.com", "packager.mint"),
    ("debian.org", "packager.debian"),
)
ARCH_REPOS = frozenset({"core", "extra", "multilib"})
MESA_APT_PACKAGES = (
    "mesa-libgallium", "libgl1-mesa-dri", "mesa-vulkan-drivers",
    "libglx-mesa0", "libegl-mesa0", "mesa-va-drivers",
)
MESA_RPM_PACKAGES = ("mesa-dri-drivers", "mesa-vulkan-drivers")
DNF_UPDATES_FOUND = 100


# --------------------------------------------------------------- types ---

@dataclass(frozen=True)
class Message:
    """A words key plus the values to fill into it."""

    key: str
    values: tuple = ()

    def params(self):
        """Return the values as a dict."""
        return dict(self.values)


def msg(key, **values):
    """Return a Message for `key` with `values` filled in later."""
    return Message(key, tuple(values.items()))


@dataclass(frozen=True)
class InstalledDriver:
    """The installed driver package and the newest version on offer."""

    package: str = ""
    version: str = ""
    available_version: str = ""
    packages: tuple = ()         # every package an update touches

    @property
    def is_installed(self):
        """Return True when the driver package is installed."""
        return bool(self.package)

    @property
    def newer_available(self):
        """Return True when the package list has a newer version."""
        return bool(self.version and self.available_version
                    and self.available_version != self.version)


@dataclass(frozen=True)
class CheckResult:
    """The outcome of checking for a driver update."""

    message: Message
    recommended: str = ""
    up_to_date: bool = False


@dataclass(frozen=True)
class PackageSource:
    """Where a driver package comes from."""

    package: str
    packager_key: str = ""
    location: str = ""          # server address or repository name
    section: str = ""           # e.g. "resolute-updates/restricted"
    official: bool = None       # None: couldn't tell
    note: Message = None
    maker_key: str = "maker.nvidia"


# ------------------------------------------------------------- parsers ---

def parse_apt_candidate(text):
    """Return the candidate version from `apt-cache policy`, or ''."""
    match = re.search(r"Candidate:\s*(\S+)", text)
    if match and match.group(1) != "(none)":
        return match.group(1)
    return ""


def parse_apt_sources(text):
    """Return (url, section) pairs offering the candidate version."""
    candidate = parse_apt_candidate(text)
    found, current, in_table = [], None, False
    for line in text.splitlines():
        in_table = in_table or "Version table:" in line
        # A version line: " *** 620.73.04-0ubuntu1 500"
        version = re.match(r"^\s*(?:\*\*\*\s+)?(\S+)\s+-?\d+\s*$", line)
        # A source line: "   500 http://archive... resolute/main ..."
        source = re.match(r"^\s+-?\d+\s+(\S+://\S+)\s+(\S+)", line)
        if in_table and version:
            current = version.group(1)
        elif in_table and source and current == candidate:
            found.append((source.group(1), source.group(2)))
    return found


def parse_ubuntu_drivers(text):
    """Return the package `ubuntu-drivers devices` recommends, or ''."""
    for line in text.splitlines():
        match = re.match(r"\s*driver\s*:\s*(\S+).*\brecommended\b", line)
        if match:
            return match.group(1)
    return ""


def parse_dnf_check_update(text, package):
    """Return the new version in `dnf check-update` output, or ''."""
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0].split(".")[0] == package:
            return parts[1]
    return ""


def parse_repo_field(text):
    """Return the repository from `dnf info` or `pacman -Si`, or ''."""
    match = re.search(
        r"^(?:From repository|From repo|Repository|Repo)\s*:\s*(\S+)",
        text, re.MULTILINE)
    return match.group(1) if match else ""


def parse_pacman_conf(text):
    """Return {repository: server or mirror-list path} from pacman.conf."""
    repos, current = {}, None
    for raw in text.splitlines():
        line = raw.strip()
        header = re.match(r"^\[(.+)\]$", line)
        entry = re.match(r"^(Server|Include)\s*=\s*(\S+)", line)
        if header:
            current = header.group(1)
        elif entry and current and current != "options":
            repos.setdefault(current, entry.group(2))
    return repos


def first_server(text):
    """Return the first uncommented Server address in a mirror list."""
    for line in text.splitlines():
        match = re.match(r"^\s*Server\s*=\s*(\S+)", line)
        if match:
            return match.group(1)
    return ""


# ---------------------------------------------------------------- base ---

class DriverBackend:
    """What every backend can answer. Subclasses fill in the parts."""

    kind = "nvidia"
    label_key = "method.unsupported"
    maker_key = "maker.nvidia"
    packager_key = ""
    can_update = True

    def __init__(self, runner=run):
        """Use `runner` to run commands (tests pass a fake one)."""
        self._run = runner

    @classmethod
    def matches(cls, os_info):
        """Return True when this backend fits the distribution."""
        return False

    def installed(self):
        """Return the installed driver as an InstalledDriver."""
        return InstalledDriver()

    def check_command(self):
        """Return a non-root command that checks for updates, or None."""
        return None

    def interpret_check(self, result, current):
        """Return a CheckResult from the check command's result."""
        if not current.is_installed:
            return CheckResult(msg("check.not_installed"))
        if current.newer_available:
            return CheckResult(msg("check.newer",
                                   version=current.available_version))
        return CheckResult(msg("check.up_to_date"), up_to_date=True)

    def update_script(self, current):
        """Return shell commands to run as root, or None."""
        return None

    def update_message(self, current):
        """Return the Message that explains what an update will do."""
        return msg("confirm.generic")

    def busy_key(self, log):
        """Return a words key if another program holds the lock."""
        return None

    def target_package(self, current, recommended=""):
        """Return the package an update would download."""
        return current.package

    def package_source(self, package):
        """Return where `package` would be downloaded from."""
        return PackageSource(package, self.packager_key,
                             maker_key=self.maker_key)


class UnsupportedBackend(DriverBackend):
    """Used when no backend fits: figures only, no updates."""

    can_update = False

    def __init__(self, runner=run, kind="nvidia"):
        """Stand in for the `kind` of driver on this distribution."""
        super().__init__(runner)
        self.kind = kind
        self.maker_key = "maker.nvidia" if kind == "nvidia" else "maker.mesa"

    def interpret_check(self, result, current):
        """Return the "not supported here" result."""
        return CheckResult(msg("check.unsupported"))


# ----------------------------------------------- apt (Ubuntu, Mint, Debian)

class AptTools:
    """Shared apt helpers for Ubuntu, Linux Mint and Debian backends."""

    def _dpkg_installed(self, patterns):
        """Return [(package, version)] of installed packages."""
        out = self._run(["dpkg-query", "-W",
                         "-f=${Package}\t${Status}\t${Version}\n",
                         *patterns]).stdout
        rows = []
        for line in out.splitlines():
            parts = line.split("\t")
            if len(parts) == 3 and parts[1] == "install ok installed":
                rows.append((parts[0], parts[2]))
        return rows

    def _candidate(self, package):
        """Return the newest version of `package` in apt's list."""
        policy = self._run(["apt-cache", "policy", package]).stdout
        return parse_apt_candidate(policy)

    def busy_key(self, log):
        """Return "busy.apt" if another program holds the apt lock."""
        return "busy.apt" if any(t in log for t in APT_LOCK_TEXT) else None

    def package_source(self, package):
        """Return where apt would download `package` from."""
        policy = self._run(["apt-cache", "policy", package]).stdout
        sources = parse_apt_sources(policy) if package else []
        if not sources:
            return PackageSource(package, maker_key=self.maker_key,
                                 note=msg("source.not_found"))
        url, section = sources[0]
        host = re.sub(r"^\S+://", "", url).split("/")[0].lower()
        if "launchpad" in host and "ppa" in host:
            return PackageSource(package, "packager.ppa", url, section,
                                 False, msg("source.ppa"), self.maker_key)
        packager = _apt_packager(host)
        note = None if packager else msg("source.mirror")
        return PackageSource(package, packager or "packager.distribution",
                             url, section, bool(packager), note,
                             self.maker_key)


def _apt_packager(host):
    """Return the packager key for an official archive host, or ''."""
    for official, key in OFFICIAL_APT_HOSTS:
        if host == official or host.endswith("." + official):
            return key
    return ""


def _has(program):
    """Return True when `program` is installed."""
    return shutil.which(program) is not None


class UbuntuNvidia(AptTools, DriverBackend):
    """Ubuntu, Kubuntu, Linux Mint, Pop!_OS, Zorin: ubuntu-drivers."""

    label_key = "method.ubuntu"
    packager_key = "packager.ubuntu"

    @classmethod
    def matches(cls, os_info):
        """Return True on the Ubuntu family with ubuntu-drivers."""
        return "ubuntu" in os_info.ids and _has("ubuntu-drivers")

    def installed(self):
        """Return the installed nvidia-driver-NNN package."""
        rows = [r for r in self._dpkg_installed(["nvidia-driver*"])
                if re.fullmatch(r"nvidia-driver-\d+.*", r[0])]
        if not rows:
            return InstalledDriver()
        package, version = rows[0]
        return InstalledDriver(package, version, self._candidate(package))

    def check_command(self):
        """Return the command that lists recommended drivers."""
        return ["ubuntu-drivers", "devices"]

    def interpret_check(self, result, current):
        """Return the result of comparing with the recommended driver."""
        recommended = parse_ubuntu_drivers(result.stdout)
        if not recommended:
            return CheckResult(msg("check.ubuntu.none"))
        if not current.is_installed:
            return CheckResult(msg("check.ubuntu.can_install",
                                   package=recommended), recommended)
        if current.package != recommended:
            return CheckResult(msg("check.ubuntu.switch",
                                   package=recommended,
                                   current=current.package), recommended)
        if current.newer_available:
            return CheckResult(msg("check.newer",
                                   version=current.available_version),
                               recommended)
        return CheckResult(msg("check.ubuntu.up_to_date",
                               package=current.package,
                               version=current.version),
                           recommended, up_to_date=True)

    def update_script(self, current):
        """Return the commands that install the recommended driver."""
        return "apt-get update && ubuntu-drivers install"

    def update_message(self, current):
        """Return the explanation shown before updating."""
        return msg("confirm.nvidia.ubuntu")

    def target_package(self, current, recommended=""):
        """Return the recommended package, or the installed one."""
        return recommended or current.package


class DebianNvidia(AptTools, DriverBackend):
    """Debian and LMDE: the nvidia-driver package from non-free."""

    label_key = "method.debian"
    packager_key = "packager.debian"

    @classmethod
    def matches(cls, os_info):
        """Return True on apt-based systems without ubuntu-drivers."""
        return bool({"debian", "ubuntu"} & os_info.ids) and _has("apt-get")

    def installed(self):
        """Return the installed nvidia-driver package."""
        rows = [r for r in self._dpkg_installed(["nvidia-driver*"])
                if re.fullmatch(r"nvidia-driver(-\d+.*)?", r[0])]
        if not rows:
            return InstalledDriver()
        package, version = rows[0]
        return InstalledDriver(package, version, self._candidate(package))

    def update_script(self, current):
        """Return the commands that upgrade the installed driver."""
        if not current.is_installed:
            return None
        return ("apt-get update && apt-get install --only-upgrade -y "
                + shlex.quote(current.package))

    def update_message(self, current):
        """Return the explanation shown before updating."""
        return msg("confirm.nvidia.debian", package=current.package)


class MesaApt(AptTools, DriverBackend):
    """Mesa on Ubuntu, Linux Mint and Debian."""

    kind = "mesa"
    label_key = "method.apt"
    maker_key = "maker.mesa"
    packager_key = "packager.distribution"

    @classmethod
    def matches(cls, os_info):
        """Return True on apt-based systems."""
        return bool({"debian", "ubuntu"} & os_info.ids) and _has("apt-get")

    def installed(self):
        """Return the installed Mesa packages."""
        rows = self._dpkg_installed(list(MESA_APT_PACKAGES))
        if not rows:
            return InstalledDriver()
        names = [name for name, _ in rows]
        reference = next(p for p in MESA_APT_PACKAGES if p in names)
        version = dict(rows)[reference]
        return InstalledDriver(reference, version,
                               self._candidate(reference), tuple(names))

    def update_script(self, current):
        """Return the commands that upgrade the installed Mesa packages."""
        if not current.is_installed:
            return None
        names = " ".join(shlex.quote(p) for p in current.packages)
        return ("apt-get update && apt-get install --only-upgrade -y "
                + names)

    def update_message(self, current):
        """Return the explanation shown before updating."""
        return msg("confirm.mesa.apt")


# ------------------------------------------------------------- Fedora ---

class DnfTools:
    """Shared dnf helpers for the Fedora backends."""

    official_prefixes = ("rpmfusion-nonfree",)

    def _rpm_installed(self, packages):
        """Return [(package, version)] of installed packages."""
        out = self._run(["rpm", "-q", "--qf",
                         "%{NAME}\t%{VERSION}-%{RELEASE}\n",
                         *packages]).stdout
        rows = []
        for line in out.splitlines():
            parts = line.split("\t")
            if len(parts) == 2:
                rows.append((parts[0], parts[1].strip()))
        return rows

    def busy_key(self, log):
        """Return "busy.dnf" if another program is using dnf."""
        locked = "Waiting for process" in log or "is locked" in log
        return "busy.dnf" if locked else None

    def package_source(self, package):
        """Return the repository dnf would download `package` from."""
        repo = parse_repo_field(
            self._run(["dnf", "-q", "info", package]).stdout)
        if not repo:
            return PackageSource(package, self.packager_key,
                                 note=msg("source.not_found"),
                                 maker_key=self.maker_key)
        official = repo.startswith(self.official_prefixes)
        note = None if official else msg("source.other_repo", repo=repo)
        return PackageSource(package, self.packager_key, repo, "",
                             official, note, self.maker_key)

    def _dnf_check(self, result, current):
        """Return a CheckResult from `dnf check-update`."""
        new = parse_dnf_check_update(result.stdout, current.package)
        if result.returncode == DNF_UPDATES_FOUND and new:
            return CheckResult(msg("check.newer", version=new))
        if result.returncode == 0:
            return CheckResult(msg("check.up_to_date"), up_to_date=True)
        return CheckResult(msg("check.failed"))


class FedoraNvidia(DnfTools, DriverBackend):
    """Fedora with RPM Fusion's akmod-nvidia."""

    label_key = "method.fedora"
    packager_key = "packager.rpmfusion"

    def __init__(self, runner=run):
        """Use `runner` for commands; read Secure Boot from firmware."""
        super().__init__(runner)
        self.secure_boot = secure_boot_state

    @classmethod
    def matches(cls, os_info):
        """Return True on Fedora with dnf."""
        return "fedora" in os_info.ids and _has("dnf")

    def installed(self):
        """Return the installed akmod-nvidia package."""
        rows = self._rpm_installed(["akmod-nvidia"])
        return InstalledDriver(*rows[0]) if rows else InstalledDriver()

    def check_command(self):
        """Return the command that checks RPM Fusion for an update."""
        return ["dnf", "-q", "check-update", "akmod-nvidia"]

    def interpret_check(self, result, current):
        """Return the result of the dnf check."""
        if not current.is_installed:
            return CheckResult(msg("check.fedora.not_installed"))
        return self._dnf_check(result, current)

    def update_script(self, current):
        """Return the commands that update and build the driver.

        akmods --force builds the kernel module now. Restarting before
        that build finishes is the usual cause of a "broken" driver.
        """
        if not current.is_installed:
            return None
        return ("dnf upgrade -y --refresh 'akmod-nvidia*' "
                "'xorg-x11-drv-nvidia*' && akmods --force")

    def update_message(self, current):
        """Return the explanation shown before updating."""
        if self.secure_boot() == "enabled":
            return msg("confirm.nvidia.fedora_secure_boot")
        return msg("confirm.nvidia.fedora")


class MesaFedora(DnfTools, DriverBackend):
    """Mesa on Fedora."""

    kind = "mesa"
    label_key = "method.fedora_mesa"
    maker_key = "maker.mesa"
    packager_key = "packager.fedora"
    official_prefixes = ("fedora", "updates")

    @classmethod
    def matches(cls, os_info):
        """Return True on Fedora with dnf."""
        return "fedora" in os_info.ids and _has("dnf")

    def installed(self):
        """Return the installed Mesa packages."""
        rows = self._rpm_installed(list(MESA_RPM_PACKAGES))
        if not rows:
            return InstalledDriver()
        package, version = rows[0]
        return InstalledDriver(package, version,
                               packages=tuple(n for n, _ in rows))

    def check_command(self):
        """Return the command that checks for a newer Mesa."""
        return ["dnf", "-q", "check-update", MESA_RPM_PACKAGES[0]]

    def interpret_check(self, result, current):
        """Return the result of the dnf check."""
        if not current.is_installed:
            return CheckResult(msg("check.not_installed"))
        return self._dnf_check(result, current)

    def update_script(self, current):
        """Return the commands that upgrade the Mesa packages."""
        if not current.is_installed:
            return None
        names = " ".join(shlex.quote(p) for p in current.packages)
        return "dnf upgrade -y --refresh " + names

    def update_message(self, current):
        """Return the explanation shown before updating."""
        return msg("confirm.mesa.fedora")


# ------------------------------------------- Arch, CachyOS, EndeavourOS ---

class PacmanTools:
    """Shared pacman helpers for Arch-based distributions."""

    pacman_conf = "/etc/pacman.conf"
    reference = "nvidia-utils"

    def installed(self):
        """Return the installed reference package."""
        parts = self._run(["pacman", "-Q", self.reference]).stdout.split()
        if len(parts) == 2:
            return InstalledDriver(parts[0], parts[1])
        return InstalledDriver()

    def check_command(self):
        """Return `checkupdates` if pacman-contrib is installed."""
        return ["checkupdates"] if _has("checkupdates") else None

    def interpret_check(self, result, current):
        """Return the result of `checkupdates`, if it could run."""
        if not current.is_installed:
            return CheckResult(msg("check.arch.not_installed",
                                   package=self.reference))
        if self.check_command() is None:
            return CheckResult(msg("check.arch.no_tool"))
        for line in result.stdout.splitlines():
            if line.startswith(self.reference + " "):
                return CheckResult(msg("check.arch.update", line=line))
        return CheckResult(msg("check.up_to_date"), up_to_date=True)

    def update_script(self, current):
        """Return a full system upgrade, as Arch requires."""
        return "pacman -Syu --noconfirm" if current.is_installed else None

    def update_message(self, current):
        """Return the explanation shown before updating."""
        return msg("confirm.arch")

    def busy_key(self, log):
        """Return "busy.pacman" if another program is using pacman."""
        return "busy.pacman" if "unable to lock database" in log else None

    def package_source(self, package):
        """Return the repository and mirror pacman would use."""
        repo = parse_repo_field(
            self._run(["pacman", "-Si", package]).stdout)
        if not repo:
            return PackageSource(package, maker_key=self.maker_key,
                                 note=msg("source.not_found"))
        packager, official = _pacman_packager(repo)
        mirror = self._mirror(repo)
        note = None if official else msg("source.other_repo", repo=repo)
        return PackageSource(package, packager, mirror or repo,
                             repo if mirror else "", official, note,
                             self.maker_key)

    def _mirror(self, repo):
        """Return the first server pacman uses for `repo`, or ''."""
        target = parse_pacman_conf(read_text(self.pacman_conf)).get(repo)
        if not target:
            return ""
        server = target if "://" in target else first_server(
            read_text(target))
        return server.replace("$repo", repo).replace("$arch", "x86_64")


def _pacman_packager(repo):
    """Return (packager key, official?) for a pacman repository."""
    if repo in ARCH_REPOS:
        return "packager.arch", True
    if repo.startswith("cachyos"):
        return "packager.cachyos", True
    return "packager.distribution", False


class ArchNvidia(PacmanTools, DriverBackend):
    """Arch, CachyOS, EndeavourOS, Manjaro: full upgrades only."""

    label_key = "method.arch"

    @classmethod
    def matches(cls, os_info):
        """Return True on Arch-based systems with pacman."""
        return "arch" in os_info.ids and _has("pacman")


class MesaArch(PacmanTools, DriverBackend):
    """Mesa on Arch, CachyOS, EndeavourOS and Manjaro."""

    kind = "mesa"
    label_key = "method.arch"
    maker_key = "maker.mesa"
    reference = "mesa"

    @classmethod
    def matches(cls, os_info):
        """Return True on Arch-based systems with pacman."""
        return "arch" in os_info.ids and _has("pacman")


NVIDIA_BACKENDS = (UbuntuNvidia, DebianNvidia, FedoraNvidia, ArchNvidia)
MESA_BACKENDS = (MesaApt, MesaFedora, MesaArch)


def pick_backends(os_info, runner=run):
    """Return {"nvidia": backend, "mesa": backend} for this system."""
    chosen = {}
    for kind, options in (("nvidia", NVIDIA_BACKENDS),
                          ("mesa", MESA_BACKENDS)):
        match = next((b for b in options if b.matches(os_info)), None)
        if match is None:
            chosen[kind] = UnsupportedBackend(runner, kind)
        else:
            chosen[kind] = match(runner)
    return chosen
