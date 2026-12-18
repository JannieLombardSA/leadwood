"""Tests for the Model layer (no Qt needed). Run with:  python3 -m unittest"""

import hashlib
import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path

from gpu_dashboard.models import app_update
from gpu_dashboard.models import driver_backends as db
from gpu_dashboard.models import gpu as g
from gpu_dashboard.models.system import CommandResult, OsInfo, parse_os_release

LSPCI = '''0000:01:00.0 "3D controller" "NVIDIA Corporation" "TU117M [GeForce GTX 1650 Mobile / Max-Q]" -ra1 "Lenovo" "Device 3ffc"
0000:01:00.1 "Audio device" "NVIDIA Corporation" "TU117 High Definition Audio Controller" -ra1 "" ""'''

HELP_QUERY = '''List of valid properties to query for the switch "--query-gpu=":

"pci.bus_id" or "gpu_bus_id"
"index"
"name" or "gpu_name"
"temperature.gpu"
"fan.speed"
"power.draw"
"power.draw.instant"
"pcie.link.gen.current"
"clocks_event_reasons.active"
"utilization.gpu"
'''

SMI_SUMMARY = """+-----------------------------------------------------------------------------------------+
| NVIDIA-SMI 595.71.05              Driver Version: 595.71.05      CUDA Version: 13.1     |
|=========================================================================================|
| Processes:                                                                              |
|  GPU   GI   CI              PID   Type   Process name                        GPU Memory |
|        ID   ID                                                               Usage      |
|=========================================================================================|
|    0   N/A  N/A            2187      G   /usr/lib/xorg/Xorg                        4MiB |
|    0   N/A  N/A           48211    C+G   ...steamapps/common/Game/game.exe       1180MiB |
+-----------------------------------------------------------------------------------------+"""

TEMPERATURE = """    Temperature
        GPU Current Temp                  : 46 C
        GPU Shutdown Temp                 : 102 C
        GPU Slowdown Temp                 : 97 C
        GPU Max Operating Temp            : 75 C
        GPU Target Temperature            : N/A"""

UBUNTU_DRIVERS = """model    : TU117M [GeForce GTX 1650 Mobile / Max-Q]
driver   : nvidia-driver-570-open - distro non-free
driver   : nvidia-driver-595-open - distro non-free recommended
driver   : xserver-xorg-video-nouveau - distro free builtin"""


class FakeRunner:
    """Pretends to be the system: returns canned output for each command."""

    def __init__(self, outputs):
        self.outputs = outputs

    def __call__(self, cmd, timeout=10):
        for prefix, result in self.outputs.items():
            if tuple(cmd[:len(prefix)]) == prefix:
                return result
        return CommandResult(127, "")


class GpuParserTests(unittest.TestCase):
    def test_lspci_keeps_only_display_devices(self):
        self.assertEqual(g.parse_lspci(LSPCI),
                         [("0000:01:00.0", "GeForce GTX 1650 Mobile / Max-Q")])

    def test_supported_fields_and_newest_alternative_wins(self):
        supported = g.parse_supported_fields(HELP_QUERY)
        self.assertIn("gpu_bus_id", supported)
        chosen = dict(g.choose_fields(supported))
        self.assertEqual(chosen["power"], "power.draw.instant")
        self.assertEqual(chosen["clock_reasons"], "clocks_event_reasons.active")
        self.assertNotIn("util_mem", chosen)      # not supported -> not requested

    def test_safe_fields_when_help_is_empty(self):
        chosen = dict(g.choose_fields(set()))
        self.assertEqual(chosen["slot"], "pci.bus_id")
        self.assertNotIn("compute_cap", chosen)

    def test_clock_reasons(self):
        self.assertEqual(g.decode_clock_reasons("0x0000000000000001"),
                         ("Idle – nothing needs the GPU right now",))
        self.assertEqual(len(g.decode_clock_reasons("0x24")), 2)
        self.assertEqual(g.decode_clock_reasons("[N/A]"), ())

    def test_summary_cuda_and_processes(self):
        cuda, procs = g.parse_smi_summary(SMI_SUMMARY)
        self.assertEqual(cuda, "13.1")
        self.assertEqual([(p.pid, p.kind, p.memory_mib) for p in procs[0]],
                         [(2187, "Graphics", 4), (48211, "Graphics + compute", 1180)])
        self.assertEqual(procs[0][0].name, "Xorg")

    def test_thresholds(self):
        t = g.parse_thresholds(TEMPERATURE)
        self.assertEqual((t.slowdown_c, t.shutdown_c, t.max_operating_c, t.target_c),
                         (97, 102, 75, None))


