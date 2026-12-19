"""MODEL: moving a copy of the app over from its old name.

Until version 0.5.0 the app was called GPU Dashboard. A copy installed
under that name updates itself the old way: it unpacks the small
stand-in package in resources/legacy/, which copies this app to its new
folder and starts it from there. On that first start everything else
is moved to the new names, before anything reads it:

  * settings  ~/.config/gpu-dashboard       -> ~/.config/leadwood
  * logs      ~/.local/state/gpu-dashboard  -> ~/.local/state/leadwood
  * the old menu entry, icon and start-at-login entry are removed (the
    app writes new ones itself)
  * the old install folder ~/.local/share/gpu-dashboard is emptied,
    once this copy runs from somewhere else, leaving only a small
    forwarder (resources/legacy/gpu_dashboard). The Plasma panel keeps
    running the old widget, which calls the old folder, until it
    restarts at the next login; the forwarder passes those calls on

Every step does nothing when there is nothing to move, so running this
on every start is safe and quick. A step that fails is reported and
the others still run; the app works either way.
"""

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from .. import APP_ID

# The forwarder left in the old install folder.
FORWARDER = (Path(__file__).resolve().parent.parent / "resources"
             / "legacy" / "gpu_dashboard")

# The app's names before 0.5.0.
OLD_ID = "gpu-dashboard"
OLD_MARKER = ".gpu-dashboard-install"
OLD_ENTRY = "gpu-dashboard.desktop"
OLD_ICON = "gpu-dashboard.svg"


@dataclass(frozen=True)
class Homes:
    """The standard folders in the person's home folder."""

    data: Path      # ~/.local/share: installed apps, menu entries
    config: Path    # ~/.config: settings
    state: Path     # ~/.local/state: logs

    @classmethod
    def current(cls):
        """Find the folders, honouring the XDG_* settings if set.

        Returns:
        The Homes.
        """
        home = Path.home()
        return cls(
            Path(os.environ.get("XDG_DATA_HOME") or home / ".local/share"),
            Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config"),
            Path(os.environ.get("XDG_STATE_HOME")
                 or home / ".local/state"))


@dataclass
class MigrationResult:
    """What the move did, for the log."""

    moved: list = field(default_factory=list)      # what was moved
    failed: list = field(default_factory=list)     # (step, error)
    start_at_login: bool = False   # the old copy started at login


def migrate(homes, app_root):
    """Move everything from the old name to the new one.

    Arguments:
    homes -- the Homes to work in
    app_root -- the folder this copy runs from (an old install folder
                is only removed when this copy isn't inside it)

    Returns:
    A MigrationResult.
    """
    result = MigrationResult()
    steps = (("settings", lambda: _move_folder(homes.config)),
             ("logs", lambda: _move_folder(homes.state)),
             ("menu entry", lambda: _remove_menu_entry(homes)),
             ("old install", lambda: _replace_old_install(homes, app_root)),
             ("forwarder", lambda: _restore_forwarder(homes)))
    for name, step in steps:
        try:
            if step():
                result.moved.append(name)
        except OSError as error:
            result.failed.append((name, error))
    # Checked last: the start-at-login entry is only rewritten once the
    # settings are in place.
    try:
        result.start_at_login = _remove_old_autostart(homes)
    except OSError as error:
        result.failed.append(("start at login", error))
    return result


def _move_folder(parent):
    """Rename parent/gpu-dashboard to parent/leadwood.

    Arguments:
    parent -- e.g. ~/.config

    Returns:
    True if it was moved; False when there was nothing to move, or the
    new folder already exists (it is then left alone).
    """
    old, new = parent / OLD_ID, parent / APP_ID
    if not old.is_dir() or new.exists():
        return False
    old.rename(new)
    # Qt names its settings file after the app.
    conf = new / f"{OLD_ID}.conf"
    if conf.is_file():
        conf.rename(new / f"{APP_ID}.conf")
    return True


def _remove_menu_entry(homes):
    """Remove the old menu entry and icon.

    Arguments:
    homes -- the Homes

    Returns:
    True if anything was removed.
    """
    files = (homes.data / "applications" / OLD_ENTRY,
             homes.data / "icons/hicolor/scalable/apps" / OLD_ICON)
    found = [f for f in files if f.is_file()]
    for old in found:
        old.unlink()
    return bool(found)


def _remove_old_autostart(homes):
    """Remove the old start-at-login entry.

    Arguments:
    homes -- the Homes

    Returns:
    True if there was one, so the caller writes the new one.
    """
    old = homes.config / "autostart" / OLD_ENTRY
    if not old.is_file():
        return False
    old.unlink()
    return True


def _replace_old_install(homes, app_root):
    """Swap the old install folder for the forwarder once it is unused.

    Only a folder that install.sh made (it holds the old marker file)
    is replaced, and never the one this copy runs from. Without the
    marker, the old copy's own updater no longer treats it as an app.

    Arguments:
    homes -- the Homes
    app_root -- the folder this copy runs from

    Returns:
    True if it was replaced.
    """
    old = homes.data / OLD_ID
    if not (old / OLD_MARKER).is_file():
        return False
    root = Path(app_root).resolve()
    if root == old.resolve() or old.resolve() in root.parents:
        return False
    shutil.rmtree(old)
    _write_forwarder(old)
    return True


def _restore_forwarder(homes):
    """Put the forwarder back for copies that moved over with 0.5.0.

    Version 0.5.0 removed the old folder outright, which broke an old
    panel widget still running until the next login. Such a copy still
    has the old app's log file among its logs.

    Arguments:
    homes -- the Homes

    Returns:
    True if the forwarder was put back.
    """
    old = homes.data / OLD_ID
    logs = homes.state / APP_ID / "logs"
    if old.exists() or not any(logs.glob(f"{OLD_ID}.log*")):
        return False
    _write_forwarder(old)
    return True


def _write_forwarder(folder):
    """Write the forwarder package into a folder.

    Arguments:
    folder -- the old install folder (made if missing)
    """
    shutil.copytree(FORWARDER, folder / "gpu_dashboard",
                    ignore=shutil.ignore_patterns("__pycache__"))
