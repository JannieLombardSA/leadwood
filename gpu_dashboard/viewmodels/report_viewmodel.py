"""VIEWMODEL: "Report a problem", from choosing the area to GitHub.

The person goes through three steps: where the problem is (pointing
at it or choosing from a list), what happened, then a check of exactly
what will be sent. With the feedback relay set up, Send files it as a
GitHub issue with no account needed (see FeedbackViewModel); without
it, the report opens as a filled-in GitHub issue in the browser and
nothing is sent until the person submits it there.

An error the app caught by itself can be attached, so the report says
exactly which file and line went wrong.
"""

import json
import os
import platform
from pathlib import Path

from PyQt6.QtCore import QT_VERSION_STR

from .. import UPDATE_REPO, __version__
from ..models.problem_report import (
    Headings, ProblemReport, SystemFacts, issue_link, log_file_lines,
    report_body, report_title,
)
from ..services.error_log import ERRORS
from ..services.log import APP_LOG_FILE, PANEL_LOG_FILE, log_dir
from .details import display_name
from .feedback_viewmodel import FeedbackViewModel

# Which parts of the app can be reported on, and which part an error
# in the code belongs to, are data, kept in resources/report/areas.json.
AREAS_FILE = (Path(__file__).resolve().parent.parent / "resources"
              / "report" / "areas.json")
# How often it happens: words keys, first one chosen by default.
FREQUENCIES = ("report.freq.always", "report.freq.sometimes",
               "report.freq.once")
# Fewer lines of the panel widget's own log: it writes less.
PANEL_LOG_LINES = 15


def load_areas(path=AREAS_FILE):
    """Read the areas file.

    Arguments:
    path -- the file (tests can pass their own)

    Returns:
    The file's contents as a dict.
    """
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def area_for_module(module, areas):
    """Choose the area an error in the code belongs to.

    Arguments:
    module -- the module the error happened in, e.g.
              "gpu_dashboard.models.app_update"; '' if unknown
    areas -- the areas file's contents

    Returns:
    The area's key; the file's fallback when nothing matches.
    """
    for start, area in areas["modules"]:
        if module.startswith(start):
            return area
    return areas["fallback"]


class ReportViewModel:
    """Holds one report while the person fills it in.

    Not a QObject: it has nothing to announce. The dialog asks it for
    what to show after every change.
    """

    def __init__(self, context):
        """Start with an empty report.

        Arguments:
        context -- the shared AppContext
        """
        self._c = context
        self._w = context.words
        self._areas = load_areas()
        self._cards = ()          # one line per graphics card
        self.sender = FeedbackViewModel()
        self.reset()

    # ---- what the dialog shows ---------------------------------------

    def areas(self):
        """List the areas for the "choose from a list" option.

        Returns:
        A list of (key, name in words).
        """
        return [(key, self._w.t(key)) for key in self._areas["areas"]]

    def frequencies(self):
        """List the "how often" choices.

        Returns:
        A list of (key, words).
        """
        return [(key, self._w.t(key)) for key in FREQUENCIES]

    @property
    def area_name(self):
        """Give the chosen area's name.

        Returns:
        The name in words, or '' when none is chosen yet.
        """
        return self._w.t(self.area) if self.area else ""

    @property
    def error_summary(self):
        """Describe the attached error for the dialog.

        Returns:
        One line saying what went wrong and where, or ''.
        """
        if self.error is None:
            return ""
        return self._w.t("report.error_attached",
                         summary=self.error.summary,
                         where=self.error.where)

    def can_continue(self, step):
        """Decide whether the person may go on from a step.

        Arguments:
        step -- 0 (where), 1 (what happened) or 2 (check and send)

        Returns:
        True when that step is filled in: an area chosen, or a
        description written.
        """
        if step == 0:
            return bool(self.area)
        if step == 1:
            return bool(self.description.strip())
        return True

    # ---- changes from the dialog -------------------------------------

    def reset(self):
        """Clear the report, ready for a new one."""
        self.area = ""
        self.description = ""
        self.frequency = FREQUENCIES[0]
        self.include_log = True
        self.error = None

    def set_area(self, key):
        """Choose the area.

        Arguments:
        key -- an area key; one the list doesn't know counts as
               "something else"
        """
        known = self._areas["areas"]
        self.area = key if key in known else self._areas["fallback"]

    def area_name_for(self, record):
        """Name the area an error belongs to, for the banner.

        Arguments:
        record -- the ErrorRecord

        Returns:
        The area's name in words.
        """
        return self._w.t(area_for_module(record.module, self._areas))

    def attach_latest_error(self):
        """Attach the newest error the app caught, and choose its area."""
        record = ERRORS.latest()
        if record is not None:
            self.error = record
            self.set_area(area_for_module(record.module, self._areas))

    def take_cards(self, gpus):
        """Keep a short description of each card for the report.

        Arguments:
        gpus -- the GpuInfo of every card
        """
        self._cards = tuple(self._w.t(
            "report.card_line", name=display_name(self._w, g),
            driver=g.kernel_driver,
            version=g.driver_version or g.mesa_version or "-")
            for g in gpus)

    # ---- the report --------------------------------------------------

    def report(self):
        """Put the report together.

        Returns:
        The ProblemReport, exactly as it will be shown and sent.
        """
        facts = SystemFacts(
            __version__, self._c.os_info.name,
            os.environ.get("XDG_CURRENT_DESKTOP", "-"),
            platform.python_version(), QT_VERSION_STR, self._cards)
        return ProblemReport(
            self.area_name, self.area, self.description,
            self._w.t(self.frequency), facts,
            self.error.trace if self.error else "",
            self._log_text() if self.include_log else "")

    def preview(self):
        """Write the report exactly as GitHub will receive it.

        Returns:
        The title, a blank line, then the text.
        """
        report = self.report()
        return (report_title(report) + "\n\n"
                + report_body(report, self._headings()))

    def issue_title(self):
        """Give the issue title for sending through the relay.

        Returns:
        The title.
        """
        return report_title(self.report())

    def issue_body(self):
        """Give the issue text for sending through the relay.

        Returns:
        The whole text, log included when chosen (the relay has no
        address-length limit).
        """
        return report_body(self.report(), self._headings())

    def link(self):
        """Build the address that opens the filled-in GitHub issue.

        Returns:
        An IssueLink, or None when the app has no GitHub project set.
        """
        if not UPDATE_REPO:
            return None
        return issue_link(UPDATE_REPO, self.report(), self._headings())

    def log_folder(self):
        """Give the folder the log files are in, for "Open log folder".

        Returns:
        The folder's path.
        """
        return log_dir()

    def _log_text(self):
        """Read the recent log lines for the report.

        Returns:
        The app's recent lines, plus the panel widget's when the
        problem is with the panel.
        """
        folder = log_dir()
        text = log_file_lines(folder, APP_LOG_FILE)
        if self.area == "area.panel":
            panel = log_file_lines(folder, PANEL_LOG_FILE, PANEL_LOG_LINES)
            text = "\n".join(t for t in (text, panel) if t)
        return text

    def _headings(self):
        """Look up the report's headings in the words file.

        Returns:
        The Headings.
        """
        w = self._w
        return Headings(w.t("report.h.where"), w.t("report.h.what"),
                        w.t("report.h.how_often"), w.t("report.h.system"),
                        w.t("report.h.error"), w.t("report.h.recent_log"))
