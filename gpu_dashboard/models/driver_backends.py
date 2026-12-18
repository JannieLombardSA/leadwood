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

# Text apt prints when another program (often the software centre's
# automatic updates) is already installing something.
APT_LOCK_TEXT = ("Could not get lock", "Unable to acquire the dpkg")
# Servers that belong to a distribution's own archive, and who packs it.
# Anything else (a PPA, an unknown mirror) is flagged on the Driver page.
OFFICIAL_APT_HOSTS = (
    ("archive.ubuntu.com", "packager.ubuntu"),
    ("security.ubuntu.com", "packager.ubuntu"),
    ("ports.ubuntu.com", "packager.ubuntu"),
    ("linuxmint.com", "packager.mint"),
    ("debian.org", "packager.debian"),
)
# Arch Linux's own repositories; CachyOS repositories are checked by name.
ARCH_REPOS = frozenset({"core", "extra", "multilib"})
# The Mesa packages a desktop normally has on apt systems. Only the ones
# actually installed are upgraded; the first one found is shown as "the"
# Mesa version.
MESA_APT_PACKAGES = (
    "mesa-libgallium", "libgl1-mesa-dri", "mesa-vulkan-drivers",
    "libglx-mesa0", "libegl-mesa0", "mesa-va-drivers",
)
MESA_RPM_PACKAGES = ("mesa-dri-drivers", "mesa-vulkan-drivers")
# `dnf check-update` exits with 100 (not 0) when updates are available.
DNF_UPDATES_FOUND = 100


# --------------------------------------------------------------- types ---

@dataclass(frozen=True)
class Message:
    """A words key plus the values to fill into it.

    Models never hold sentences; the View looks the key up in the words
    file. The values are kept as a tuple of pairs (not a dict) so that
    a Message stays frozen and can be compared in tests.
    """

    key: str
    values: tuple = ()

    def params(self):
        """Return the values to fill into the words.

        Returns:
        A dict of {name: value}, ready for Words.t(key, **values).
        """
        return dict(self.values)


def msg(key, **values):
    """Make a Message.

    Arguments:
    key -- the words key, e.g. "check.newer"
    **values -- the parts to fill into the words, e.g. version="580"

    Returns:
    The Message.
    """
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
        """Tell whether the driver package is installed.

        Returns:
        True when a package name was found.
        """
        return bool(self.package)

    @property
    def newer_available(self):
        """Tell whether the package list offers a newer version.

        Returns:
        True when both versions are known and they differ. Package
        managers only ever offer the same or a newer version, so
        "different" means "newer".
        """
        return bool(self.version and self.available_version
                    and self.available_version != self.version)


@dataclass(frozen=True)
class CheckResult:
    """The outcome of checking for a driver update."""

    message: Message
    recommended: str = ""        # package the distribution recommends
    up_to_date: bool = False     # True disables the Update button


@dataclass(frozen=True)
class PackageSource:
    """Where a driver package comes from, as shown on the Driver page."""

    package: str
    packager_key: str = ""
    location: str = ""          # server address or repository name
    section: str = ""           # e.g. "resolute-updates/restricted"
    official: bool = None       # None: couldn't tell
    note: Message = None        # a warning or explanation, if any
    maker_key: str = "maker.nvidia"


# ------------------------------------------------------------- parsers ---
# Each parser turns one command's text output into plain values. They
# are separate functions so the tests can feed them recorded output.

def parse_apt_candidate(text):
    """Find the version apt would install.

    Arguments:
    text -- the output of `apt-cache policy <package>`

    Returns:
    The candidate version, or '' when there is none.
    """
    # "  Candidate: 580.95.05-0ubuntu1" -> "580.95.05-0ubuntu1"
    match = re.search(r"Candidate:\s*(\S+)", text)
    if match and match.group(1) != "(none)":
        return match.group(1)
    return ""


