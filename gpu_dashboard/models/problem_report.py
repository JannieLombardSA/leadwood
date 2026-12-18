"""MODEL: building a problem report and the GitHub address that files it.

A report goes to the project's GitHub issues. Nothing is sent by the
app itself: it builds an address for GitHub's "new issue" page with the
report already filled in, the browser opens it, and the person signs in
and clicks Submit. So the app holds no password or key, and the person
sees exactly what is sent before it goes.

No Qt here, so the tests can check every part directly.
"""

import getpass
import re
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlencode

ISSUE_URL = "https://github.com/{repo}/issues/new"
# GitHub refuses addresses longer than about 8,000 characters. Below
# this length the whole report goes in the address; above it, the log
# is left out of the address and the person pastes the full report.
MAX_URL_LENGTH = 7500
# How much of the log goes into a report: enough to show what led up
# to the problem, short enough to read before sending.
LOG_LINES = 40
TITLE_CHARS = 70
# Anything that looks like a home folder: "/home/jan/..." -> "~/..."
_HOME_FOLDER = re.compile(r"/home/[^/\s]+")


@dataclass(frozen=True)
class SystemFacts:
    """The facts about this computer that help find a problem.

    Nothing personal: no names, addresses or file contents.
    """

    app_version: str
    system: str          # e.g. "Kubuntu 26.04 LTS"
    desktop: str         # e.g. "KDE"
    python: str          # e.g. "3.13.7"
    qt: str              # e.g. "6.9.2"
    cards: tuple         # one line per card: name, driver, versions


@dataclass(frozen=True)
class ProblemReport:
    """Everything one report holds."""

    area: str            # where it is, in words: "Driver page"
    area_id: str         # where it is, for the developer: "area.driver"
    description: str     # what the person wrote
    frequency: str       # how often it happens, in words
    facts: SystemFacts
    error: str = ""      # the error the app caught, if there was one
    log: str = ""        # recent log lines, if the person agreed


@dataclass(frozen=True)
class Headings:
    """The report's headings, in the person's language (words file)."""

    where: str
    what: str
    how_often: str
    system: str
    error: str
    log: str


def scrub(text):
    """Remove personal details from text before it is shown or sent.

    The log and error messages can contain file paths, which hold the
    person's user name.

    Arguments:
    text -- any text

    Returns:
    The text with home folders written as "~" and the user name
    replaced by "<user>".
    """
    cleaned = _HOME_FOLDER.sub("~", text)
    user = getpass.getuser()
    # Short names like "jo" could appear inside ordinary words, so
    # only names of 3 or more letters are replaced.
    if len(user) >= 3:
        cleaned = cleaned.replace(user, "<user>")
    return cleaned


def recent_log(path, lines=LOG_LINES):
    """Read the last lines of a log file.

    Arguments:
    path -- the log file
    lines -- how many lines to keep

    Returns:
    The lines as one text, personal details removed; '' if the file
    can't be read.
    """
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            # A deque with maxlen keeps only the last lines while
            # reading, so a big log is never held in memory whole.
            tail = deque(handle, maxlen=lines)
    except OSError:
        return ""
    return scrub("".join(tail)).rstrip()


def report_title(report):
    """Make the issue's title.

    Arguments:
    report -- the ProblemReport

    Returns:
    "[Area] first line of the description", cut to TITLE_CHARS.
    """
    first_line = (report.description.strip().splitlines() or [""])[0]
    title = f"[{report.area}] {first_line}"
    if len(title) > TITLE_CHARS:
        title = title[:TITLE_CHARS - 1].rstrip() + "…"
    return title


def report_body(report, headings, with_log=True):
    """Write the report as the text of a GitHub issue (Markdown).

    Arguments:
    report -- the ProblemReport
    headings -- the Headings, in the person's language
    with_log -- False leaves the log out (for a shorter address)

    Returns:
    The text.
    """
    facts = report.facts
    system = [f"- GPU Dashboard {facts.app_version}",
              f"- {facts.system} ({facts.desktop})",
              f"- Python {facts.python}, Qt {facts.qt}"]
    system += [f"- {card}" for card in facts.cards]
    parts = [f"### {headings.where}\n{report.area} (`{report.area_id}`)",
             f"### {headings.what}\n{report.description.strip()}",
             f"### {headings.how_often}\n{report.frequency}",
             f"### {headings.system}\n" + "\n".join(system)]
    if report.error:
        parts.append(f"### {headings.error}\n```\n{report.error}\n```")
    if with_log and report.log:
        parts.append(f"### {headings.log}\n```\n{report.log}\n```")
    return "\n\n".join(parts) + "\n"


@dataclass(frozen=True)
class IssueLink:
    """The address that opens a filled-in GitHub issue."""

    url: str
    complete: bool       # False: the log didn't fit and must be pasted


def issue_link(repo, report, headings):
    """Build the address of a filled-in "new issue" page.

    Arguments:
    repo -- "owner/repository"
    report -- the ProblemReport
    headings -- the Headings

    Returns:
    An IssueLink. If the whole report makes the address too long, the
    log is left out of it and `complete` is False, so the person can
    paste the full report (copied for them) into the issue.
    """
    base = ISSUE_URL.format(repo=repo)
    title = report_title(report)
    url = base + "?" + urlencode(
        {"title": title, "body": report_body(report, headings)})
    if len(url) <= MAX_URL_LENGTH:
        return IssueLink(url, True)
    short = base + "?" + urlencode(
        {"title": title,
         "body": report_body(report, headings, with_log=False)})
    return IssueLink(short, False)


def log_file_lines(folder, name, lines=LOG_LINES):
    """Read the end of one of the app's log files.

    Arguments:
    folder -- the log folder
    name -- the file name, e.g. "gpu-dashboard.log"
    lines -- how many lines to keep

    Returns:
    The lines, personal details removed, or '' if there is no file.
    """
    return recent_log(Path(folder) / name, lines)
