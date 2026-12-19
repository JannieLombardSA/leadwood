"""MODEL: sending a report or suggestion without a GitHub account.

The app posts the text to the project's feedback relay, a small Google
Apps Script web app (relay/feedback-relay.gs) that creates the GitHub
issue with the project owner's key. The key stays in the relay; the
app only knows the relay's address, kept in
resources/feedback/feedback.json. With no address there, sending is
not available and the app opens GitHub in the browser instead.

No Qt here, so the tests can check every part directly.
"""

import json
import urllib.request
from pathlib import Path

FEEDBACK_FILE = (Path(__file__).resolve().parent.parent / "resources"
                 / "feedback" / "feedback.json")
# The two kinds the relay accepts; it chooses the GitHub label itself.
PROBLEM = "problem"
SUGGESTION = "suggestion"
# Seconds to wait for the relay; Apps Script can take a few seconds to
# wake up when it hasn't been used for a while.
SEND_TIMEOUT = 30
# Only an https address is ever used, so the text can't travel in the
# clear.
HTTPS = "https://"


class FeedbackError(Exception):
    """The relay could not be reached, or refused the message.

    The text is a reason code: "network", "answer", or the relay's own
    code ("busy", "github", "title", ...).
    """


def load_relay_url(path=FEEDBACK_FILE):
    """Read the relay's address.

    Arguments:
    path -- the feedback file (tests pass their own)

    Returns:
    The https address, or '' when none is set (or the file is
    unreadable), which means "open GitHub in the browser instead".
    """
    try:
        with open(path, encoding="utf-8") as handle:
            url = str(json.load(handle).get("relay_url", "")).strip()
    except (OSError, ValueError, AttributeError):
        return ""
    return url if url.startswith(HTTPS) else ""


class FeedbackSender:
    """Posts one message to the relay and reads its answer."""

    def __init__(self, relay_url, opener=urllib.request.urlopen):
        """Set up the sender.

        Arguments:
        relay_url -- the relay's https address
        opener -- opens a request (tests pass a fake one)
        """
        self._url = relay_url
        self._open = opener

    def send(self, kind, title, message):
        """Send one report or suggestion.

        Arguments:
        kind -- PROBLEM or SUGGESTION
        title -- the issue title
        message -- a dict with "body" (the issue text) and "version"
                   (the app version)

        Returns:
        The web address of the GitHub issue that was created.

        Raises FeedbackError when it could not be sent.
        """
        data = json.dumps({"kind": kind, "title": title,
                           "body": message["body"],
                           "version": message["version"]}).encode()
        # Apps Script answers a POST with a redirect to the reply;
        # urlopen follows it, fetching the reply with a GET.
        request = urllib.request.Request(
            self._url, data=data, method="POST",
            headers={"Content-Type": "application/json"})
        try:
            with self._open(request, timeout=SEND_TIMEOUT) as response:
                answer = json.loads(response.read())
        except OSError as error:
            raise FeedbackError("network") from error
        except ValueError as error:
            raise FeedbackError("answer") from error
        if not isinstance(answer, dict) or not answer.get("ok"):
            reason = answer.get("error") if isinstance(answer, dict) else ""
            raise FeedbackError(str(reason or "answer"))
        return str(answer.get("url", ""))
