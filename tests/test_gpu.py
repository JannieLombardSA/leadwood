"""Tests for finding cards and reading NVIDIA, AMD and Intel figures."""

import tempfile
import unittest
from pathlib import Path

from gpu_dashboard.models import gpu
from gpu_dashboard.models.vendors import nvidia
from tests.fixtures import (
    HELP_QUERY, LSPCI, SMI_SUMMARY, TEMPERATURE, FakeRunner, ok,
)

# Fields in the order chosen from HELP_QUERY: slot, index, name, temp,
# fan, util_gpu, power, pcie_gen, clock_reasons.
QUERY_ROW = ("00000000:01:00.0, 0, NVIDIA GeForce GTX 1650, 46, [N/A], "
             "37, [N/A], 3, 0x0000000000000004")


def write(root, relative, text):
    """Create a pretend /sys file.

    Arguments:
    root -- the pretend /sys folder
    relative -- the file's path inside it
    text -- what the file holds
    """
    path = Path(root) / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


class ListingTests(unittest.TestCase):
    """Finding the graphics cards."""

    def test_finds_all_three_makes_and_skips_audio(self):
        """Every display device is found; the HDMI audio isn't."""
        cards = gpu.parse_lspci(LSPCI)
        self.assertEqual([(c.vendor, c.name) for c in cards], [
            ("intel", "UHD Graphics 630"),
            ("nvidia", "GeForce GTX 1650 Mobile / Max-Q"),
            ("amd", "Radeon RX 6600")])

    def test_slots_are_in_kernel_form(self):
        """nvidia-smi's long slot form matches the kernel's."""
        self.assertEqual(gpu.normalise_slot("01:00.0"), "0000:01:00.0")


class NvidiaTests(unittest.TestCase):
    """Reading nvidia-smi."""

    def test_newest_supported_field_is_chosen(self):
        """Only supported fields are asked for, newest name first."""
        chosen = dict(nvidia.choose_fields(
            nvidia.parse_supported_fields(HELP_QUERY)))
        self.assertEqual(chosen["power"], "power.draw.instant")
        self.assertNotIn("util_mem", chosen)

    def test_safe_fields_for_old_drivers(self):
        """With no field list, only long-standing fields are used."""
        chosen = dict(nvidia.choose_fields(set()))
        self.assertNotIn("compute_cap", chosen)

    def test_clock_reasons_are_words_keys(self):
        """The reason mask becomes words keys."""
        self.assertEqual(nvidia.decode_clock_reasons("0x24"),
                         ("reason.power_cap", "reason.sw_thermal"))

    def test_summary_cuda_and_programs(self):
        """CUDA version and programs come from plain nvidia-smi."""
        cuda, programs = nvidia.parse_summary(SMI_SUMMARY)
        self.assertEqual(cuda, "13.2")
        self.assertEqual([(p.pid, p.name, p.memory_mib)
                          for p in programs[0]],
                         [(2187, "Xorg", 4), (48211, "arma3", 1180)])

    def test_temperature_limits(self):
        """Slowdown and shutdown temperatures are read."""
        limits = nvidia.parse_thresholds(TEMPERATURE)
        self.assertEqual((limits.slowdown_c, limits.shutdown_c),
                         (97, 102))

    def test_live_read(self):
        """A full live read gives typed figures and programs."""
        runner = FakeRunner({
            ("lspci",): ok(LSPCI.splitlines()[1]),
            ("nvidia-smi", "--help-query-gpu"): ok(HELP_QUERY),
            ("nvidia-smi", "--query-gpu"): ok(QUERY_ROW),
            ("nvidia-smi", "-q"): ok(TEMPERATURE),
            ("nvidia-smi",): ok(SMI_SUMMARY)})
        card = gpu.GpuService(runner, "/nonexistent").read(live=True)[0]
        self.assertEqual((card.temp, card.fan, card.power), (46, None, None))
        self.assertEqual((card.util_gpu, card.pcie_gen), (37, 3))
        self.assertEqual(card.clock_reasons, ("reason.power_cap",))
        self.assertEqual(card.cuda_version, "13.2")
        self.assertEqual(card.thresholds.slowdown_c, 97)
        self.assertEqual(len(card.processes), 2)

    def test_live_off_never_wakes_the_card(self):
        """With live figures off, nvidia-smi is never run."""
        runner = FakeRunner({("lspci",): ok(LSPCI.splitlines()[1])})
        gpu.GpuService(runner, "/nonexistent").read(live=False)
        self.assertFalse(any(c[0] == "nvidia-smi" for c in runner.calls))