def parse_apt_sources(text):
    """Find the servers that offer the candidate version.

    `apt-cache policy` prints a "Version table": a line per version,
    each followed by the sources that offer it. Only the sources under
    the candidate version matter, because that is what will download.

    Arguments:
    text -- the output of `apt-cache policy <package>`

    Returns:
    A list of (url, section) pairs, e.g.
    [("http://za.archive.ubuntu.com/ubuntu", "resolute-updates/main")].
    """
    candidate = parse_apt_candidate(text)
    found, current, in_table = [], None, False
    for line in text.splitlines():
        in_table = in_table or "Version table:" in line
        # A version line: " *** 620.73.04-0ubuntu1 500" (*** = installed)
        version = re.match(r"^\s*(?:\*\*\*\s+)?(\S+)\s+-?\d+\s*$", line)
        # A source line: "   500 http://archive... resolute/main ..."
        source = re.match(r"^\s+-?\d+\s+(\S+://\S+)\s+(\S+)", line)
        if in_table and version:
            current = version.group(1)
        elif in_table and source and current == candidate:
            found.append((source.group(1), source.group(2)))
    return found


def parse_ubuntu_drivers(text):
    """Find the driver package Ubuntu recommends for this card.

    Arguments:
    text -- the output of `ubuntu-drivers devices`

    Returns:
    The recommended package name, or '' if none is recommended.
    """
    for line in text.splitlines():
        # "driver   : nvidia-driver-580-open - distro non-free recommended"
        match = re.match(r"\s*driver\s*:\s*(\S+).*\brecommended\b", line)
        if match:
            return match.group(1)
    return ""


def parse_dnf_check_update(text, package):
    """Find the new version of one package in dnf's update list.

    Arguments:
    text -- the output of `dnf check-update`
    package -- the package name to look for

    Returns:
    The new version, or '' if `package` is not in the list.
    """
    for line in text.splitlines():
        parts = line.split()
        # Lines read "akmod-nvidia.x86_64  3:580.95-1.fc43  rpmfusion";
        # the part before the first dot is the package name.
        if len(parts) >= 2 and parts[0].split(".")[0] == package:
            return parts[1]
    return ""


def parse_repo_field(text):
    """Find the repository a package comes from.

    Arguments:
    text -- the output of `dnf info` or `pacman -Si`

    Returns:
    The repository name, or '' if the output has none.
    """
    # dnf writes "From repository : x" or "Repository : x" (older dnf
    # "From repo : x"); pacman writes "Repository : x". Take the word
    # after the colon on whichever of these lines is present.
    match = re.search(
        r"^(?:From repository|From repo|Repository|Repo)\s*:\s*(\S+)",
        text, re.MULTILINE)
    return match.group(1) if match else ""


def parse_pacman_conf(text):
    """Read which server each pacman repository downloads from.

    Arguments:
    text -- the contents of /etc/pacman.conf

    Returns:
    A dict of {repository: server address or mirror-list file path}.
    Only the first Server or Include line of each repository is kept,
    because that is the one pacman tries first.
    """
    repos, current = {}, None
    for raw in text.splitlines():
        line = raw.strip()
        # "[core]" starts a repository's section
        header = re.match(r"^\[(.+)\]$", line)
        # "Server = https://..." or "Include = /etc/pacman.d/mirrorlist"
        entry = re.match(r"^(Server|Include)\s*=\s*(\S+)", line)
        if header:
            current = header.group(1)
        elif entry and current and current != "options":
            repos.setdefault(current, entry.group(2))
    return repos


def first_server(text):
    """Find the first server in a pacman mirror list.

    Arguments:
    text -- the contents of a mirror-list file

    Returns:
    The first active server address, or '' if there is none.
    """
    for line in text.splitlines():
        # "Server = https://mirror.example/$repo/os/$arch"; lines that
        # start with # are switched off, so they don't match.
        match = re.match(r"^\s*Server\s*=\s*(\S+)", line)
        if match:
            return match.group(1)
    return ""


