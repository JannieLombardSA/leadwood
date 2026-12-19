"""MODEL: installing the Leadwood widget on the KDE Plasma panel.

The widget (resources/plasmoid) is plain QML. It runs the panel reader
every few seconds and shows its text. Widgets a person adds themselves
live in ~/.local/share/plasma/plasmoids, so no password is needed.
Adding it to the panel uses Plasma's own scripting over D-Bus.

The panel keeps running the widget it loaded until the panel itself
restarts: installing a new version changes the files, not the widget
on screen. The app therefore notices a panel that started before the
widget was last updated and offers to reload it (reload_panel()).
"""

import json
import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .. import __version__
from .system import run

# The widget's unique name in Plasma: by convention a reversed web
# address that belongs to the author.
# The widget keeps the ID it had when the app was called GPU Dashboard:
# Plasma remembers panel widgets by ID, so a new one would drop the
# widget off everyone's panel when they update.
WIDGET_ID = "io.github.jannielombardsa.gpudashboard"
# The widget's files in the app, with placeholders still in them.
TEMPLATE = Path(__file__).resolve().parent.parent / "resources" / "plasmoid"
QML_FILE = Path("contents") / "ui" / "main.qml"
# Restarting the panel through systemd waits for the new panel to come
# up, which can take longer than an ordinary command.
RELOAD_TIMEOUT = 30
# The widget never reads more often than every 2 seconds: each reading
# starts a small Python program.
MIN_INTERVAL_MS = 2000
# Plasma desktop scripts (JavaScript) run through D-Bus. This one adds
# the widget to the first panel, unless it is on a panel already, so
# switching the setting off and on doesn't add a second copy. The
# doubled braces become single ones after str.format().
DBUS_ADD = (
    "var found = false;"
    "panels().forEach(function (p) {{ p.widgets().forEach(function (w) {{"
    " if (w.type == '{id}') {{ found = true; }} }}); }});"
    "if (!found && panels().length > 0) {{ panels()[0].addWidget('{id}'); }}"
)
# Takes the widget off every panel it is on.
DBUS_REMOVE = (
    "panels().forEach(function (p) {{ p.widgets().forEach(function (w) {{"
    " if (w.type == '{id}') {{ w.remove(); }} }}); }});"
)


@dataclass(frozen=True)
class WidgetCommands:
    """What the widget runs: the reader, the app, and how often."""

    reader: str        # command that prints one reading as JSON
    opener: str        # command that opens the app (on a click)
    interval_ms: int   # milliseconds between readings


class PlasmaWidget:
    """Installs, adds and removes the Plasma panel widget."""

    def __init__(self, runner=run):
        """Set up the installer.

        Arguments:
        runner -- runs commands (tests pass a fake one)
        """
        self._run = runner

    def is_installed(self):
        """Tell whether the widget is installed for this person.

        Returns:
        True if kpackagetool6 (Plasma's package tool) knows it.
        """
        result = self._run(["kpackagetool6", "-t", "Plasma/Applet", "-s",
                            WIDGET_ID])
        return result.returncode == 0

    def install(self, commands):
        """Install the widget, or upgrade it if already installed.

        The widget's files are copied to a temporary folder, the
        commands are filled in, and kpackagetool6 installs that folder
        into ~/.local/share/plasma/plasmoids.

        Arguments:
        commands -- the WidgetCommands to build into the widget

        Returns:
        True if kpackagetool6 succeeded.
        """
        with tempfile.TemporaryDirectory(prefix="leadwood-") as tmp:
            package = Path(tmp) / WIDGET_ID
            shutil.copytree(TEMPLATE, package)
            qml = package / QML_FILE
            qml.write_text(fill_template(qml.read_text(), commands))
            stamp_version(package / "metadata.json")
            # Reinstalling identical files would only make the panel
            # look out of date (see needs_reload()).
            if same_widget(package, installed_folder()):
                return True
            action = "-u" if self.is_installed() else "-i"
            result = self._run(["kpackagetool6", "-t", "Plasma/Applet",
                                action, str(package)])
        return result.returncode == 0

    def reload_panel(self):
        """Restart the Plasma panel so it loads the installed widget.

        The panel disappears for a moment and comes back; open windows
        are not affected. Plasma 6 runs the panel as a systemd service;
        where it doesn't, the panel is stopped and started directly.

        Returns:
        True if the panel was restarted.
        """
        if self._run(["systemctl", "--user", "restart",
                      "plasma-plasmashell"], RELOAD_TIMEOUT).returncode == 0:
            return True
        self._run(["kquitapp6", "plasmashell"])
        return self._run(["kstart", "plasmashell"]).returncode == 0

    def panel_started(self, proc=Path("/proc")):
        """Tell when the running Plasma panel started.

        Arguments:
        proc -- the kernel's process folder (tests pass their own)

        Returns:
        The start time in seconds since 1970, or None when no panel
        is running or its start can't be read.
        """
        pids = self._run(["pidof", "plasmashell"]).stdout.split()
        if not pids:
            return None
        try:
            return process_start(proc, pids[0])
        except (OSError, ValueError, IndexError):
            return None

    def add_to_panel(self):
        """Put the widget on the first panel.

        Returns:
        True if Plasma ran the script without an error.
        """
        return self._evaluate(DBUS_ADD.format(id=WIDGET_ID))

    def remove(self):
        """Take the widget off every panel and uninstall it.

        Returns:
        True if it was uninstalled.
        """
        self._evaluate(DBUS_REMOVE.format(id=WIDGET_ID))
        result = self._run(["kpackagetool6", "-t", "Plasma/Applet", "-r",
                            WIDGET_ID])
        return result.returncode == 0

    def _evaluate(self, script):
        """Run a Plasma desktop script.

        --print-reply waits for Plasma's answer, so a script Plasma
        refuses is reported as a failure, not taken as done.

        Arguments:
        script -- the JavaScript to run

        Returns:
        True on success.
        """
        result = self._run([
            "dbus-send", "--session", "--print-reply",
            "--dest=org.kde.plasmashell", "/PlasmaShell",
            "org.kde.PlasmaShell.evaluateScript", "string:" + script])
        return result.returncode == 0