class AmdTests(unittest.TestCase):
    """Reading amdgpu's files."""

    def test_amd_figures(self):
        """Temperatures, power, fan, clocks and memory are converted."""
        with tempfile.TemporaryDirectory() as root:
            device = "bus/pci/devices/0000:03:00.0/"
            hwmon = device + "hwmon/hwmon3/"
            for name, value in (
                    ("mem_info_vram_total", str(8 * 1024 ** 3)),
                    ("mem_info_vram_used", str(1024 ** 3)),
                    ("gpu_busy_percent", "42"),
                    ("pp_dpm_sclk", "0: 500Mhz\n1: 2589Mhz *"),
                    ("current_link_speed", "16.0 GT/s PCIe"),
                    ("current_link_width", "8")):
                write(root, device + name, value)
            for name, value in (
                    ("temp1_input", "51000"), ("temp1_label", "edge"),
                    ("temp2_input", "63000"), ("temp2_label", "junction"),
                    ("temp1_crit", "100000"),
                    ("power1_average", "45000000"),
                    ("power1_cap", "100000000"), ("pwm1", "102"),
                    ("fan1_input", "1200"), ("freq1_input", "2100000000")):
                write(root, hwmon + name, value)
            runner = FakeRunner({("lspci",): ok(LSPCI.splitlines()[3])})
            card = gpu.GpuService(runner, root).read(live=True)[0]
        self.assertEqual((card.temp, card.temp_hotspot), (51, 63))
        self.assertEqual((card.power, card.power_limit), (45.0, 100.0))
        self.assertEqual((card.fan, card.fan_rpm), (40, 1200))
        self.assertEqual((card.clk_gr, card.clk_gr_max), (2100, 2589))
        self.assertEqual((card.mem_total, card.mem_used), (8192, 1024))
        self.assertEqual((card.util_gpu, card.pcie_gen), (42, 4))
        self.assertEqual(card.thresholds.shutdown_c, 100)


class IntelTests(unittest.TestCase):
    """Reading i915 and xe files."""

    def test_integrated_intel(self):
        """Built-in Intel graphics: clocks, shared memory, reasons."""
        with tempfile.TemporaryDirectory() as root:
            card_dir = "bus/pci/devices/0000:00:02.0/drm/card1/"
            write(root, card_dir + "gt_act_freq_mhz", "350")
            write(root, card_dir + "gt_RP0_freq_mhz", "1150")
            runner = FakeRunner({("lspci",): ok(LSPCI.splitlines()[0])})
            card = gpu.GpuService(runner, root).read(live=True)[0]
        self.assertEqual((card.clk_gr, card.clk_gr_max), (350, 1150))
        self.assertTrue(card.shared_memory)
        self.assertEqual(card.reason("util"), "tile.load.intel")

    def test_built_in_temperature_and_activity(self):
        """Built-in graphics show the processor's sensor and how much of
        the time they were awake, from the sleep counter."""
        with tempfile.TemporaryDirectory() as root:
            card_dir = "bus/pci/devices/0000:00:02.0/drm/card0/"
            write(root, card_dir + "gt_cur_freq_mhz", "650")
            write(root, card_dir + "power/rc6_enable", "1")
            write(root, card_dir + "power/rc6_residency_ms", "1000")
            write(root, "class/hwmon/hwmon2/name", "coretemp")
            write(root, "class/hwmon/hwmon2/temp1_input", "58000")
            write(root, "class/hwmon/hwmon2/temp1_label", "Package id 0")
            reader = gpu.IntelReader(Path(root))
            times = iter((10.0, 12.0))
            reader.clock = lambda: next(times)
            card = gpu.parse_lspci(LSPCI)[0]
            first = reader.read(card, True)
            # 2 seconds passed, 1.5 of them asleep: awake 25 %.
            write(root, card_dir + "power/rc6_residency_ms", "2500")
            second = reader.read(card, True)
        self.assertEqual((second.temp, second.temp_note),
                         (58, "tile.temp.shared"))
        self.assertIsNone(first.util_gpu)
        self.assertEqual(first.reason("util"), "tile.load.measuring")
        self.assertEqual(second.util_gpu, 25)

    def test_sleep_switched_off_is_not_read_as_busy(self):
        """With power-saving sleep off, no activity figure is made up."""
        with tempfile.TemporaryDirectory() as root:
            card_dir = "bus/pci/devices/0000:00:02.0/drm/card0/"
            write(root, card_dir + "power/rc6_enable", "0")
            write(root, card_dir + "power/rc6_residency_ms", "0")
            card = gpu.parse_lspci(LSPCI)[0]
            info = gpu.IntelReader(Path(root)).read(card, True)
        self.assertIsNone(info.util_gpu)
        self.assertEqual(info.reason("util"), "tile.load.intel")

    def test_arc_power_from_energy(self):
        """Arc power is worked out from energy used between readings."""
        with tempfile.TemporaryDirectory() as root:
            device = "bus/pci/devices/0000:00:02.0/"
            write(root, device + "tile0/gt0/freq0/act_freq", "2000")
            write(root, device + "hwmon/hwmon5/energy1_input", "1000000")
            reader = gpu.IntelReader(Path(root))
            times = iter((10.0, 12.0))
            reader.clock = lambda: next(times)
            card = gpu.parse_lspci(LSPCI)[0]
            first = reader.read(card, True)
            write(root, device + "hwmon/hwmon5/energy1_input", "61000000")
            second = reader.read(card, True)
        self.assertIsNone(first.power)
        self.assertEqual(second.power, 30.0)
        self.assertFalse(second.shared_memory)


