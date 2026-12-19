"""MODEL: a feature suggestion and the GitHub address that files it.

Suggestions go to the project's GitHub issues, the same way problem
reports do: the app builds the address of GitHub's "new issue" page
with the suggestion filled in, the browser opens it, and the person
signs in and submits it. The app sends nothing itself.

No Qt here, so the tests can check every part directly.
"""

from dataclasses import dataclass
from urllib.parse import urlencode

from .problem_report import (
    ISSUE_URL, MAX_URL_LENGTH as MAX_LENGTH, TITLE_CHARS, IssueLink, scrub,
)

# GitHub's usual label for a feature request. GitHub only applies it
# when the person may label issues; for everyone else it is ignored and
# the project owner labels it.
SUGGESTION_LABEL = "enhancement"


@dataclass(frozen=True)
class Suggestion:
    """What the person typed, plus the app version it was made in."""

    title: str           # a short name for the idea
    idea: str            # what the new feature should do
    reason: str          # how it would help them (may be empty)
    version: str         # the app version, e.g. "0.3.6"


@dataclass(frozen=True)
class SuggestionHeadings:
    """The suggestion's headings, from the words file."""

    idea: str
    reason: str
    version: str


def suggestion_title(suggestion):
    """Make the issue title.

    Arguments:
    suggestion -- the Suggestion

    Returns:
    The title on one line, cut to TITLE_CHARS characters.
    """
    title = " ".join(suggestion.title.split())
    return title[:TITLE_CHARS]


def suggestion_body(suggestion, headings):
    """Write the issue text in Markdown.

    Arguments:
    suggestion -- the Suggestion
    headings -- the SuggestionHeadings

    Returns:
    The text, with personal folder names removed.
    """
    parts = [f"### {headings.idea}\n\n{suggestion.idea.strip()}"]
    # The reason is optional; leave the heading out when it is empty.
    if suggestion.reason.strip():
        parts.append(f"### {headings.reason}\n\n{suggestion.reason.strip()}")
    parts.append(f"### {headings.version}\n\n{suggestion.version}")
    return scrub("\n\n".join(parts) + "\n")


def suggestion_link(repo, suggestion, headings):
    """Build the address of a filled-in "new issue" page.

    Arguments:
    repo -- "owner/repository"
    suggestion -- the Suggestion
    headings -- the SuggestionHeadings

    Returns:
    An IssueLink. A suggestion is typed by hand, so it nearly always
    fits; if it doesn't, `complete` is False and the person pastes it.
    """
    base = ISSUE_URL.format(repo=repo)
    title = suggestion_title(suggestion)
    url = base + "?" + urlencode(
        {"title": title, "labels": SUGGESTION_LABEL,
         "body": suggestion_body(suggestion, headings)})
    if len(url) <= MAX_LENGTH:
        return IssueLink(url, True)
    short = base + "?" + urlencode(
        {"title": title, "labels": SUGGESTION_LABEL})
    return IssueLink(short, False)
