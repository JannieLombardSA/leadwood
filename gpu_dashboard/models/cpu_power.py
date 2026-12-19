"""MODEL: where the processor power reader lives and how to run it.

The processor's energy counter is readable only by root (see
resources/power/power-reader for why). GPU Dashboard ships a tiny
reader for it, which is installed once, root-owned, outside the
person's home folder, and started through pkexec:

- the first time, a one-off setup (power-setup) installs the reader
  and its permission; the desktop asks for the password;
- after that, the reader asks for the password once per app session,
  or never, if the person ticked "Don't ask for my password again".

No Qt here: the ViewModel runs these commands.
"""

import re
import shutil
from pathlib import Path

from .system import read_text

RESOURCES = Path(__file__).resolve().parent.parent / "resources" / "power"
SETUP = RESOURCES / "power-setup"
BUNDLED_READER = RESOURCES / "power-reader"
INSTALLED_READER = Path("/usr/local/libexec/jannielombardsa/power-reader")
POWERCAP = Path("/sys/class/powercap")
# The top-level processor counters ("intel-rapl:0"); AMD processors
# use the same names. The folders are readable by everyone, only the
# counter inside them is locked.
PACKAGE_ZONE = re.compile(r"^intel-rapl:\d+$")
# The reader's VERSION line, e.g. VERSION = "1"
VERSION_LINE = re.compile(r'^VERSION = "([^"]+)"$', re.MULTILINE)
# pkexec's exit codes when the person closed the password window or
# wasn't allowed: then nothing has gone wrong; the figure is just off.
PKEXEC_DISMISSED = (126, 127)
# The reader's exit code when the processor has no energy counter.
NO_COUNTER = 3
# Seconds between power readings, within the reader's 1-10 limit.
SECONDS_SHORTEST = 1
SECONDS_LONGEST = 10


def has_counter(powercap=POWERCAP):
    """Tell whether this processor has an energy counter at all.

    Arguments:
    powercap -- the kernel's powercap folder (tests pass their own)

    Returns:
    True when at least one processor package counter exists. Older
    processors, some virtual machines and most ARM boards have none.
    """
    if not Path(powercap).is_dir():
        return False
    return any(PACKAGE_ZONE.match(zone.name)
               for zone in Path(powercap).iterdir())


def reader_version(path):
    """Read a power reader's version.

    Arguments:
    path -- the reader file

    Returns:
    Its VERSION, or '' when the file is missing.
    """
    match = VERSION_LINE.search(read_text(path))
    return match.group(1) if match else ""


def reader_current():
    """Tell whether the installed reader is the one this app ships.

    Returns:
    True when installed and the same version; False when missing or
    older (after an app update), so it needs setting up again.
    """
    installed = reader_version(INSTALLED_READER)
    return bool(installed) and installed == reader_version(BUNDLED_READER)


def has_pkexec():
    """Tell whether pkexec (the desktop's password prompt) is there.

    Returns:
    True or False.
    """
    return shutil.which("pkexec") is not None


def setup_command(never_ask):
    """Build the command that installs the reader (asks the password).

    Arguments:
    never_ask -- True also lets this person start the reader without a
                 password from now on

    Returns:
    The command as a list.
    """
    mode = "never-ask" if never_ask else "ask"
    return ["pkexec", str(SETUP), "install", mode]


def remove_command():
    """Build the command that removes the reader (asks the password).

    Returns:
    The command as a list.
    """
    return ["pkexec", str(SETUP), "remove"]


def reader_command(seconds):
    """Build the command that starts the reader.

    Arguments:
    seconds -- how often it reports; kept within 1 to 10

    Returns:
    The command as a list.
    """
    within = max(SECONDS_SHORTEST, min(SECONDS_LONGEST, int(seconds)))
    return ["pkexec", str(INSTALLED_READER), str(within)]


def parse_watts(line):
    """Read one line the reader printed.

    Arguments:
    line -- e.g. "23.4"

    Returns:
    Watts as a number, or None for anything else (such as "none").
    """
    try:
        return float(line.strip())
    except ValueError:
        return None
