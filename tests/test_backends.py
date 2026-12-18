"""Tests for the driver backends on each distribution."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gpu_dashboard.models import driver_backends as db
from gpu_dashboard.models.system import (
    CommandResult, OsInfo, parse_os_release,
)
from tests.fixtures import (
    APT_POLICY, APT_POLICY_PPA, PACMAN_CONF, UBUNTU_DRIVERS, FakeRunner,
    ok,
)

RELEASES = {
    "kubuntu": 'ID=ubuntu\nID_LIKE=debian\nPRETTY_NAME="Kubuntu 26.04"',
    "mint": 'ID=linuxmint\nID_LIKE="ubuntu debian"\n'
            'PRETTY_NAME="Linux Mint 23"',
    "cachyos": 'ID=cachyos\nID_LIKE=arch\nPRETTY_NAME="CachyOS"',
    "fedora": 'ID=fedora\nPRETTY_NAME="Fedora Linux 45"',
}


def os_info(name):
    """Describe one of the sample distributions.

    Arguments:
    name -- a key of RELEASES, e.g. "mint"

    Returns:
    Its OsInfo.
    """
    return OsInfo.from_release(parse_os_release(RELEASES[name]))


class DistributionTests(unittest.TestCase):
    """Choosing the right backend for each distribution."""

    def test_each_distribution_gets_its_backends(self):
        """Kubuntu, Mint, CachyOS and Fedora each get the right pair."""
        expected = {
            "kubuntu": (db.UbuntuNvidia, db.MesaApt),
            "mint": (db.UbuntuNvidia, db.MesaApt),
            "cachyos": (db.ArchNvidia, db.MesaArch),
            "fedora": (db.FedoraNvidia, db.MesaFedora),
        }
        with mock.patch.object(db, "_has", return_value=True):
            for name, (nvidia, mesa) in expected.items():
                chosen = db.pick_backends(os_info(name), FakeRunner({}))
                self.assertIsInstance(chosen["nvidia"], nvidia, name)
                self.assertIsInstance(chosen["mesa"], mesa, name)

    def test_fallback_when_nothing_fits(self):
        """An unknown system gets backends that can't update."""
        unknown = OsInfo("Unknown", frozenset({"plan9"}))
        chosen = db.pick_backends(unknown, FakeRunner({}))
        self.assertFalse(chosen["nvidia"].can_update)
        self.assertEqual(chosen["mesa"].kind, "mesa")


class UbuntuTests(unittest.TestCase):
    """Ubuntu, Kubuntu and Linux Mint (ubuntu-drivers)."""

    def setUp(self):
        """Use a backend that runs nothing."""
        self.backend = db.UbuntuNvidia(FakeRunner({}))

    def test_recommends_switching_branch(self):
        """A different recommended branch is offered."""
        current = db.InstalledDriver("nvidia-driver-570-open", "570.1",
                                     "570.1")
        check = self.backend.interpret_check(ok(UBUNTU_DRIVERS), current)
        self.assertEqual(check.recommended, "nvidia-driver-620-open")
        self.assertEqual(check.message.key, "check.ubuntu.switch")
        self.assertFalse(check.up_to_date)

    def test_up_to_date(self):
        """The recommended, newest driver counts as up to date."""
        current = db.InstalledDriver("nvidia-driver-620-open", "620.73",
                                     "620.73")
        check = self.backend.interpret_check(ok(UBUNTU_DRIVERS), current)
        self.assertTrue(check.up_to_date)

    def test_official_archive_and_mint_mirror(self):
        """Ubuntu's and Linux Mint's servers count as official."""
        for host, packager in (("za.archive.ubuntu.com", "packager.ubuntu"),
                               ("packages.linuxmint.com", "packager.mint")):
            policy = APT_POLICY.replace("za.archive.ubuntu.com", host)
            backend = db.UbuntuNvidia(FakeRunner({("apt-cache",):
                                                  ok(policy)}))
            source = backend.package_source("nvidia-driver-620-open")
            self.assertTrue(source.official)
            self.assertEqual(source.packager_key, packager)

    def test_ppa_is_flagged(self):
        """A PPA is named and warned about."""
        backend = db.UbuntuNvidia(FakeRunner({("apt-cache",):
                                              ok(APT_POLICY_PPA)}))
        source = backend.package_source("nvidia-driver-630-open")
        self.assertFalse(source.official)
        self.assertEqual(source.note.key, "source.ppa")

    def test_apt_lock(self):
        """A held apt lock is recognised."""
        self.assertEqual(self.backend.busy_key("E: Could not get lock"),
                         "busy.apt")


