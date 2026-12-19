"""VIEWMODEL: the "Suggest a feature" window.

Holds what the person types and turns it into the text and the GitHub
address of a feature request. With the feedback relay set up it is sent
with no account needed (see FeedbackViewModel). The window only shows
this state.
"""

from .. import UPDATE_REPO, __version__
from ..models.suggestion import (
    Suggestion, SuggestionHeadings, suggestion_body, suggestion_link,
    suggestion_title,
)
from .feedback_viewmodel import FeedbackViewModel


class SuggestionViewModel:
    """State of one feature suggestion."""

    def __init__(self, context):
        """Start with an empty suggestion.

        Arguments:
        context -- the shared AppContext (for the words)
        """
        self._w = context.words
        self.sender = FeedbackViewModel()
        self.title = ""
        self.idea = ""
        self.reason = ""

    def reset(self):
        """Clear everything for a new suggestion."""
        self.title = ""
        self.idea = ""
        self.reason = ""

    @property
    def missing(self):
        """Say what still has to be filled in.

        Returns:
        A words key naming the missing part, or '' when it can be sent.
        """
        if not self.title.strip():
            return "suggest.missing.title"
        if not self.idea.strip():
            return "suggest.missing.idea"
        return ""

    def suggestion(self):
        """Put the suggestion together.

        Returns:
        The Suggestion, exactly as it will be sent.
        """
        return Suggestion(self.title, self.idea, self.reason, __version__)

    def preview(self):
        """Write the suggestion exactly as GitHub will receive it.

        Returns:
        The title, a blank line, then the text.
        """
        suggestion = self.suggestion()
        return (suggestion_title(suggestion) + "\n\n"
                + suggestion_body(suggestion, self._headings()))

    def issue_title(self):
        """Give the issue title for sending through the relay.

        Returns:
        The title.
        """
        return suggestion_title(self.suggestion())

    def issue_body(self):
        """Give the issue text for sending through the relay.

        Returns:
        The text.
        """
        return suggestion_body(self.suggestion(), self._headings())

    def link(self):
        """Build the address that opens the filled-in GitHub issue.

        Returns:
        An IssueLink, or None when the app has no GitHub project set.
        """
        if not UPDATE_REPO:
            return None
        return suggestion_link(UPDATE_REPO, self.suggestion(),
                               self._headings())

    def _headings(self):
        """Look up the suggestion's headings in the words file.

        Returns:
        The SuggestionHeadings.
        """
        w = self._w
        return SuggestionHeadings(w.t("suggest.h.idea"),
                                  w.t("suggest.h.reason"),
                                  w.t("suggest.h.version"))
