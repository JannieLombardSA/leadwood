"""MODEL: keeps the application-menu entry in step with the app.

install.sh writes the menu entry once. App updates replace only the
code, so without this an old name (such as "GPU Dashboard for NVIDIA")
would stay in the menu. On every start the entry is rewritten from
the words file, and only when it has changed.
"""

import os
from dataclasses import dataclass
from pathlib import Path

from .. import DESKTOP_ID
from .system import run

# The menu entry, in the freedesktop.org .desktop format that every
# Linux desktop reads. StartupWMClass lets the taskbar match the open
# window to this entry, so it shows the right icon.
ENTRY_TEXT = """[Desktop Entry]
Type=Application
Name={name}
GenericName={generic}
Comment={comment}
Exec=env PYTHONPATH={app_dir} python3 -m leadwood
Icon={icon}
Terminal=false
Categories=System;Monitor;HardwareSettings;
Keywords={keywords}
StartupWMClass={icon}
"""
# Words people search the menu with. "gpu dashboard" keeps the app
# easy to find for those who knew it by its old name.
KEYWORDS = ("nvidia;amd;intel;radeon;gpu;graphics;driver;mesa;"
            "temperature;cpu;processor;ram;memory;system;monitor;"
            "gpu dashboard;")


@dataclass(frozen=True)
class MenuWords:
    """The words the application menu shows for the app."""

    name: str       # the app's name, e.g. "Leadwood"
    generic: str    # what kind of app it is, e.g. "Graphics card monitor"
    comment: str    # the one-line description shown on hover


def entry_path():
    """Give the path of the app's menu entry.

    Returns:
    ~/.local/share/applications/io.github.jannielombardsa.Leadwood
    .desktop (or under
    $XDG_DATA_HOME if the person set one).
    """
    data_home = Path(os.environ.get("XDG_DATA_HOME")
                     or Path.home() / ".local" / "share")
    return data_home / "applications" / (DESKTOP_ID + ".desktop")


def icon_path():
    """Give the path the menu entry's icon is installed at.

    Returns:
    ~/.local/share/icons/hicolor/scalable/apps/<DESKTOP_ID>.svg (or
    under $XDG_DATA_HOME if the person set one).
    """
    data_home = Path(os.environ.get("XDG_DATA_HOME")
                     or Path.home() / ".local" / "share")
    return (data_home / "icons" / "hicolor" / "scalable" / "apps"
            / (DESKTOP_ID + ".svg"))


def refresh_icon(source, path=None):
    """Install the app's icon for the menu if it is missing or old.

    install.sh puts the icon in place, but a copy that updated itself
    from an older version (whose icon had another name) has none.

    Arguments:
    source -- the app's own icon file
    path -- where to install it; by default icon_path() (tests pass
            their own)

    Returns:
    True if the icon was written; False if it was already right.
    """
    target = Path(path or icon_path())
    data = Path(source).read_bytes()
    try:
        if target.read_bytes() == data:
            return False
    except OSError:
        pass        # no icon yet (or unreadable): write it
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return True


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
                             comment=words.comment, app_dir=app_dir,
                             icon=DESKTOP_ID, keywords=KEYWORDS)
    try:
        if target.read_text(encoding="utf-8") == text:
            return False
    except OSError:
        pass        # no entry yet (or unreadable): write a new one
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    run(["kbuildsycoca6"])      # KDE re-reads the menu; harmless elsewhere
    return True