class MesaTests(unittest.TestCase):
    """Mesa for AMD and Intel graphics."""

    def test_apt_upgrades_only_installed_packages(self):
        """Only the installed Mesa packages are upgraded."""
        rows = ("mesa-libgallium\tinstall ok installed\t25.2.1\n"
                "mesa-vulkan-drivers\tinstall ok installed\t25.2.1\n")
        runner = FakeRunner({("dpkg-query",): ok(rows),
                             ("apt-cache",): ok("  Candidate: 25.2.3")})
        backend = db.MesaApt(runner)
        current = backend.installed()
        self.assertTrue(current.newer_available)
        script = backend.update_script(current)
        self.assertIn("mesa-libgallium mesa-vulkan-drivers", script)
        self.assertNotIn("libgl1-mesa-dri", script)

    def test_mesa_source_says_mesa_made_it(self):
        """Mesa is credited to the Mesa project, not NVIDIA."""
        backend = db.MesaApt(FakeRunner({("apt-cache",): ok(APT_POLICY)}))
        self.assertEqual(backend.package_source("mesa").maker_key,
                         "maker.mesa")


class ArchTests(unittest.TestCase):
    """Arch and CachyOS (pacman)."""

    def test_cachyos_repository_and_mirror(self):
        """A CachyOS repository is official and its mirror is found."""
        with tempfile.TemporaryDirectory() as folder:
            mirrors = Path(folder) / "cachyos-v3-mirrorlist"
            mirrors.write_text("#Server = https://old/$repo\n"
                               "Server = https://cdn77.cachyos.org/repo/"
                               "$arch_v3/$repo\n")
            conf = Path(folder) / "pacman.conf"
            conf.write_text(PACMAN_CONF.format(mirrors=mirrors))
            backend = db.ArchNvidia(FakeRunner({("pacman",): ok(
                "Repository      : cachyos-v3\nName : nvidia-utils\n")}))
            backend.pacman_conf = str(conf)
            source = backend.package_source("nvidia-utils")
        self.assertTrue(source.official)
        self.assertEqual(source.packager_key, "packager.cachyos")
        self.assertEqual(source.location,
                         "https://cdn77.cachyos.org/repo/x86_64_v3/"
                         "cachyos-v3")

    def test_full_upgrade_only(self):
        """Arch-based systems update with a full system upgrade."""
        current = db.InstalledDriver("nvidia-utils", "620.73-1")
        script = db.ArchNvidia(FakeRunner({})).update_script(current)
        self.assertEqual(script, "pacman -Syu --noconfirm")


class FedoraTests(unittest.TestCase):
    """Fedora with RPM Fusion."""

    def test_builds_module_and_warns_about_secure_boot(self):
        """The update builds the module and warns about Secure Boot."""
        backend = db.FedoraNvidia(FakeRunner({}))
        backend.secure_boot = lambda: "enabled"
        current = db.InstalledDriver("akmod-nvidia", "620.73-1")
        self.assertIn("akmods --force", backend.update_script(current))
        self.assertEqual(backend.update_message(current).key,
                         "confirm.nvidia.fedora_secure_boot")

    def test_dnf_check(self):
        """dnf's "updates found" code gives the new version."""
        backend = db.FedoraNvidia(FakeRunner({}))
        current = db.InstalledDriver("akmod-nvidia", "620.73-1")
        result = CommandResult(100, "akmod-nvidia.x86_64  3:630.1-1  "
                                    "rpmfusion-nonfree-updates")
        check = backend.interpret_check(result, current)
        self.assertEqual(check.message.params(), {"version": "3:630.1-1"})


if __name__ == "__main__":
    unittest.main()
