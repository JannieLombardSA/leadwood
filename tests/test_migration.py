"""Tests for moving a copy over from the app's old name."""

import sys
import tempfile
import unittest
from pathlib import Path

from leadwood.models import migration

ROOT = Path(__file__).resolve().parent.parent


def make(path, text=""):
    """Write a file, making its folders.

    Arguments:
    path -- the file
    text -- what it holds
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


class MigrationTests(unittest.TestCase):
    """Settings, logs, menu entries and the old install folder."""

    def setUp(self):
        """Make a pretend home folder with a GPU Dashboard install."""
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.homes = migration.Homes(base / "share", base / "config",
                                     base / "state")
        make(self.homes.config / "gpu-dashboard/gpu-dashboard.conf", "x=1")
        make(self.homes.config / "gpu-dashboard/language.json", "{}")
        make(self.homes.state / "gpu-dashboard/logs/gpu-dashboard.log")
        make(self.homes.data / "applications/gpu-dashboard.desktop")
        make(self.homes.data
             / "icons/hicolor/scalable/apps/gpu-dashboard.svg")
        make(self.homes.config / "autostart/gpu-dashboard.desktop")
        make(self.homes.data / "gpu-dashboard/.gpu-dashboard-install")
        self.new_root = self.homes.data / "leadwood"

    def tearDown(self):
        """Remove the pretend home folder."""
        self.tmp.cleanup()

    def test_everything_moves_over(self):
        """Settings and logs move, old entries and install go."""
        result = migration.migrate(self.homes, self.new_root)
        config = self.homes.config / "leadwood"
        self.assertEqual((config / "leadwood.conf").read_text(), "x=1")
        self.assertTrue((config / "language.json").is_file())
        self.assertTrue((self.homes.state / "leadwood/logs").is_dir())
        old = self.homes.data / "gpu-dashboard"
        self.assertTrue((old / "gpu_dashboard/panel_cli.py").is_file())
        self.assertFalse((old / ".gpu-dashboard-install").exists())
        self.assertFalse((self.homes.data
                          / "applications/gpu-dashboard.desktop").exists())
        self.assertTrue(result.start_at_login)
        self.assertEqual(result.failed, [])

    def test_second_run_does_nothing(self):
        """Running again finds nothing to move."""
        migration.migrate(self.homes, self.new_root)
        again = migration.migrate(self.homes, self.new_root)
        self.assertEqual((again.moved, again.start_at_login), ([], False))

    def test_existing_settings_are_left_alone(self):
        """Settings already under the new name are never overwritten."""
        make(self.homes.config / "leadwood/leadwood.conf", "new=1")
        migration.migrate(self.homes, self.new_root)
        self.assertEqual((self.homes.config / "leadwood/leadwood.conf")
                         .read_text(), "new=1")

    def test_forwarder_is_put_back_after_0_5_0(self):
        """A copy moved by 0.5.0 (old folder gone) gets the forwarder."""
        logs = self.homes.state / "leadwood/logs"
        make(logs / "gpu-dashboard.log")
        old = self.homes.data / "gpu-dashboard"
        (old / ".gpu-dashboard-install").unlink()
        old.rmdir()
        result = migration.migrate(self.homes, self.new_root)
        self.assertIn("forwarder", result.moved)
        self.assertTrue((old / "gpu_dashboard/__main__.py").is_file())

    def test_running_copy_is_never_removed(self):
        """The old folder stays while this copy still runs from it."""
        inside = self.homes.data / "gpu-dashboard/gpu_dashboard"
        migration.migrate(self.homes, inside)
        self.assertTrue((self.homes.data / "gpu-dashboard").is_dir())


class LegacyStandInTests(unittest.TestCase):
    """The stand-in package that moves old installs over."""

    def test_copies_the_app_to_the_new_folder(self):
        """The carried app lands in the new install folder, marked."""
        sys.path.insert(0, str(ROOT / "leadwood/resources/legacy"))
        try:
            from gpu_dashboard import __main__ as stand_in
        finally:
            sys.path.pop(0)
        with tempfile.TemporaryDirectory() as tmp:
            carried = Path(tmp) / "old/gpu_dashboard/leadwood"
            make(carried / "__init__.py", "")
            stand_in.BUNDLED = carried
            target = stand_in.install_copy(Path(tmp) / "leadwood")
            self.assertTrue((target / "leadwood/__init__.py").is_file())
            self.assertTrue((target / ".leadwood-install").is_file())
