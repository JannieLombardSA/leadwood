"""Move an old GPU Dashboard install to Leadwood, then start Leadwood.

Run by the old menu entry, the old restart after an update, or the old
start-at-login entry, all as `python3 -m gpu_dashboard`. It:

  1. copies the Leadwood app it carries to ~/.local/share/leadwood,
     unless a Leadwood install is already there;
  2. starts Leadwood from there, in place of this process.

Leadwood then moves the settings and logs over and replaces the old
install folder with this small package alone (see
leadwood/models/migration.py), so old shortcuts still open Leadwood.
If the new folder can't be written, Leadwood runs from the copy
carried here instead, so the app still opens.
"""

import os
import shutil
import sys
from pathlib import Path

# The Leadwood package carried inside this one.
BUNDLED = Path(__file__).resolve().parent / "leadwood"
# The file install.sh and this stand-in leave in Leadwood's install
# folder; it tells Leadwood it may update itself there.
MARKER = ".leadwood-install"


def new_install_dir():
    """Give Leadwood's install folder.

    Returns:
    ~/.local/share/leadwood (or under $XDG_DATA_HOME if set).
    """
    data = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share"
    return Path(data) / "leadwood"


def install_copy(target):
    """Copy the carried app into Leadwood's install folder.

    The copy is made beside the final place and renamed into it, so a
    half-finished copy is never started.

    Arguments:
    target -- Leadwood's install folder

    Returns:
    The folder to start Leadwood from: target, or None when it couldn't
    be written.
    """
    if (target / MARKER).is_file() and (target / "leadwood").is_dir():
        return target       # already moved, or installed fresh
    if not BUNDLED.is_dir():
        return None         # the forwarder left after a move
    staged = target / "leadwood.new"
    try:
        target.mkdir(parents=True, exist_ok=True)
        shutil.rmtree(staged, ignore_errors=True)
        shutil.copytree(BUNDLED, staged,
                        ignore=shutil.ignore_patterns("__pycache__"))
        shutil.rmtree(target / "leadwood", ignore_errors=True)
        staged.rename(target / "leadwood")
        (target / MARKER).touch()
    except OSError:
        return None
    return target


def main():
    """Move the install and start Leadwood in place of this process."""
    root = install_copy(new_install_dir()) or BUNDLED.parent
    environment = dict(os.environ, PYTHONPATH=str(root))
    # The arguments (such as --panel from the start-at-login entry)
    # are passed on unchanged.
    os.execve(sys.executable,
              [sys.executable, "-m", "leadwood", *sys.argv[1:]],
              environment)


if __name__ == "__main__":
    main()