def fill_template(text, commands):
    """Fill the commands into the widget's QML.

    json.dumps() turns each command into a correctly quoted
    JavaScript string, so quotes or backslashes in a folder name
    can't break the QML.

    Arguments:
    text -- main.qml with @READER@, @OPENER@ and @INTERVAL@ in it
    commands -- the WidgetCommands

    Returns:
    The finished QML.
    """
    interval = max(MIN_INTERVAL_MS, commands.interval_ms)
    return (text.replace("@READER@", json.dumps(commands.reader))
            .replace("@OPENER@", json.dumps(commands.opener))
            .replace("@INTERVAL@", str(interval)))


def installed_folder():
    """Give the folder the widget is installed in.

    Returns:
    ~/.local/share/plasma/plasmoids/<WIDGET_ID> (or under
    $XDG_DATA_HOME if the person set one).
    """
    data = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share"
    return Path(data) / "plasma" / "plasmoids" / WIDGET_ID


def same_widget(new, installed):
    """Tell whether a freshly built widget matches the installed one.

    Arguments:
    new -- the built widget's folder
    installed -- the installed widget's folder

    Returns:
    True if its QML and metadata are byte for byte the same.
    """
    for part in (QML_FILE, Path("metadata.json")):
        try:
            if (new / part).read_bytes() != (installed / part).read_bytes():
                return False
        except OSError:
            return False
    return True


def widget_updated(folder=None):
    """Tell when the installed widget was last changed.

    Arguments:
    folder -- the installed widget's folder; by default
              installed_folder() (tests pass their own)

    Returns:
    Seconds since 1970, or None when it isn't installed.
    """
    try:
        return (Path(folder or installed_folder()) / QML_FILE).stat().st_mtime
    except OSError:
        return None


def process_start(proc, pid):
    """Work out when a process started.

    Arguments:
    proc -- the kernel's process folder, normally /proc
    pid -- the process number, as text

    Returns:
    Seconds since 1970.

    Raises OSError, ValueError or IndexError when it can't be read.
    """
    # The kernel gives the start in clock ticks after the computer
    # started (field 22 of /proc/<pid>/stat), and the computer's own
    # start ("btime") in /proc/stat. The program name (field 2) may
    # hold spaces, so the fields are counted after its closing bracket,
    # where field 3 comes first.
    fields = (proc / pid / "stat").read_text().rsplit(")", 1)[1].split()
    ticks = int(fields[19])
    boot = next(int(line.split()[1])
                for line in (proc / "stat").read_text().splitlines()
                if line.startswith("btime "))
    return boot + ticks / os.sysconf("SC_CLK_TCK")


def needs_reload(widget_time, panel_time, loaded_time):
    """Tell whether the panel runs an older widget than the installed one.

    Arguments:
    widget_time -- when the installed widget last changed, or None
    panel_time -- when the panel started, or None
    loaded_time -- the widget change the panel is known to have loaded
                   already: the app adds a freshly installed widget to
                   the running panel, which then loads it at once

    Returns:
    True if the widget changed after the panel started, and that
    change isn't one the panel already loaded.
    """
    if widget_time is None or panel_time is None:
        return False
    return widget_time > panel_time and widget_time != loaded_time


def stamp_version(path):
    """Give the widget the app's version.

    Plasma's package tool only upgrades a widget whose version changed,
    so each app release must stamp its own. (A panel already running
    the old version keeps it until the panel restarts.)

    Arguments:
    path -- the widget's metadata.json
    """
    data = json.loads(path.read_text())
    data["KPlugin"]["Version"] = __version__
    path.write_text(json.dumps(data, indent=2))