class GpuServiceTests(unittest.TestCase):
    def _service(self, query_out):
        runner = FakeRunner({
            ("lspci",): CommandResult(0, LSPCI),
            ("nvidia-smi", "--help-query-gpu"): CommandResult(0, HELP_QUERY),
            ("nvidia-smi", "-q"): CommandResult(0, TEMPERATURE),
            ("nvidia-smi",): CommandResult(0, SMI_SUMMARY),
        })
        original = runner.__call__

        def call(cmd, timeout=10):
            if cmd[0] == "nvidia-smi" and len(cmd) > 1 and cmd[1].startswith("--query-gpu"):
                return CommandResult(0, query_out)
            return original(cmd, timeout)
        return g.GpuService(call, pci_root="/nonexistent", module_version_file="/nonexistent")

    def test_live_read(self):
        # field order follows choose_fields(): slot, index, name, temp, fan, util_gpu, power, pcie_gen, reasons
        row = "00000000:01:00.0, 0, NVIDIA GeForce GTX 1650, 46, [N/A], 37, [N/A], 3, 0x0000000000000004"
        gpus = self._service(row).read(live=True)
        self.assertEqual(len(gpus), 1)
        gpu = gpus[0]
        self.assertTrue(gpu.live)
        self.assertEqual((gpu.temp, gpu.fan, gpu.util_gpu, gpu.power), (46, None, 37, None))
        self.assertEqual(gpu.cuda_version, "13.1")
        self.assertEqual(gpu.thresholds.slowdown_c, 97)
        self.assertEqual(len(gpu.processes), 2)
        self.assertEqual(gpu.clock_reasons, ("Power limit reached",))

    def test_live_off_never_calls_nvidia_smi(self):
        calls = []

        def runner(cmd, timeout=10):
            calls.append(cmd[0])
            return CommandResult(0, LSPCI if cmd[0] == "lspci" else "")

        gpus = g.GpuService(runner, pci_root="/nonexistent").read(live=False)
        self.assertNotIn("nvidia-smi", calls)
        self.assertFalse(gpus[0].live)


class BackendTests(unittest.TestCase):
    def test_os_release(self):
        info = OsInfo.from_release(parse_os_release(
            'NAME="Kubuntu"\nID=ubuntu\nID_LIKE=debian\nPRETTY_NAME="Kubuntu 26.04 LTS"'))
        self.assertEqual(info.ids, {"ubuntu", "debian"})
        self.assertEqual(info.name, "Kubuntu 26.04 LTS")

    def test_ubuntu_recommends_switch(self):
        backend = db.UbuntuBackend(FakeRunner({}))
        current = db.InstalledDriver("nvidia-driver-570-open", "570.1", "570.1")
        check = backend.interpret_check(CommandResult(0, UBUNTU_DRIVERS), current)
        self.assertEqual(check.recommended, "nvidia-driver-595-open")
        self.assertIn("now recommends", check.message)

    def test_ubuntu_up_to_date(self):
        backend = db.UbuntuBackend(FakeRunner({}))
        current = db.InstalledDriver("nvidia-driver-595-open", "595.1", "595.1")
        self.assertTrue(backend.interpret_check(CommandResult(0, UBUNTU_DRIVERS), current)
                        .message.startswith("You're up to date."))

    def test_apt_candidate(self):
        self.assertEqual(db.parse_apt_candidate("  Candidate: 595.71.05-0ubuntu1"), "595.71.05-0ubuntu1")
        self.assertEqual(db.parse_apt_candidate("  Candidate: (none)"), "")

    def test_dnf_check_update(self):
        text = "akmod-nvidia.x86_64   3:595.71.05-1.fc45   rpmfusion-nonfree-updates"
        self.assertEqual(db.parse_dnf_check_update(text, "akmod-nvidia"), "3:595.71.05-1.fc45")

    def test_no_driver_means_no_update_script(self):
        for cls in (db.DebianBackend, db.ArchBackend, db.UnsupportedBackend):
            self.assertIsNone(cls(FakeRunner({})).update_script(db.InstalledDriver()))

    def test_fedora_builds_module_and_warns_about_secure_boot(self):
        backend = db.FedoraBackend(FakeRunner({}), secure_boot=lambda: "enabled")
        current = db.InstalledDriver("akmod-nvidia", "595.71.05-1")
        self.assertIn("akmods --force", backend.update_script(current))
        self.assertIn("signing key", backend.update_description(current))

    def test_apt_lock_message(self):
        self.assertIsNotNone(db.UbuntuBackend(FakeRunner({})).busy_message(
            "E: Could not get lock /var/lib/dpkg/lock"))


