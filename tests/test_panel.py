"""Tests for the panel widget: choices, reading text and Plasma steps."""

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from leadwood.models.desktop_entry import (
    MenuWords, refresh_entry, refresh_icon)
from leadwood.models.panel import (
    DEFAULT_FIGURES, PanelConfig, load_config, save_config,
)
from leadwood.models.plasma_widget import (
    TEMPLATE, WIDGET_ID, PlasmaWidget, WidgetCommands, fill_template,
    needs_reload,
)
from leadwood.models.system import CommandResult
from leadwood.viewmodels.panel_text import PanelSources, panel_reading
from tests.fixtures import FakeRunner, ok
from tests.test_viewmodels import WORDS, card

COMMANDS = WidgetCommands("env PYTHONPATH=/x python3 -m reader",
                          "env PYTHONPATH=/x python3 -m app", 500)


class PanelConfigTest(unittest.TestCase):
    """Saving and loading the panel choices."""

    def test_round_trip_drops_unknown_figures(self):
        """Saved choices come back; unknown figure names are dropped."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "panel.json"
            save_config(PanelConfig(("temp", "bogus", "power"), "x"), path)
            self.assertEqual(load_config(path),
                             PanelConfig(("temp", "power"), "x"))

    def test_missing_file_gives_defaults(self):
        """No settings file means the default figures."""
        config = load_config("/nonexistent/panel.json")
        self.assertEqual(config.figures, DEFAULT_FIGURES)


class PanelReadingTest(unittest.TestCase):
    """The words the panel shows."""

    def test_chosen_figures_in_order(self):
        """Only the chosen figures appear, in the panel's order."""
        gpu = card(temp=46, util_gpu=37, power=12.3)
        reading = panel_reading(WORDS, PanelSources((gpu,)),
                                PanelConfig(("temp", "util"), ""))
        self.assertEqual(reading.text, "46 °C · 37 %")
        self.assertEqual(reading.level, "good")
        self.assertIn("Temperature: 46 °C", reading.tooltip)

    def test_figure_the_card_lacks_is_left_off_the_panel(self):
        """A figure the card can't report shows as a dash only on hover."""
        gpu = card(temp=50, fan=None)
        reading = panel_reading(WORDS, PanelSources((gpu,)),
                                PanelConfig(("temp", "fan"), ""))
        self.assertEqual(reading.text, "50 °C")
        self.assertIn("Fan: –", reading.tooltip)

    def test_no_card(self):
        """No card gives a plain sentence, not an error."""
        reading = panel_reading(WORDS, PanelSources(), PanelConfig())
        self.assertEqual(reading.text, WORDS.t("panel.no_card"))


class PlasmaWidgetTest(unittest.TestCase):
    """Installing the KDE Plasma widget."""

    def test_template_has_every_placeholder_filled(self):
        """The QML has no placeholders left and a safe update interval."""
        qml = (TEMPLATE / "contents" / "ui" / "main.qml").read_text()
        filled = fill_template(qml, COMMANDS)
        for marker in ("@READER@", "@OPENER@", "@INTERVAL@"):
            self.assertNotIn(marker, filled)
        self.assertIn("interval: 2000", filled)

    def test_install_then_add(self):
        """A new widget is installed with -i, then added over D-Bus."""
        runner = FakeRunner({("kpackagetool6", "-t", "Plasma/Applet", "-i"):
                             ok(""), ("dbus-send",): ok("")})
        widget = PlasmaWidget(runner)
        self.assertTrue(widget.install(COMMANDS))
        self.assertTrue(widget.add_to_panel())
        self.assertEqual(runner.calls[1][3], "-i")
        self.assertIn(WIDGET_ID, runner.calls[-1][-1])

    def test_installed_widget_is_upgraded(self):
        """An installed widget is upgraded with -u."""
        runner = FakeRunner({("kpackagetool6", "-t", "Plasma/Applet", "-"):
                             ok("")})
        PlasmaWidget(runner).install(COMMANDS)
        self.assertEqual(runner.calls[1][3], "-u")


