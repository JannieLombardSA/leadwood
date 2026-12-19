"""VIEW: what every view shares: the words, the theme and the dialogs."""

from dataclasses import dataclass

from PyQt6.QtWidgets import QMessageBox


class Dialogs:
    """The app's question and warning boxes, worded from the words file."""

    def __init__(self, words):
        """Set up the dialogs.

        Arguments:
        words -- the Words service
        """
        self._w = words
        # The window the boxes open over; set by MainWindow.
        self.parent = None

    def confirm(self, title_key, text):
        """Ask a yes-or-no question.

        Arguments:
        title_key -- the words key of the box's title
        text -- the question, already in words

        Returns:
        True if the person answered Yes.
        """
        answer = QMessageBox.question(self.parent, self._w.t(title_key),
                                      text)
        return answer == QMessageBox.StandardButton.Yes

    def inform(self, title, text):
        """Show a message with an OK button.

        Arguments:
        title -- the box's title, already in words
        text -- the message, already in words
        """
        QMessageBox.information(self.parent, title, text)

    def warn(self, title_key, text_key):
        """Show a warning box.

        Arguments:
        title_key -- the words key of the box's title
        text_key -- the words key of the warning
        """
        QMessageBox.warning(self.parent, self._w.t(title_key),
                            self._w.t(text_key))


@dataclass
class UiContext:
    """The shared pieces every view is built with."""

    words: object
    theme: object
    dialogs: Dialogs