# ---------------------------------------------------------------- base ---

class DriverBackend:
    """What every backend can answer. Subclasses fill in the parts.

    The defaults describe a backend that can't do anything; each
    distribution's backend overrides only what it supports.
    """

    kind = "nvidia"
    label_key = "method.unsupported"
    maker_key = "maker.nvidia"
    packager_key = ""
    can_update = True

    def __init__(self, runner=run):
        """Set up the backend.

        Arguments:
        runner -- runs a command and returns a CommandResult; the tests
                  pass a fake one with recorded output
        """
        self._run = runner

    @classmethod
    def matches(cls, os_info):
        """Tell whether this backend fits the running distribution.

        Arguments:
        os_info -- the OsInfo of this computer

        Returns:
        True if this backend should be used.
        """
        return False

    def installed(self):
        """Find the installed driver.

        Returns:
        An InstalledDriver (empty when nothing is installed).
        """
        return InstalledDriver()

    def check_command(self):
        """Give the command that checks for updates without root.

        Returns:
        The command as a list, or None if this backend has none.
        """
        return None

    def interpret_check(self, result, current):
        """Work out what the update check found.

        Arguments:
        result -- the CommandResult of check_command()
        current -- the InstalledDriver

        Returns:
        A CheckResult.
        """
        if not current.is_installed:
            return CheckResult(msg("check.not_installed"))
        if current.newer_available:
            return CheckResult(msg("check.newer",
                                   version=current.available_version))
        return CheckResult(msg("check.up_to_date"), up_to_date=True)

    def update_script(self, current):
        """Give the shell commands that update the driver, run as root.

        Arguments:
        current -- the InstalledDriver

        Returns:
        One shell command line, or None if there's nothing to run.
        """
        return None

    def update_message(self, current):
        """Explain what an update will do, for the confirmation box.

        Arguments:
        current -- the InstalledDriver

        Returns:
        A Message.
        """
        return msg("confirm.generic")

    def busy_key(self, log):
        """Recognise "another program is installing" in an update log.

        Arguments:
        log -- everything the update command printed

        Returns:
        A words key explaining it, or None if that wasn't the problem.
        """
        return None

    def target_package(self, current, recommended=""):
        """Name the package an update would download.

        Arguments:
        current -- the InstalledDriver
        recommended -- the package the distribution recommends, if any

        Returns:
        The package name.
        """
        return current.package

    def package_source(self, package):
        """Find where `package` would be downloaded from.

        Arguments:
        package -- the package name

        Returns:
        A PackageSource; this base version knows only the makers.
        """
        return PackageSource(package, self.packager_key,
                             maker_key=self.maker_key)


class UnsupportedBackend(DriverBackend):
    """Used when no backend fits: figures only, no updates."""

    can_update = False

    def __init__(self, runner=run, kind="nvidia"):
        """Stand in for a driver this distribution isn't supported for.

        Arguments:
        runner -- runs commands (see DriverBackend)
        kind -- "nvidia" or "mesa"
        """
        super().__init__(runner)
        self.kind = kind
        self.maker_key = "maker.nvidia" if kind == "nvidia" else "maker.mesa"

    def interpret_check(self, result, current):
        """Say that updates aren't supported here.

        Arguments:
        result -- not used; there is no check command
        current -- not used

        Returns:
        The "not supported here" CheckResult.
        """
        return CheckResult(msg("check.unsupported"))


# ----------------------------------------------- apt (Ubuntu, Mint, Debian)

