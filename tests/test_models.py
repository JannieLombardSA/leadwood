"""Tests for the parsers and backends. Run with:  python3 -m unittest"""

import unittest

from gpu_dashboard.models import driver_backends as db
from gpu_dashboard.models.gpu import GpuService, parse_lspci, parse_nvidia_smi
from gpu_dashboard.models.system import CommandResult, OsInfo, parse_os_release

LSPCI = '''0000:00:02.0 "VGA compatible controller" "Intel Corporation" "CoffeeLake-H GT2 [UHD Graphics 630]" -r02 "Lenovo" "Device 3ffc"
0000:01:00.0 "3D controller" "NVIDIA Corporation" "TU117M [GeForce GTX 1650 Mobile / Max-Q]" -ra1 "Lenovo" "Device 3ffc"
0000:01:00.1 "Audio device" "NVIDIA Corporation" "TU117 High Definition Audio Controller" -ra1 "" ""'''

SMI = ("00000000:01:00.0, NVIDIA GeForce GTX 1650, 580.95.05, 90.17.3D.00.4E, 4096, 7, 46, "
       "0, [N/A], [N/A], 300, 405, P8")

UBUNTU_DRIVERS = """== /sys/devices/pci0000:00/0000:00:01.0/0000:01:00.0 ==
modalias : pci:v000010DEd00001F99sv000017AAsd00003FFCbc03sc02i00
vendor   : NVIDIA Corporation
model    : TU117M [GeForce GTX 1650 Mobile / Max-Q]
driver   : nvidia-driver-570-open - distro non-free
driver   : nvidia-driver-595-open - distro non-free recommended
driver   : xserver-xorg-video-nouveau - distro free builtin"""


class ParserTests(unittest.TestCase):
    def test_lspci_keeps_only_nvidia_display_devices(self):
        cards = parse_lspci(LSPCI)
        self.assertEqual(cards, [("0000:00:02.0", "UHD Graphics 630"),
                                 ("0000:01:00.0", "GeForce GTX 1650 Mobile / Max-Q")])

    def test_nvidia_smi_slot_and_missing_values(self):
        rows = parse_nvidia_smi(SMI)
        self.assertIn("0000:01:00.0", rows)
        self.assertEqual(rows["0000:01:00.0"]["power.draw"], "[N/A]")

    def test_ubuntu_drivers_recommended(self):
        self.assertEqual(db.parse_ubuntu_drivers(UBUNTU_DRIVERS), "nvidia-driver-595-open")

    def test_apt_candidate(self):
        text = "nvidia-driver-595-open:\n  Installed: 595.58.03-0ubuntu1\n  Candidate: 595.71.05-0ubuntu1"
        self.assertEqual(db.parse_apt_candidate(text), "595.71.05-0ubuntu1")
        self.assertEqual(db.parse_apt_candidate("  Candidate: (none)"), "")

    def test_dnf_check_update(self):
        text = "akmod-nvidia.x86_64   3:595.71.05-1.fc45   rpmfusion-nonfree-updates"
        self.assertEqual(db.parse_dnf_check_update(text, "akmod-nvidia"), "3:595.71.05-1.fc45")

    def test_os_release(self):
        info = OsInfo.from_release(parse_os_release(
            'NAME="Kubuntu"\nID=ubuntu\nID_LIKE=debian\nPRETTY_NAME="Kubuntu 26.04 LTS"'))
        self.assertEqual(info.ids, {"ubuntu", "debian"})
        self.assertEqual(info.name, "Kubuntu 26.04 LTS")


class FakeRunner:
    """Pretends to be the system: returns canned output for each command."""

    def __init__(self, outputs):
        self.outputs = outputs

    def __call__(self, cmd, timeout=10):
        for prefix, result in self.outputs.items():
            if cmd[:len(prefix)] == list(prefix):
                return result
        return CommandResult(127, "")


class GpuServiceTests(unittest.TestCase):
    def test_reads_live_figures_and_ignores_intel(self):
        runner = FakeRunner({("lspci",): CommandResult(0, LSPCI.replace(
                                 '0000:00:02.0 "VGA compatible controller" "Intel', 'x "Other" "Intel')),
                             ("nvidia-smi",): CommandResult(0, SMI)})
        gpus = GpuService(runner, pci_root="/nonexistent").read(live=True)
        self.assertEqual(len(gpus), 1)
        gpu = gpus[0]
        self.assertTrue(gpu.live)
        self.assertEqual(gpu.memory_total_mib, 4096)
        self.assertIsNone(gpu.power_w)
        self.assertEqual(gpu.pstate, "P8")

    def test_live_off_skips_nvidia_smi(self):
        calls = []

        def runner(cmd, timeout=10):
            calls.append(cmd[0])
            return CommandResult(0, LSPCI if cmd[0] == "lspci" else SMI)

        GpuService(runner, pci_root="/nonexistent").read(live=False)
        self.assertNotIn("nvidia-smi", calls)


class BackendTests(unittest.TestCase):
    def test_ubuntu_suggests_switching_branch(self):
        backend = db.UbuntuBackend(FakeRunner({}))
        current = db.InstalledDriver("nvidia-driver-570-open", "570.1", "570.1")
        check = backend.interpret_check(CommandResult(0, UBUNTU_DRIVERS), current)
        self.assertEqual(check.recommended, "nvidia-driver-595-open")
        self.assertIn("now recommends", check.message)

    def test_ubuntu_up_to_date(self):
        backend = db.UbuntuBackend(FakeRunner({}))
        current = db.InstalledDriver("nvidia-driver-595-open", "595.1", "595.1")
        check = backend.interpret_check(CommandResult(0, UBUNTU_DRIVERS), current)
        self.assertEqual(check.message, "You're up to date.")

    def test_debian_quotes_package_name(self):
        backend = db.DebianBackend(FakeRunner({}))
        script = backend.update_script(db.InstalledDriver("nvidia-driver", "1", "2"))
        self.assertTrue(script.endswith("apt-get install --only-upgrade -y nvidia-driver"))

    def test_backends_without_driver_refuse_to_update(self):
        for cls in (db.DebianBackend, db.ArchBackend, db.UnsupportedBackend):
            self.assertIsNone(cls(FakeRunner({})).update_script(db.InstalledDriver()))

    def test_fedora_waits_for_module_build(self):
        backend = db.FedoraBackend(FakeRunner({}), secure_boot=lambda: "enabled")
        current = db.InstalledDriver("akmod-nvidia", "595.71.05-1")
        self.assertIn("akmods --force", backend.update_script(current))
        self.assertIn("signing key", backend.update_description(current))

    def test_apt_lock_message(self):
        backend = db.UbuntuBackend(FakeRunner({}))
        self.assertIsNotNone(backend.busy_message("E: Could not get lock /var/lib/dpkg/lock"))


if __name__ == "__main__":
    unittest.main()
