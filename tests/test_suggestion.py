"""Tests for feature suggestions."""

import unittest
from urllib.parse import parse_qs, urlparse

from gpu_dashboard.models.suggestion import (
    Suggestion, SuggestionHeadings, suggestion_body, suggestion_link,
    suggestion_title,
)

HEADINGS = SuggestionHeadings("What", "Why", "Version")


class SuggestionTests(unittest.TestCase):
    """The text and address of a feature request."""

    def test_link_is_labelled_and_filled_in(self):
        """The address carries the title, text and the feature label."""
        idea = Suggestion("Fahrenheit", "Show °F", "", "0.3.6")
        link = suggestion_link("owner/repo", idea, HEADINGS)
        query = parse_qs(urlparse(link.url).query)
        self.assertTrue(link.complete)
        self.assertEqual(query["title"], ["Fahrenheit"])
        self.assertEqual(query["labels"], ["enhancement"])
        self.assertIn("Show °F", query["body"][0])

    def test_empty_reason_is_left_out(self):
        """No "Why" heading when the person gave no reason."""
        body = suggestion_body(Suggestion("A", "B", " ", "1"), HEADINGS)
        self.assertNotIn("Why", body)

    def test_title_is_one_short_line(self):
        """Line breaks go and long titles are cut."""
        title = suggestion_title(Suggestion("a\nb" + "x" * 99, "", "", ""))
        self.assertNotIn("\n", title)
        self.assertLessEqual(len(title), 70)

    def test_home_folder_removed(self):
        """Personal folder names are scrubbed from the text."""
        body = suggestion_body(
            Suggestion("A", "/home/jan/file", "", "1"), HEADINGS)
        self.assertNotIn("/home/jan", body)


if __name__ == "__main__":
    unittest.main()
