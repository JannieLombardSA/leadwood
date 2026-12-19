"""VIEW: the "Suggest a feature" window.

One short page: a name for the idea, what it should do, and
(optionally) how it would help. "Open on GitHub" opens the browser with
the suggestion filled in; the person signs in and submits it there.
Nothing is sent by the app.
"""

from PyQt6.QtCore import QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QApplication, QDialog, QHBoxLayout, QLineEdit, QPlainTextEdit,
    QPushButton, QVBoxLayout,
)

from .widgets import label, paragraph

# The text boxes' heights, in lines of text.
IDEA_LINES = 6
REASON_LINES = 3


class SuggestionDialog(QDialog):
    """The feature suggestion window."""

    def __init__(self, ui, vm):
        """Build the window (hidden until open_suggestion()).

        Arguments:
        ui -- the UiContext
        vm -- the SuggestionViewModel
        """
        super().__init__(ui.dialogs.parent)
        self._ui = ui
        self._vm = vm
        w = ui.words
        self.setWindowTitle(w.t("suggest.window_title"))
        self.setMinimumWidth(ui.theme.size("report_width"))
        layout = QVBoxLayout(self)
        gap = ui.theme.size("gap")
        layout.setContentsMargins(gap, gap, gap, gap)
        layout.setSpacing(gap)
        intro = paragraph(ui, "secondary")
        intro.setText(w.t("suggest.intro"))
        layout.addWidget(intro)
        self.title_box = QLineEdit()
        self.title_box.setPlaceholderText(w.t("suggest.title_example"))
        self.idea_box = self._text_box("suggest.idea_example", IDEA_LINES)
        self.reason_box = self._text_box("suggest.reason_example",
                                         REASON_LINES)
        for key, box in (("suggest.title", self.title_box),
                         ("suggest.idea", self.idea_box),
                         ("suggest.reason", self.reason_box)):
            layout.addWidget(label(w.t(key)))
            layout.addWidget(box)
        how = paragraph(ui, "secondary")
        how.setText(w.t("suggest.how"))
        layout.addWidget(how)
        self.missing = label("", "secondary")
        layout.addWidget(self.missing)
        layout.addLayout(self._buttons())
        self.title_box.textChanged.connect(self._on_change)
        self.idea_box.textChanged.connect(self._on_change)
        self.reason_box.textChanged.connect(self._on_change)

    def _text_box(self, example_key, lines):
        """Make one of the larger text boxes.

        Arguments:
        example_key -- words key of the grey example text inside it
        lines -- its height in lines of text

        Returns:
        The box.
        """
        box = QPlainTextEdit()
        box.setPlaceholderText(self._ui.words.t(example_key))
        # Height of the given number of lines, plus the frame.
        box.setFixedHeight(box.fontMetrics().lineSpacing() * lines
                           + 2 * box.frameWidth() + 8)
        return box

    def _buttons(self):
        """Build the row of buttons.

        Returns:
        Its layout.
        """
        w = self._ui.words
        row = QHBoxLayout()
        copy = QPushButton(w.t("suggest.copy"))
        copy.setToolTip(w.t("suggest.copy_tip"))
        copy.clicked.connect(self._copy)
        row.addWidget(copy)
        row.addStretch()
        cancel = QPushButton(w.t("report.cancel"))
        cancel.clicked.connect(self.reject)
        self.send_button = QPushButton(w.t("report.open_github"))
        self.send_button.setObjectName("primary")
        self.send_button.setDefault(True)
        self.send_button.clicked.connect(self._open_github)
        row.addWidget(cancel)
        row.addWidget(self.send_button)
        return row

    def open_suggestion(self):
        """Open the window for a new suggestion."""
        self._vm.reset()
        for box in (self.title_box, self.idea_box, self.reason_box):
            box.clear()
        self._on_change()
        self.title_box.setFocus()
        self.show()
        self.raise_()

    def _on_change(self):
        """Keep the typed text in the ViewModel and update the button."""
        self._vm.title = self.title_box.text()
        self._vm.idea = self.idea_box.toPlainText()
        self._vm.reason = self.reason_box.toPlainText()
        missing = self._vm.missing
        self.send_button.setEnabled(not missing)
        self.missing.setText(self._ui.words.t(missing) if missing else "")

    def _copy(self):
        """Copy the whole suggestion, for pasting anywhere."""
        QApplication.clipboard().setText(self._vm.preview())
        self.missing.setText(self._ui.words.t("report.copied"))

    def _open_github(self):
        """Open the filled-in issue in the browser and close the window."""
        w = self._ui.words
        link = self._vm.link()
        if link is None:
            self._copy()
            self._ui.dialogs.inform(w.t("suggest.window_title"),
                                    w.t("report.no_github"))
            return
        if not link.complete:
            QApplication.clipboard().setText(self._vm.preview())
        QDesktopServices.openUrl(QUrl(link.url))
        self.accept()
        done = "suggest.done" if link.complete else "report.done_paste"
        self._ui.dialogs.inform(w.t("suggest.window_title"), w.t(done))
