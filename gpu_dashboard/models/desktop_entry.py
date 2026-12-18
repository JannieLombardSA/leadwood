"""MODEL: keeps the application-menu entry in step with the app.

install.sh writes the menu entry once. App updates replace only the
code, so without this an old name (such as "GPU Dashboard for NVIDIA")
would stay in the menu. On every start the entry is rewritten from
the words file, and only when it has changed.
"""

import os
from dataclasses import dataclass
from pathlib import Path

from .. import APP_ID
from .system import run

# The menu entry, in the freedesktop.org .desktop format that every
# Linux desktop reads. StartupWMClass lets the taskbar match the open
# window to this entry, so it shows the right icon.
ENTRY_TEXT = """[Desktop Entry]
Type=Application
Name={name}
GenericName={generic}
Comment={comment}
Exec=env PYTHONPATH={app_dir} python3 -m gpu_dashboard
Icon=gpu-dashboard
Terminal=false
Categories=System;Monitor;HardwareSettings;
Keywords=nvidia;amd;intel;radeon;gpu;graphics;driver;mesa;temperature;
StartupWMClass=gpu-dashboard
"""


@dataclass(frozen=True)
class MenuWords:
    """The words the application menu shows for the app."""

    name: str       # the app's name, e.g. "GPU Dashboard"
    generic: str    # what kind of app it is, e.g. "Graphics card monitor"
    comment: str    # the one-line description shown on hover


def entry_path():
    """Give the path of the app's menu entry.

    Returns:
    ~/.local/share/applications/gpu-dashboard.desktop (or under
    $XDG_DATA_HOME if the person set one).
    """
    data_home = Path(os.environ.get("XDG_DATA_HOME")
                     or Path.home() / ".local" / "share")
    return data_home / "applications" / (APP_ID + ".desktop")


def refresh_entry(words, app_dir, path=None):
    """Rewrite the menu entry if it is out of date.

    Arguments:
    words -- the MenuWords to show
    app_dir -- the install folder (for the Exec line)
    path -- the entry file; by default entry_path() (tests pass their
            own)

    Returns:
    True if the file was rewritten; False if it was already right.
    """
    target = Path(path or entry_path())
    text = ENTRY_TEXT.format(name=words.name, generic=words.generic,
                             comment=words.comment, app_dir=app_dir)
    try:
        if target.read_text(encoding="utf-8") == text:
            return False
    except OSError:
        pass        # no entry yet (or unreadable): write a new one
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    run(["kbuildsycoca6"])      # KDE re-reads the menu; harmless elsewhere
    return True
