"""Tests for sending feedback through the relay."""

import io
import json
import tempfile
import unittest
from pathlib import Path

from gpu_dashboard.models.feedback import (
    PROBLEM, FeedbackError, FeedbackSender, load_relay_url,
)

MESSAGE = {"body": "Text", "version": "0.3.7"}


def fake_opener(answer, sent=None):
    """Make an opener that answers like the relay would.

    Arguments:
    answer -- the bytes to answer with, or an OSError to raise
    sent -- a list that receives each request, to check what was sent

    Returns:
    A function that stands in for urllib's urlopen.
    """
    def opener(request, timeout):
        """Answer one request.

        Arguments:
        request -- the Request the sender built
        timeout -- seconds (ignored)

        Returns:
        A file-like answer.
        """
        if sent is not None:
            sent.append(request)
        if isinstance(answer, OSError):
            raise answer
        return io.BytesIO(answer)
    return opener


class FeedbackSenderTests(unittest.TestCase):
    """What is sent, and how answers are read."""

    def test_sends_json_and_returns_issue_address(self):
        """A good answer gives the issue's address."""
        sent = []
        answer = json.dumps({"ok": True, "url": "https://x/1"}).encode()
        sender = FeedbackSender("https://relay", fake_opener(answer, sent))
        self.assertEqual(sender.send(PROBLEM, "Title", MESSAGE),
                         "https://x/1")
        posted = json.loads(sent[0].data)
        self.assertEqual(posted, {"kind": "problem", "title": "Title",
                                  "body": "Text", "version": "0.3.7"})

    def test_refusal_gives_its_reason(self):
        """The relay's reason code comes back in the error."""
        answer = json.dumps({"ok": False, "error": "busy"}).encode()
        sender = FeedbackSender("https://relay", fake_opener(answer))
        with self.assertRaisesRegex(FeedbackError, "busy"):
            sender.send(PROBLEM, "Title", MESSAGE)

    def test_no_network(self):
        """A network failure becomes the "network" reason."""
        sender = FeedbackSender("https://relay",
                                fake_opener(OSError("down")))
        with self.assertRaisesRegex(FeedbackError, "network"):
            sender.send(PROBLEM, "Title", MESSAGE)

    def test_only_https_addresses_are_used(self):
        """An http or empty address means "not set up"."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "feedback.json"
            path.write_text('{"relay_url": "http://insecure"}')
            self.assertEqual(load_relay_url(path), "")
            path.write_text('{"relay_url": "https://script.google.com/x"}')
            self.assertEqual(load_relay_url(path),
                             "https://script.google.com/x")


if __name__ == "__main__":
    unittest.main()