class AptTools:
    """Shared apt helpers for Ubuntu, Linux Mint and Debian backends.

    A mix-in: backends inherit from this and from DriverBackend, so
    self._run and self.maker_key come from DriverBackend.
    """

    def _dpkg_installed(self, patterns):
        """List installed packages matching names or wildcards.

        Arguments:
        patterns -- package names, wildcards allowed ("nvidia-driver*")

        Returns:
        A list of (package, version) pairs. Packages that were removed
        but left their settings behind are skipped.
        """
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
        """Find the newest version of a package in apt's list.

        Arguments:
        package -- the package name

        Returns:
        The version, or '' if apt doesn't offer it.
        """
        policy = self._run(["apt-cache", "policy", package]).stdout
        return parse_apt_candidate(policy)

    def busy_key(self, log):
        """Recognise apt's "lock held by another program" error.

        Arguments:
        log -- everything the update command printed

        Returns:
        "busy.apt", or None if the lock wasn't the problem.
        """
        return "busy.apt" if any(t in log for t in APT_LOCK_TEXT) else None

    def package_source(self, package):
        """Find which apt server would supply a package, and judge it.

        Arguments:
        package -- the package name

        Returns:
        A PackageSource. It is "official" when the server belongs to
        the distribution's own archive; a Launchpad PPA or an unknown
        server is marked unofficial with a note saying why.
        """
        policy = self._run(["apt-cache", "policy", package]).stdout
        sources = parse_apt_sources(policy) if package else []
        if not sources:
            return PackageSource(package, maker_key=self.maker_key,
                                 note=msg("source.not_found"))
        url, section = sources[0]
        # Keep only the host name: "http://za.archive.ubuntu.com/ubuntu"
        # -> "za.archive.ubuntu.com"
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
    """Find who runs an apt server, if it is an official archive.

    Arguments:
    host -- the server's host name, e.g. "za.archive.ubuntu.com"

    Returns:
    The packager's words key, or '' for an unofficial server. Country
    mirrors count as official because they are subdomains of the
    archive ("za." + "archive.ubuntu.com").
    """
    for official, key in OFFICIAL_APT_HOSTS:
        if host == official or host.endswith("." + official):
            return key
    return ""


def _has(program):
    """Tell whether a program is installed.

    Arguments:
    program -- the command name, e.g. "ubuntu-drivers"

    Returns:
    True if it is on the PATH.
    """
    return shutil.which(program) is not None


class UbuntuNvidia(AptTools, DriverBackend):
    """Ubuntu, Kubuntu, Linux Mint, Pop!_OS, Zorin: ubuntu-drivers.

    ubuntu-drivers picks the right driver series for the card and
    installs Ubuntu's pre-signed modules, which work with Secure Boot.
    """

    label_key = "method.ubuntu"
    packager_key = "packager.ubuntu"

    @classmethod
    def matches(cls, os_info):
        """Tell whether this is the Ubuntu family with ubuntu-drivers.

        Arguments:
        os_info -- the OsInfo of this computer

        Returns:
        True on Ubuntu and its derivatives (Mint lists "ubuntu" too).
        """
        return "ubuntu" in os_info.ids and _has("ubuntu-drivers")

    def installed(self):
        """Find the installed nvidia-driver-NNN package.

        Returns:
        An InstalledDriver, with the newest version apt offers for it.
        """
        # Only the metapackages "nvidia-driver-580" and
        # "nvidia-driver-580-open", not helpers like
        # "nvidia-driver-assistant".
        rows = [r for r in self._dpkg_installed(["nvidia-driver*"])
                if re.fullmatch(r"nvidia-driver-\d+.*", r[0])]
        if not rows:
            return InstalledDriver()
        package, version = rows[0]
        return InstalledDriver(package, version, self._candidate(package))

    def check_command(self):
        """Give the command that lists the drivers for this card.

        Returns:
        ["ubuntu-drivers", "devices"]
        """
        return ["ubuntu-drivers", "devices"]

    def interpret_check(self, result, current):
        """Compare the installed driver with Ubuntu's recommendation.

        Arguments:
        result -- the CommandResult of `ubuntu-drivers devices`
        current -- the InstalledDriver

        Returns:
        A CheckResult. Up to date only when the recommended package is
        the installed one and apt offers no newer version of it.
        """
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
        """Give the commands that install the recommended driver.

        Arguments:
        current -- not used; ubuntu-drivers decides the package itself

        Returns:
        The shell command line.
        """
        return "apt-get update && ubuntu-drivers install"

    def update_message(self, current):
        """Explain what the update will do.

        Arguments:
        current -- not used

        Returns:
        A Message.
        """
        return msg("confirm.nvidia.ubuntu")

    def target_package(self, current, recommended=""):
        """Name the package ubuntu-drivers would install.

        Arguments:
        current -- the InstalledDriver
        recommended -- Ubuntu's recommended package, if known

        Returns:
        The recommended package, or the installed one.
        """
        return recommended or current.package


