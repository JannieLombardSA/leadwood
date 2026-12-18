"""Tests for problem reports, the areas file and the release notes."""

import getpass
import json
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from gpu_dashboard import __version__
from gpu_dashboard.models.problem_report import (
    MAX_URL_LENGTH, Headings, ProblemReport, SystemFacts, issue_link,
    recent_log, report_title, scrub,
)
from gpu_dashboard.services.words import LANG_DIR, Words

RESOURCES = Path(__file__).resolve().parent.parent / "gpu_dashboard" \
    / "resources"
HEADINGS = Headings("Where", "What", "How often", "Computer", "Error",
                    "Log")
FACTS = SystemFacts("0.3.4", "Kubuntu 26.04 LTS", "KDE", "3.13.7", "6.9.2",
                    ("NVIDIA GeForce GTX 1650: driver nvidia, 580",))


def make_report(log="", description="The Update button does nothing"):
    """Make a pretend report.

    Arguments:
    log -- the log text to include
    description -- what the person wrote

    Returns:
    The ProblemReport.
    """
    return ProblemReport("Driver page", "area.driver.nvidia", description,
                         "Every time", FACTS, "", log)


class ReportTests(unittest.TestCase):
    """Building the report and the GitHub address."""

    def test_personal_details_removed(self):
        """Home folders and the user name never reach a report."""
        user = getpass.getuser()
        text = scrub(f"/home/{user}/.local/state x {user} y")
        self.assertNotIn("/home/", text)
        if len(user) >= 3:
            self.assertNotIn(user, text)

    def test_address_holds_the_whole_report(self):
        """A normal report fits in the address, title and all."""
        link = issue_link("me/app", make_report("a log line"), HEADINGS)
        query = parse_qs(urlparse(link.url).query)
        self.assertTrue(link.complete)
        self.assertIn("a log line", query["body"][0])
        self.assertTrue(query["title"][0].startswith("[Driver page]"))

    def test_long_log_is_left_out_of_the_address(self):
        """A huge log is left out, and the person is told to paste."""
        link = issue_link("me/app", make_report("x" * 20000), HEADINGS)
        self.assertFalse(link.complete)
        self.assertLessEqual(len(link.url), MAX_URL_LENGTH)

    def test_title_is_short(self):
        """Long descriptions give a short title."""
        title = report_title(make_report(description="word " * 50))
        self.assertLessEqual(len(title), 70)

    def test_recent_log_keeps_the_end(self):
        """Only the last lines of the log are read."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "app.log"
            path.write_text("".join(f"line {n}\n" for n in range(100)))
            text = recent_log(path, 3)
        self.assertEqual(text.splitlines(), ["line 97", "line 98",
                                             "line 99"])


class DataFileTests(unittest.TestCase):
    """The areas file and the release notes stay complete."""

    def test_every_area_has_a_name(self):
        """Every area in areas.json has words in the language file."""
        areas = json.loads((RESOURCES / "report" / "areas.json").read_text())
        keys = Words("en-GB").keys()
        for area in areas["areas"]:
            self.assertIn(area, keys)
        for _, area in areas["modules"]:
            self.assertIn(area, areas["areas"])

    def test_this_version_has_release_notes(self):
        """A release can't go out without its "What's new" notes."""
        self.assertTrue(Words("en-GB").release_notes(__version__),
                        f"add notes for {__version__} to "
                        f"{LANG_DIR / 'whats-new.en-GB.json'}")


if __name__ == "__main__":
    unittest.main()