class MenuEntryTest(unittest.TestCase):
    """The application-menu entry after an update."""

    def test_old_name_is_replaced_once(self):
        """An old entry is rewritten; an up-to-date one is left alone."""
        words = MenuWords("Leadwood", "Graphics card monitor", "See")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "leadwood.desktop"
            path.write_text("[Desktop Entry]\nName=GPU Dashboard\n")
            self.assertTrue(refresh_entry(words, "/app", path))
            self.assertIn("Name=Leadwood\n", path.read_text())
            self.assertFalse(refresh_entry(words, "/app", path))

    def test_icon_is_installed_once(self):
        """A missing icon is installed; an up-to-date one is left alone."""
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "leadwood.svg"
            source.write_text("<svg/>")
            target = Path(folder) / "icons" / "app.svg"
            self.assertTrue(refresh_icon(source, target))
            self.assertEqual(target.read_text(), "<svg/>")
            self.assertFalse(refresh_icon(source, target))


if __name__ == "__main__":
    unittest.main()


class PanelReloadTests(unittest.TestCase):
    """Noticing and reloading a panel that runs an older widget."""

    def test_needs_reload(self):
        """Only a widget changed after the panel started, not yet loaded."""
        self.assertTrue(needs_reload(200.0, 100.0, 0.0))
        self.assertFalse(needs_reload(50.0, 100.0, 0.0))
        self.assertFalse(needs_reload(200.0, 100.0, 200.0))
        self.assertFalse(needs_reload(None, 100.0, 0.0))
        self.assertFalse(needs_reload(200.0, None, 0.0))

    def test_identical_widget_is_not_reinstalled(self):
        """Installing the same widget twice runs kpackagetool6 once."""
        with tempfile.TemporaryDirectory() as data:
            runner = CopyingRunner(Path(data) / "plasma/plasmoids")
            with patch.dict("os.environ", {"XDG_DATA_HOME": data}):
                widget = PlasmaWidget(runner)
                self.assertTrue(widget.install(COMMANDS))
                self.assertTrue(widget.install(COMMANDS))
        installs = [c for c in runner.calls if c[3] in ("-i", "-u")]
        self.assertEqual(len(installs), 1)

    def test_panel_start_time(self):
        """The start comes from the process's ticks and the boot time."""
        with tempfile.TemporaryDirectory() as folder:
            proc = Path(folder)
            # Field n holds the number n, so field 22 (the start) is 22.
            fields = " ".join(str(n) for n in range(3, 53))
            (proc / "123").mkdir()
            (proc / "123" / "stat").write_text(f"123 (plasma shell) {fields}")
            (proc / "stat").write_text("cpu 1 2 3\nbtime 1000\n")
            runner = FakeRunner({("pidof",): ok("123")})
            started = PlasmaWidget(runner).panel_started(proc)
        self.assertAlmostEqual(started,
                               1000 + 22 / os.sysconf("SC_CLK_TCK"))

    def test_no_panel_running(self):
        """Without a running panel there is no start time."""
        self.assertIsNone(PlasmaWidget(FakeRunner({})).panel_started())

    def test_reload_through_systemd(self):
        """Plasma 6's panel service is restarted with one command."""
        runner = FakeRunner({("systemctl",): ok("")})
        self.assertTrue(PlasmaWidget(runner).reload_panel())
        self.assertEqual(len(runner.calls), 1)

    def test_reload_without_systemd(self):
        """Without the service, the panel is stopped and started."""
        runner = FakeRunner({("kquitapp6",): ok(""), ("kstart",): ok("")})
        self.assertTrue(PlasmaWidget(runner).reload_panel())
        self.assertEqual([c[0] for c in runner.calls],
                         ["systemctl", "kquitapp6", "kstart"])


class CopyingRunner(FakeRunner):
    """Pretends kpackagetool6 installs by copying the widget's folder."""

    def __init__(self, target):
        """Set up the pretend package tool.

        Arguments:
        target -- the folder widgets are installed into
        """
        super().__init__({})
        self.target = target

    def __call__(self, cmd, timeout=10):
        """Copy the widget on an install or upgrade; answer the rest.

        Arguments:
        cmd -- the command as a list
        timeout -- ignored

        Returns:
        A successful CommandResult, or 1 for an unknown widget.
        """
        self.calls.append(tuple(cmd))
        if cmd[3] in ("-i", "-u"):
            source = Path(cmd[4])
            shutil.copytree(source, self.target / source.name,
                            dirs_exist_ok=True)
            return ok("")
        if cmd[3] == "-s":
            installed = (self.target / WIDGET_ID).is_dir()
            return ok("") if installed else CommandResult(1, "")
        return ok("")