class DebianNvidia(AptTools, DriverBackend):
    """Debian and LMDE: the nvidia-driver package from non-free."""

    label_key = "method.debian"
    packager_key = "packager.debian"

    @classmethod
    def matches(cls, os_info):
        """Tell whether this is an apt system without ubuntu-drivers.

        Arguments:
        os_info -- the OsInfo of this computer

        Returns:
        True on Debian and LMDE. Listed after UbuntuNvidia, so Ubuntu
        systems that have ubuntu-drivers never get here.
        """
        return bool({"debian", "ubuntu"} & os_info.ids) and _has("apt-get")

    def installed(self):
        """Find the installed nvidia-driver package.

        Returns:
        An InstalledDriver, with the newest version apt offers for it.
        """
        # Debian calls it "nvidia-driver"; some versions add a series
        # number ("nvidia-driver-535").
        rows = [r for r in self._dpkg_installed(["nvidia-driver*"])
                if re.fullmatch(r"nvidia-driver(-\d+.*)?", r[0])]
        if not rows:
            return InstalledDriver()
        package, version = rows[0]
        return InstalledDriver(package, version, self._candidate(package))

    def update_script(self, current):
        """Give the commands that upgrade the installed driver.

        Arguments:
        current -- the InstalledDriver

        Returns:
        The shell command line, or None if no driver is installed
        (Debian needs the non-free section set up first; the app
        doesn't change system sources).
        """
        if not current.is_installed:
            return None
        return ("apt-get update && apt-get install --only-upgrade -y "
                + shlex.quote(current.package))

    def update_message(self, current):
        """Explain what the update will do.

        Arguments:
        current -- the InstalledDriver

        Returns:
        A Message naming the package.
        """
        return msg("confirm.nvidia.debian", package=current.package)


class MesaApt(AptTools, DriverBackend):
    """Mesa on Ubuntu, Linux Mint and Debian."""

    kind = "mesa"
    label_key = "method.apt"
    maker_key = "maker.mesa"
    packager_key = "packager.distribution"

    @classmethod
    def matches(cls, os_info):
        """Tell whether this is an apt-based system.

        Arguments:
        os_info -- the OsInfo of this computer

        Returns:
        True on Ubuntu, Mint, Debian and their derivatives.
        """
        return bool({"debian", "ubuntu"} & os_info.ids) and _has("apt-get")

    def installed(self):
        """Find the installed Mesa packages.

        Returns:
        An InstalledDriver whose package and version are those of the
        first package in MESA_APT_PACKAGES that is installed, and whose
        `packages` lists every installed one (all are upgraded).
        """
        rows = self._dpkg_installed(list(MESA_APT_PACKAGES))
        if not rows:
            return InstalledDriver()
        names = [name for name, _ in rows]
        reference = next(p for p in MESA_APT_PACKAGES if p in names)
        version = dict(rows)[reference]
        return InstalledDriver(reference, version,
                               self._candidate(reference), tuple(names))

    def update_script(self, current):
        """Give the commands that upgrade the installed Mesa packages.

        Arguments:
        current -- the InstalledDriver

        Returns:
        The shell command line, or None if Mesa isn't installed.
        --only-upgrade means nothing new is added.
        """
        if not current.is_installed:
            return None
        names = " ".join(shlex.quote(p) for p in current.packages)
        return ("apt-get update && apt-get install --only-upgrade -y "
                + names)

    def update_message(self, current):
        """Explain what the update will do.

        Arguments:
        current -- not used

        Returns:
        A Message.
        """
        return msg("confirm.mesa.apt")


