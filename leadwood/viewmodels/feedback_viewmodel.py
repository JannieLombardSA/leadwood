"""VIEWMODEL: sending a report or suggestion in the background.

Shared by "Report a problem" and "Suggest a feature". When the feedback
relay is set up, the text is sent straight away with no account; the
windows then show a Send button. When it isn't, they fall back to
opening a filled-in GitHub issue in the browser.
"""

from PyQt6.QtCore import QObject, pyqtSignal

from .. import __version__
from ..models.feedback import FeedbackError, FeedbackSender, load_relay_url
from .jobs import Background

# What to tell the person for each refusal: a words key per reason
# code; anything else gets the general one.
FAILURE_WORDS = {"network": "send.failed.network",
                 "busy": "send.failed.busy"}
GENERAL_FAILURE = "send.failed.other"


class FeedbackViewModel(QObject):
    """Sends one message at a time and reports how it went."""

    # (True, issue address) when sent; (False, words key) when not.
    finished = pyqtSignal(bool, str)

    def __init__(self, relay_url=None):
        """Set up sending.

        Arguments:
        relay_url -- the relay's address; by default read from
                     resources/feedback/feedback.json
        """
        super().__init__()
        url = load_relay_url() if relay_url is None else relay_url
        self._sender = FeedbackSender(url) if url else None
        self._background = Background()
        self.busy = False

    @property
    def available(self):
        """Say whether sending without an account is set up.

        Returns:
        True when there is a relay to send to.
        """
        return self._sender is not None

    def send(self, kind, title, body):
        """Start sending in the background; `finished` says how it went.

        Arguments:
        kind -- "problem" or "suggestion"
        title -- the issue title
        body -- the issue text
        """
        if self.busy or not self.available:
            return
        self.busy = True
        message = {"body": body, "version": __version__}
        self._background.run(
            lambda: self._sender.send(kind, title, message), self._on_sent)

    def _on_sent(self, result):
        """Pass the outcome on to the window.

        Arguments:
        result -- the issue address, or the Exception sending raised
        """
        self.busy = False
        if isinstance(result, FeedbackError):
            self.finished.emit(False, FAILURE_WORDS.get(str(result),
                                                        GENERAL_FAILURE))
        elif isinstance(result, Exception):
            self.finished.emit(False, GENERAL_FAILURE)
        else:
            self.finished.emit(True, result)