# ------------------------------------------------------------- app updates ---

class _Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _make_release(tmp: Path, version: str, corrupt: bool = False):
    """Build a fake release tarball + checksums and an opener that serves them."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        data = f'__version__ = "{version}"\n'.encode()
        info = tarfile.TarInfo(f"gpu-dashboard-{version}/gpu_dashboard/__init__.py")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    tarball = buf.getvalue()
    name = f"gpu-dashboard-{version}.tar.gz"
    digest = hashlib.sha256(b"x" if corrupt else tarball).hexdigest()
    files = {"https://example/tar": tarball, "https://example/sums": f"{digest}  {name}\n".encode()}
    release = app_update.Release(version, "notes", "https://example/r", name,
                                 "https://example/tar", "https://example/sums")

    def opener(request, timeout=0):
        return _Response(files[request.full_url])
    return release, opener


class AppUpdateTests(unittest.TestCase):
    def test_versions(self):
        self.assertTrue(app_update.is_newer("v0.10.0", "0.9.9"))
        self.assertFalse(app_update.is_newer("0.2.0", "0.2.0"))
        self.assertTrue(app_update.is_newer("1.0", "0.9.12"))

    def test_parse_release_needs_both_files(self):
        data = {"tag_name": "v0.3.0", "html_url": "u", "body": "b", "assets": [
            {"name": "gpu-dashboard-0.3.0.tar.gz", "browser_download_url": "t"},
            {"name": "SHA256SUMS", "browser_download_url": "s"}]}
        self.assertEqual(app_update.parse_release(data).version, "0.3.0")
        data["assets"] = data["assets"][:1]
        self.assertIsNone(app_update.parse_release(json.loads(json.dumps(data))))

    def test_install_swaps_in_new_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "gpu_dashboard").mkdir()
            (tmp / "gpu_dashboard" / "__init__.py").write_text('__version__ = "0.2.0"\n')
            release, opener = _make_release(tmp, "0.3.0")
            app_update.install_release(release, tmp, "test", opener)
            self.assertIn("0.3.0", (tmp / "gpu_dashboard" / "__init__.py").read_text())
            self.assertFalse((tmp / "gpu_dashboard.old").exists())

    def test_damaged_download_changes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "gpu_dashboard").mkdir()
            (tmp / "gpu_dashboard" / "__init__.py").write_text('__version__ = "0.2.0"\n')
            release, opener = _make_release(tmp, "0.3.0", corrupt=True)
            with self.assertRaises(ValueError):
                app_update.install_release(release, tmp, "test", opener)
            self.assertIn("0.2.0", (tmp / "gpu_dashboard" / "__init__.py").read_text())

    def test_only_managed_installs_update_themselves(self):
        with tempfile.TemporaryDirectory() as tmp:
            pkg = Path(tmp) / "gpu_dashboard" / "__init__.py"
            pkg.parent.mkdir()
            pkg.write_text("")
            self.assertIsNone(app_update.managed_install_dir(str(pkg)))
            (Path(tmp) / app_update.INSTALL_MARKER).touch()
            self.assertEqual(app_update.managed_install_dir(str(pkg)), Path(tmp).resolve())


if __name__ == "__main__":
    unittest.main()


APT_POLICY = """nvidia-driver-595-open:
  Installed: (none)
  Candidate: 595.71.05-0ubuntu1
  Version table:
     595.71.05-0ubuntu1 500
        500 http://za.archive.ubuntu.com/ubuntu resolute-updates/restricted amd64 Packages
     595.58.03-0ubuntu1 500
        500 http://za.archive.ubuntu.com/ubuntu resolute/restricted amd64 Packages
