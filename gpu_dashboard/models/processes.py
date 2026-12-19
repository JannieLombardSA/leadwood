"""MODEL: which programs use the most processor time and memory.

Every running process has a folder /proc/<number>. Its "stat" file
counts the processor time it has used since it started, and its
"statm" file says how much memory it holds. As with the processor's
load, time used is turned into a percentage by comparing two
readings.

Programs often run as several processes (a web browser runs dozens),
so processes with the same name are added together: the list shows
"firefox" once, with everything its processes use.
"""

import os
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

PROC = Path("/proc")
PERCENT = 100
BYTES_PER_MIB = 1024 * 1024
# The memory page size in bytes (usually 4,096): statm counts pages.
PAGE_BYTES = os.sysconf("SC_PAGE_SIZE")
# Fields of /proc/<pid>/stat after the name, counting from 0 at the
# state letter: utime (time on user code) and stime (time in the
# kernel for it), both in ticks.
UTIME_FIELD = 11
STIME_FIELD = 12
# In /proc/<pid>/statm, the second number is the resident size: the
# pages actually in memory.
RESIDENT_FIELD = 1


@dataclass(frozen=True)
class ProcessUse:
    """What one program uses, all its processes added together."""

    name: str           # e.g. "firefox"
    cpu: float          # % of the whole processor
    memory_mib: float   # memory it holds
    count: int          # how many processes it runs


def parse_stat(text):
    """Read a process's name and processor time from its stat file.

    Arguments:
    text -- the contents of /proc/<pid>/stat

    Returns:
    (name, ticks used), or None when the text can't be read. The
    name sits in brackets and may itself contain spaces or brackets,
    so it runs to the last ")".
    """
    start, end = text.find("("), text.rfind(")")
    if start < 0 or end < start:
        return None
    fields = text[end + 1:].split()
    try:
        ticks = int(fields[UTIME_FIELD]) + int(fields[STIME_FIELD])
    except (IndexError, ValueError):
        return None
    return text[start + 1:end], ticks


def program_name(proc_dir, short_name):
    """Choose the name to show for a process.

    The kernel cuts names to 15 letters, so the start of the command
    line is used when there is one ("/usr/lib/firefox/firefox" gives
    "firefox"). Kernel threads have no command line and keep their
    short name.

    Arguments:
    proc_dir -- the process's /proc folder
    short_name -- the name from its stat file

    Returns:
    The name.
    """
    try:
        command = (proc_dir / "cmdline").read_bytes().split(b"\0")[0]
    except OSError:
        return short_name
    name = os.path.basename(command.decode(errors="replace"))
    # Some programs rewrite their command line into one long phrase
    # ("sshd: jan@pts/0"); the short name is clearer then.
    if not name or " " in name or ":" in name:
        return short_name
    return name


def _resident_mib(proc_dir):
    """Read how much memory a process holds.

    Arguments:
    proc_dir -- the process's /proc folder

    Returns:
    MiB, or 0 when it can't be read (the process may have just ended).
    """
    try:
        pages = int((proc_dir / "statm").read_text().split()[RESIDENT_FIELD])
    except (OSError, IndexError, ValueError):
        return 0.0
    return pages * PAGE_BYTES / BYTES_PER_MIB


@dataclass
class ProcessSampler:
    """Lists the busiest programs, comparing with the last reading."""

    proc_dir: Path = PROC
    _last_ticks: dict = field(default_factory=dict)  # {pid: ticks}
    _last_total: int = 0

    def sample(self, total_ticks):
        """Read every process and add up use per program.

        Arguments:
        total_ticks -- the processor's total time counted so far, from
                       CpuReader.ticks(); the share of the change in
                       it that each program used is its percentage

        Returns:
        A list of ProcessUse, one per program, in no particular order.
        Processor use is 0 on the first reading.
        """
        elapsed = total_ticks - self._last_total
        cpu = defaultdict(float)
        memory = defaultdict(float)
        count = defaultdict(int)
        ticks_now = {}
        for folder in self.proc_dir.iterdir():
            if not folder.name.isdigit():
                continue
            try:
                parsed = parse_stat((folder / "stat").read_text())
            except OSError:
                continue        # the process ended while being read
            if parsed is None:
                continue
            short_name, ticks = parsed
            name = program_name(folder, short_name)
            ticks_now[folder.name] = ticks
            before = self._last_ticks.get(folder.name)
            if before is not None and elapsed > 0:
                cpu[name] += PERCENT * max(0, ticks - before) / elapsed
            memory[name] += _resident_mib(folder)
            count[name] += 1
        self._last_ticks, self._last_total = ticks_now, total_ticks
        return [ProcessUse(name, min(PERCENT, cpu[name]), memory[name],
                           count[name]) for name in count]


def busiest(uses, key, limit):
    """Pick the programs that use the most of something.

    Arguments:
    uses -- ProcessUse list from ProcessSampler.sample()
    key -- "cpu" or "memory_mib"
    limit -- how many to keep

    Returns:
    The top programs, biggest first; programs using nothing are left
    out.
    """
    ranked = sorted(uses, key=lambda use: getattr(use, key), reverse=True)
    return [use for use in ranked[:limit] if getattr(use, key) > 0]