# ------------------------------------------------------------- Fedora ---

class DnfTools:
    """Shared dnf helpers for the Fedora backends (a mix-in)."""

    # Repositories that count as official for this backend.
    official_prefixes = ("rpmfusion-nonfree",)

    def _rpm_installed(self, packages):
        """List the installed versions of some packages.

        Arguments:
        packages -- package names

        Returns:
        A list of (package, version-release) pairs. rpm prints
        "package X is not installed" for missing ones; those lines
        have no tab, so they are skipped.
        """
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
        """Recognise "another program is using dnf" in an update log.

        Arguments:
        log -- everything the update command printed

        Returns:
        "busy.dnf", or None if that wasn't the problem.
        """
        locked = "Waiting for process" in log or "is locked" in log
        return "busy.dnf" if locked else None

    def package_source(self, package):
        """Find which repository dnf would download a package from.

        Arguments:
        package -- the package name

        Returns:
        A PackageSource; official when the repository name starts with
        one of this backend's official_prefixes.
        """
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
        """Work out what `dnf check-update` found.

        Arguments:
        result -- its CommandResult
        current -- the InstalledDriver

        Returns:
        A CheckResult. dnf exits 100 with updates, 0 without, and
        anything else is a failure (no network, broken repository).
        """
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
        """Set up the backend.

        Arguments:
        runner -- runs commands (see DriverBackend)
        """
        super().__init__(runner)
        # Kept as an attribute so the tests can pretend either way.
        self.secure_boot = secure_boot_state

    @classmethod
    def matches(cls, os_info):
        """Tell whether this is Fedora with dnf.

        Arguments:
        os_info -- the OsInfo of this computer

        Returns:
        True on Fedora.
        """
        return "fedora" in os_info.ids and _has("dnf")

    def installed(self):
        """Find the installed akmod-nvidia package.

        Returns:
        An InstalledDriver (empty when RPM Fusion's driver isn't
        installed).
        """
        rows = self._rpm_installed(["akmod-nvidia"])
        return InstalledDriver(*rows[0]) if rows else InstalledDriver()

    def check_command(self):
        """Give the command that asks RPM Fusion for an update.

        Returns:
        The dnf command as a list.
        """
        return ["dnf", "-q", "check-update", "akmod-nvidia"]

    def interpret_check(self, result, current):
        """Work out what the dnf check found.

        Arguments:
        result -- the CommandResult of check_command()
        current -- the InstalledDriver

        Returns:
        A CheckResult.
        """
        if not current.is_installed:
            return CheckResult(msg("check.fedora.not_installed"))
        return self._dnf_check(result, current)

    def update_script(self, current):
        """Give the commands that update and build the driver.

        akmods --force builds the kernel module now. Restarting before
        that build finishes is the usual cause of a "broken" driver.

        Arguments:
        current -- the InstalledDriver

        Returns:
        The shell command line, or None if the driver isn't installed.
        """
        if not current.is_installed:
            return None
        return ("dnf upgrade -y --refresh 'akmod-nvidia*' "
                "'xorg-x11-drv-nvidia*' && akmods --force")

    def update_message(self, current):
        """Explain what the update will do.

        With Secure Boot on, a self-built module only loads if its
        signing key is enrolled, so that case gets its own warning.

        Arguments:
        current -- not used

        Returns:
        A Message.
        """
        if self.secure_boot() == "enabled":
            return msg("confirm.nvidia.fedora_secure_boot")
        return msg("confirm.nvidia.fedora")


