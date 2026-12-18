"""Sample command output and a pretend system, shared by the tests."""

from gpu_dashboard.models.system import CommandResult

LSPCI = "\n".join((
    '0000:00:02.0 "VGA compatible controller [0300]" "Intel Corporation '
    '[8086]" "CoffeeLake-H GT2 [UHD Graphics 630] [3e9b]" -r02 '
    '"Lenovo [17aa]" "Device [3ffc]"',
    '0000:01:00.0 "3D controller [0302]" "NVIDIA Corporation [10de]" '
    '"TU117M [GeForce GTX 1650 Mobile / Max-Q] [1f99]" -ra1 '
    '"Lenovo [17aa]" "Device [3ffc]"',
    '0000:01:00.1 "Audio device [0403]" "NVIDIA Corporation [10de]" '
    '"TU117 High Definition Audio Controller [10fa]" -ra1 "" ""',
    '0000:03:00.0 "VGA compatible controller [0300]" "Advanced Micro '
    'Devices, Inc. [AMD/ATI] [1002]" "Navi 23 [Radeon RX 6600] '
    '[73ff]" -rc7 "" ""',
))

HELP_QUERY = "\n".join((
    'List of valid properties to query for the switch "--query-gpu=":',
    "",
    '"pci.bus_id" or "gpu_bus_id"',
    '"index"',
    '"name" or "gpu_name"',
    '"temperature.gpu"',
    '"fan.speed"',
    '"power.draw"',
    '"power.draw.instant"',
    '"pcie.link.gen.current"',
    '"clocks_event_reasons.active"',
    '"utilization.gpu"',
))

SMI_SUMMARY = "\n".join((
    "| NVIDIA-SMI 620.73.04    Driver Version: 620.73.04    "
    "CUDA Version: 13.2 |",
    "| Processes:                                              |",
    "|  GPU   GI   CI     PID   Type   Process name    GPU Memory |",
    "|    0   N/A  N/A    2187     G   /usr/lib/xorg/Xorg     4MiB |",
    "|    0   N/A  N/A   48211   C+G   /games/Arma 3/arma3  1180MiB |",
))

TEMPERATURE = "\n".join((
    "    GPU Current Temp                  : 46 C",
    "    GPU Shutdown Temp                 : 102 C",
    "    GPU Slowdown Temp                 : 97 C",
    "    GPU Max Operating Temp            : 75 C",
    "    GPU Target Temperature            : N/A",
))

UBUNTU_DRIVERS = "\n".join((
    "model    : TU117M [GeForce GTX 1650 Mobile / Max-Q]",
    "driver   : nvidia-driver-570-open - distro non-free",
    "driver   : nvidia-driver-620-open - distro non-free recommended",
    "driver   : xserver-xorg-video-nouveau - distro free builtin",
))

APT_POLICY = "\n".join((
    "nvidia-driver-620-open:",
    "  Installed: (none)",
    "  Candidate: 620.73.04-0ubuntu1",
    "  Version table:",
    "     620.73.04-0ubuntu1 500",
    "        500 http://za.archive.ubuntu.com/ubuntu "
    "resolute-updates/restricted amd64 Packages",
    "     620.58.03-0ubuntu1 500",
    "        500 http://za.archive.ubuntu.com/ubuntu "
    "resolute/restricted amd64 Packages",
))

APT_POLICY_PPA = "\n".join((
    "nvidia-driver-630-open:",
    "  Installed: 620.73.04-0ubuntu1",
    "  Candidate: 630.10.01-0ubuntu0~gpu26.04.1",
    "  Version table:",
    "     630.10.01-0ubuntu0~gpu26.04.1 500",
    "        500 https://ppa.launchpadcontent.net/graphics-drivers/ppa/"
    "ubuntu resolute/main amd64 Packages",
    " *** 620.73.04-0ubuntu1 100",
    "        100 /var/lib/dpkg/status",
))

PACMAN_CONF = "\n".join((
    "[options]",
    "HoldPkg = pacman glibc",
    "[cachyos-v3]",
    "Include = {mirrors}",
    "[core]",
    "Include = /etc/pacman.d/mirrorlist",
))


class FakeRunner:
    """Pretends to be the system: canned output for each command."""

    def __init__(self, outputs):
        """Set up the pretend system.

        Arguments:
        outputs -- {command prefix (a tuple): CommandResult}; a command
                   matches when each of its first parts starts with
                   the prefix's part, so ("nvidia-smi", "--query")
                   matches the full query command
        """
        self.outputs = outputs
        self.calls = []

    def __call__(self, cmd, timeout=10):
        """Answer a command, as the real runner would.

        Every command is recorded in `calls`, so tests can check what
        was run.

        Arguments:
        cmd -- the command as a list
        timeout -- ignored

        Returns:
        The first matching CommandResult, or exit code 127 ("not
        found") with no output.
        """
        self.calls.append(tuple(cmd))
        for prefix, result in self.outputs.items():
            if len(cmd) >= len(prefix) and all(
                    part.startswith(want) for part, want in zip(cmd, prefix)):
                return result
        return CommandResult(127, "")


def ok(text):
    """Make a successful command result.

    Arguments:
    text -- what the command printed

    Returns:
    A CommandResult with exit code 0.
    """
    return CommandResult(0, text)