if __name__ == "__main__":
    unittest.main()


def cpuinfo(model, flags="fpu sse2"):
    """Make a small /proc/cpuinfo text.

    Arguments:
    model -- the processor's name
    flags -- its feature flags

    Returns:
    The text.
    """
    return f"processor\t: 0\nmodel name\t: {model}\nflags\t\t: {flags}\n"


class BuiltInTests(unittest.TestCase):
    """Spotting built-in graphics that are switched off."""

    def test_names_with_built_in_graphics(self):
        """Laptop, desktop and newer Intel names, and AMD Radeon names."""
        for model, make in (
                ("Intel(R) Core(TM) i5-9300H CPU @ 2.40GHz", "intel"),
                ("Intel(R) Core(TM) i3-3110M CPU @ 2.40GHz", "intel"),
                ("13th Gen Intel(R) Core(TM) i7-13700K", "intel"),
                ("Intel(R) Core(TM) Ultra 7 155H", "intel"),
                ("Intel(R) Core(TM) i9-14900HX", "intel"),
                ("AMD Ryzen 7 5800H with Radeon Graphics", "amd")):
            self.assertEqual(gpu.built_in_make(model), make, model)

    def test_names_without_built_in_graphics(self):
        """F and X models, unknown names and plain Ryzen give nothing."""
        for model in ("12th Gen Intel(R) Core(TM) i5-12400F",
                      "Intel(R) Core(TM) i7-9700KF CPU @ 3.60GHz",
                      "Intel(R) Core(TM) i9-7980XE CPU @ 2.60GHz",
                      "Intel(R) Xeon(R) Gold 6248",
                      "AMD Ryzen 9 5950X 16-Core Processor", ""):
            self.assertEqual(gpu.built_in_make(model), "", model)

    def test_switched_off_when_chip_is_missing(self):
        """Only the NVIDIA card is seen: the Intel graphics are off."""
        text = cpuinfo("Intel(R) Core(TM) i5-9300H CPU @ 2.40GHz")
        missing = gpu.missing_built_in({"nvidia"}, text)
        self.assertEqual(missing.make, "intel")
        self.assertEqual(missing.processor, "Intel Core i5-9300H")
        self.assertIsNone(gpu.missing_built_in({"nvidia", "intel"}, text))

    def test_plain_processor_names(self):
        """Trademark marks, clock speeds and extra words are dropped."""
        for model, plain in (
                ("13th Gen Intel(R) Core(TM) i7-13700K",
                 "Intel Core i7-13700K"),
                ("AMD Ryzen 7 5800H with Radeon Graphics",
                 "AMD Ryzen 7 5800H"),
                ("Intel(R) Core(TM) Ultra 7 155H", "Intel Core Ultra 7 155H")):
            self.assertEqual(gpu.plain_processor_name(model), plain)

    def test_virtual_machine_is_left_out(self):
        """A virtual machine never shows the processor's graphics."""
        text = cpuinfo("Intel(R) Core(TM) i5-9300H CPU",
                       "fpu sse2 hypervisor")
        self.assertIsNone(gpu.missing_built_in(set(), text))

    def test_service_works_it_out_with_each_reading(self):
        """The service compares the cards it found with the processor."""
        with tempfile.TemporaryDirectory() as root:
            write(root, "cpuinfo",
                  cpuinfo("Intel(R) Core(TM) i5-9300H CPU @ 2.40GHz"))
            service = gpu.GpuService(lambda command: FakeResult(""), root)
            service.cpuinfo_path = Path(root) / "cpuinfo"
            service.read(live=False)
        self.assertEqual(service.missing_built_in.make, "intel")


class FakeResult:
    """A command's result with nothing found."""

    def __init__(self, stdout):
        """Keep the output.

        Arguments:
        stdout -- what the command printed
        """
        self.stdout = stdout
        self.returncode = 0