class MesaFedora(DnfTools, DriverBackend):
    """Mesa on Fedora."""

    kind = "mesa"
    label_key = "method.fedora_mesa"
    maker_key = "maker.mesa"
    packager_key = "packager.fedora"
    # Fedora's own repositories: "fedora" and "updates".
    official_prefixes = ("fedora", "updates")

    @classmethod
    def matches(cls, os_info):
        """Tell whether this is Fedora with dnf.

        Arguments:
        os_info -- the OsInfo of this computer

        Returns:
        True on Fedora.
        """
        return "fedora" in os_info.ids and _has("dnf")

    def installed(self):
        """Find the installed Mesa packages.

        Returns:
        An InstalledDriver for the first one found, listing all of
        them in `packages`.
        """
        rows = self._rpm_installed(list(MESA_RPM_PACKAGES))
        if not rows:
            return InstalledDriver()
        package, version = rows[0]
        return InstalledDriver(package, version,
                               packages=tuple(n for n, _ in rows))

    def check_command(self):
        """Give the command that checks for a newer Mesa.

        Returns:
        The dnf command as a list.
        """
        return ["dnf", "-q", "check-update", MESA_RPM_PACKAGES[0]]

    def interpret_check(self, result, current):
        """Work out what the dnf check found.

        Arguments:
        result -- the CommandResult of check_command()
        current -- the InstalledDriver

        Returns:
        A CheckResult.
        """
        if not current.is_installed:
            return CheckResult(msg("check.not_installed"))
        return self._dnf_check(result, current)

    def update_script(self, current):
        """Give the commands that upgrade the Mesa packages.

        Arguments:
        current -- the InstalledDriver

        Returns:
        The shell command line, or None if Mesa isn't installed.
        """
        if not current.is_installed:
            return None
        names = " ".join(shlex.quote(p) for p in current.packages)
        return "dnf upgrade -y --refresh " + names

    def update_message(self, current):
        """Explain what the update will do.

        Arguments:
        current -- not used

        Returns:
        A Message.
        """
        return msg("confirm.mesa.fedora")


# ------------------------------------------- Arch, CachyOS, EndeavourOS ---

class PacmanTools:
    """Shared pacman helpers for Arch-based distributions (a mix-in).

    Arch doesn't support updating one package on its own ("partial
    upgrades" can break the system), so an update is always a full
    system upgrade.
    """

    pacman_conf = "/etc/pacman.conf"
    # The package whose version is shown; MesaArch sets "mesa".
    reference = "nvidia-utils"

    def installed(self):
        """Find the installed reference package.

        Returns:
        An InstalledDriver, or an empty one if it isn't installed.
        """
        # `pacman -Q nvidia-utils` prints "nvidia-utils 580.95.05-1"
        parts = self._run(["pacman", "-Q", self.reference]).stdout.split()
        if len(parts) == 2:
            return InstalledDriver(parts[0], parts[1])
        return InstalledDriver()

    def check_command(self):
        """Give the update-check command, if it is installed.

        `checkupdates` (from pacman-contrib) checks a copy of the
        package database, so it needs no root and can't leave the
        system half-updated.

        Returns:
        ["checkupdates"], or None when pacman-contrib isn't installed.
        """
        return ["checkupdates"] if _has("checkupdates") else None

    def interpret_check(self, result, current):
        """Work out what `checkupdates` found.

        Arguments:
        result -- the CommandResult of check_command()
        current -- the InstalledDriver

        Returns:
        A CheckResult.
        """
        if not current.is_installed:
            return CheckResult(msg("check.arch.not_installed",
                                   package=self.reference))
        if self.check_command() is None:
            return CheckResult(msg("check.arch.no_tool"))
        # Each line reads "nvidia-utils 580.82-1 -> 580.95-1"
        for line in result.stdout.splitlines():
            if line.startswith(self.reference + " "):
                return CheckResult(msg("check.arch.update", line=line))
        return CheckResult(msg("check.up_to_date"), up_to_date=True)

    def update_script(self, current):
        """Give the full system upgrade Arch requires.

        Arguments:
        current -- the InstalledDriver

        Returns:
        The shell command line, or None if the package isn't installed.
        """
        return "pacman -Syu --noconfirm" if current.is_installed else None

    def update_message(self, current):
        """Explain what the update will do (everything is updated).

        Arguments:
        current -- not used

        Returns:
        A Message.
        """
        return msg("confirm.arch")

    def busy_key(self, log):
        """Recognise "another program is using pacman" in an update log.

        Arguments:
        log -- everything the update command printed

        Returns:
        "busy.pacman", or None if that wasn't the problem.
        """
        return "busy.pacman" if "unable to lock database" in log else None

    def package_source(self, package):
        """Find the repository and server pacman would download from.

        Arguments:
        package -- the package name

        Returns:
        A PackageSource. The location is the actual mirror address when
        it can be read from pacman's settings, otherwise the repository.
        """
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
        """Find the first server pacman uses for a repository.

        Arguments:
        repo -- the repository name, e.g. "extra"

        Returns:
        The server address with $repo and $arch filled in, or ''.
        """
        target = parse_pacman_conf(read_text(self.pacman_conf)).get(repo)
        if not target:
            return ""
        # pacman.conf names either a server directly or a mirror-list
        # file to read the server from.
        server = target if "://" in target else first_server(
            read_text(target))
        return server.replace("$repo", repo).replace("$arch", "x86_64")


