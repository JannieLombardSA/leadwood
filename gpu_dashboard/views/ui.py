"""VIEW: what every view shares: the words, the theme and the dialogs."""

from dataclasses import dataclass

from PyQt6.QtWidgets import QMessageBox


class Dialogs:
    """The app's question and warning boxes, worded from the words file."""

    def __init__(self, words):
        """Use `words` for the box titles and texts."""
        self._w = words
        self.parent = None

    def confirm(self, title_key, text):
        """Return True when the person answers Yes to `text`."""
        answer = QMessageBox.question(self.parent, self._w.t(title_key),
                                      text)
        return answer == QMessageBox.StandardButton.Yes

    def warn(self, title_key, text_key):
        """Show a warning box."""
        QMessageBox.warning(self.parent, self._w.t(title_key),
                            self._w.t(text_key))


@dataclass
class UiContext:
    """The shared pieces every view is built with."""

    words: object
    theme: object
    dialogs: Dialogs