"""

APT_POLICY_PPA = """nvidia-driver-610-open:
  Installed: 580.95.05-0ubuntu1
  Candidate: 610.43.03-0ubuntu0~gpu26.04.1
  Version table:
     610.43.03-0ubuntu0~gpu26.04.1 500
        500 https://ppa.launchpadcontent.net/graphics-drivers/ppa/ubuntu resolute/main amd64 Packages
 *** 580.95.05-0ubuntu1 100
        100 /var/lib/dpkg/status
"""


class DriverSourceTests(unittest.TestCase):
    def test_apt_source_of_candidate_version(self):
        self.assertEqual(db.parse_apt_sources(APT_POLICY),
                         [("http://za.archive.ubuntu.com/ubuntu", "resolute-updates/restricted")])

    def test_ubuntu_official_archive(self):
        backend = db.UbuntuBackend(FakeRunner({("apt-cache",): CommandResult(0, APT_POLICY)}))
        src = backend.package_source("nvidia-driver-595-open")
        self.assertTrue(src.official)
        self.assertEqual(src.packaged_by, "Ubuntu (Canonical)")
        self.assertEqual(src.made_by, "NVIDIA")
        self.assertIn("za.archive.ubuntu.com", src.where)

    def test_ppa_is_flagged(self):
        backend = db.UbuntuBackend(FakeRunner({("apt-cache",): CommandResult(0, APT_POLICY_PPA)}))
        src = backend.package_source("nvidia-driver-610-open")
        self.assertFalse(src.official)
        self.assertIn("PPA", src.note)

    def test_unknown_mirror_is_explained_not_blocked(self):
        text = APT_POLICY.replace("za.archive.ubuntu.com", "mirror.example.co.za")
        src = db.UbuntuBackend(FakeRunner({("apt-cache",): CommandResult(0, text)})).package_source("x")
        self.assertFalse(src.official)
        self.assertIn("mirror", src.note)

    def test_ubuntu_targets_the_recommended_package(self):
        backend = db.UbuntuBackend(FakeRunner({}))
        current = db.InstalledDriver("nvidia-driver-580-open", "1")
        self.assertEqual(backend.target_package(current, "nvidia-driver-595-open"), "nvidia-driver-595-open")

    def test_fedora_repo(self):
        runner = FakeRunner({("dnf",): CommandResult(0, "Name         : akmod-nvidia\nFrom repo    : rpmfusion-nonfree-updates\n")})
        src = db.FedoraBackend(runner, secure_boot=lambda: "disabled").package_source("akmod-nvidia")
        self.assertTrue(src.official)
        self.assertIn("rpmfusion", src.where)

    def test_arch_repo_and_mirror(self):
        with tempfile.NamedTemporaryFile("w", suffix="mirrorlist", delete=False) as f:
            f.write("## South Africa\n#Server = https://old/$repo/os/$arch\nServer = https://mirror.ac.za/archlinux/$repo/os/$arch\n")
        backend = db.ArchBackend(FakeRunner({("pacman",): CommandResult(0, "Repository      : extra\nName            : nvidia-utils\n")}))
        backend.mirrorlist = f.name
        src = backend.package_source("nvidia-utils")
        self.assertTrue(src.official)
        self.assertEqual(src.location, "https://mirror.ac.za/archlinux/extra/os/x86_64")