def _pacman_packager(repo):
    """Judge a pacman repository.

    Arguments:
    repo -- the repository name

    Returns:
    (packager words key, True if it is an official repository).
    """
    if repo in ARCH_REPOS:
        return "packager.arch", True
    # CachyOS's own repositories: cachyos, cachyos-v3, cachyos-extra-v4 ...
    if repo.startswith("cachyos"):
        return "packager.cachyos", True
    return "packager.distribution", False


class ArchNvidia(PacmanTools, DriverBackend):
    """Arch, CachyOS, EndeavourOS, Manjaro: full upgrades only."""

    label_key = "method.arch"

    @classmethod
    def matches(cls, os_info):
        """Tell whether this is an Arch-based system with pacman.

        Arguments:
        os_info -- the OsInfo of this computer

        Returns:
        True on Arch and distributions that list "arch" in ID_LIKE.
        """
        return "arch" in os_info.ids and _has("pacman")


class MesaArch(PacmanTools, DriverBackend):
    """Mesa on Arch, CachyOS, EndeavourOS and Manjaro."""

    kind = "mesa"
    label_key = "method.arch"
    maker_key = "maker.mesa"
    reference = "mesa"

    @classmethod
    def matches(cls, os_info):
        """Tell whether this is an Arch-based system with pacman.

        Arguments:
        os_info -- the OsInfo of this computer

        Returns:
        True on Arch and its derivatives.
        """
        return "arch" in os_info.ids and _has("pacman")


# Tried in this order; the first that matches is used. The order
# matters where two could match (Ubuntu before Debian).
NVIDIA_BACKENDS = (UbuntuNvidia, DebianNvidia, FedoraNvidia, ArchNvidia)
MESA_BACKENDS = (MesaApt, MesaFedora, MesaArch)


def pick_backends(os_info, runner=run):
    """Choose the NVIDIA and Mesa backends for this computer.

    Arguments:
    os_info -- the OsInfo of this computer
    runner -- runs commands (see DriverBackend)

    Returns:
    A dict {"nvidia": backend, "mesa": backend}. When no backend fits,
    an UnsupportedBackend stands in, so the rest of the app never has
    to check for a missing one.
    """
    chosen = {}
    for kind, options in (("nvidia", NVIDIA_BACKENDS),
                          ("mesa", MESA_BACKENDS)):
        match = next((b for b in options if b.matches(os_info)), None)
        if match is None:
            chosen[kind] = UnsupportedBackend(runner, kind)
        else:
            chosen[kind] = match(runner)
    return chosen
