"""VIEW: the "Report a problem" window, three short steps.

  1. Where is the problem?  Point at it, or choose from a list.
  2. What happened?         A few words, and how often.
  3. Check and send.        The exact report, then "Open on GitHub".

Back and Next move between the steps; Next only works once the step
is filled in, and a line under the buttons says what is missing.
Nothing is sent by the app: GitHub opens in the browser with the
report filled in, and the person clicks Submit there.
"""

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QDesktopServices, QFontDatabase
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QHBoxLayout, QListWidget,
    QListWidgetItem, QPlainTextEdit, QPushButton, QStackedWidget,
    QVBoxLayout, QWidget,
)

from .widgets import label, paragraph

STEPS = 3
SEND_STEP = STEPS - 1
# Where the chosen area's key is kept on each list entry.
KEY_ROLE = Qt.ItemDataRole.UserRole
# What is still missing on each step, when Next can't be pressed yet.
MISSING = ("report.missing.where", "report.missing.what", "")
# The description box's height, in lines of text.
DESCRIPTION_LINES = 6


class ReportDialog(QDialog):
    """The three-step report window."""

    def __init__(self, ui, vm, picker):
        """Build the window (hidden until open_report()).

        Arguments:
        ui -- the UiContext
        vm -- the ReportViewModel
        picker -- the AreaPicker over the main window
        """
        super().__init__(ui.dialogs.parent)
        self._ui = ui
        self._vm = vm
        self._picker = picker
        w = ui.words
        self.setWindowTitle(w.t("report.window_title"))
        self.setMinimumSize(ui.theme.size("report_width"),
                            ui.theme.size("report_height"))
        layout = QVBoxLayout(self)
        gap = ui.theme.size("gap")
        layout.setContentsMargins(gap, gap, gap, gap)
        layout.setSpacing(gap)
        self.step_label = label("", "secondary")
        layout.addWidget(self.step_label)
        # Shown on every step when the report carries a caught error.
        self.error_note = paragraph(ui, "secondary")
        layout.addWidget(self.error_note)
        self.steps = QStackedWidget()
        for step in (self._where_step(), self._what_step(),
                     self._send_step()):
            self.steps.addWidget(step)
        layout.addWidget(self.steps, 1)
        self.missing = label("", "secondary")
        layout.addWidget(self.missing)
        layout.addLayout(self._buttons())
        picker.picked.connect(self._on_picked)
        picker.cancelled.connect(self._back_from_picking)

    # ---- building the steps ------------------------------------------

    def _where_step(self):
        """Build step 1: where is the problem?

        Returns:
        The step's widget.
        """
        ui = self._ui
        w = ui.words
        step = QWidget()
        layout = QVBoxLayout(step)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(label(w.t("report.where.title"), "sectionTitle"))
        intro = paragraph(ui)
        intro.setText(w.t("report.where.intro"))
        layout.addWidget(intro)
        point = QPushButton(w.t("report.where.point"))
        point.setObjectName("primary")
        point.setToolTip(w.t("report.where.point_tip"))
        point.clicked.connect(self._start_picking)
        layout.addWidget(point)
        layout.addWidget(label(w.t("report.where.or_list")))
        self.area_list = QListWidget()
        for key, name in self._vm.areas():
            item = QListWidgetItem(name)
            item.setData(KEY_ROLE, key)
            self.area_list.addItem(item)
        self.area_list.currentItemChanged.connect(self._on_list_choice)
        layout.addWidget(self.area_list, 1)
        self.chosen = label("", "pill")
        layout.addWidget(self.chosen)
        return step

    def _what_step(self):
        """Build step 2: what happened?

        Returns:
        The step's widget.
        """
        ui = self._ui
        w = ui.words
        step = QWidget()
        layout = QVBoxLayout(step)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(label(w.t("report.what.title"), "sectionTitle"))
        intro = paragraph(ui)
        intro.setText(w.t("report.what.intro"))
        layout.addWidget(intro)
        self.description = QPlainTextEdit()
        self.description.setPlaceholderText(w.t("report.what.example"))
        self.description.setMinimumHeight(
            self.description.fontMetrics().lineSpacing() * DESCRIPTION_LINES)
        self.description.textChanged.connect(self._on_description)
        layout.addWidget(self.description, 1)
        row = QHBoxLayout()
        row.addWidget(label(w.t("report.what.how_often")))
        self.frequency = QComboBox()
        for key, words in self._vm.frequencies():
            self.frequency.addItem(words, key)
        self.frequency.currentIndexChanged.connect(self._on_frequency)
        row.addWidget(self.frequency)
        row.addStretch()
        layout.addLayout(row)
        return step

    def _send_step(self):
        """Build step 3: check exactly what will be sent.

        Returns:
        The step's widget.
        """
        ui = self._ui
        w = ui.words
        step = QWidget()
        layout = QVBoxLayout(step)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(label(w.t("report.send.title"), "sectionTitle"))
        intro = paragraph(ui)
        intro.setText(w.t("report.send.intro"))
        layout.addWidget(intro)
        self.include_log = QCheckBox(w.t("report.send.include_log"))
        self.include_log.toggled.connect(self._on_include_log)
        layout.addWidget(self.include_log)
        note = paragraph(ui, "secondary")
        note.setText(w.t("report.send.log_note"))
        layout.addWidget(note)
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        # A fixed-width font, so the log lines line up as in the file.
        self.preview.setFont(QFontDatabase.systemFont(
            QFontDatabase.SystemFont.FixedFont))
        layout.addWidget(self.preview, 1)
        how = paragraph(ui, "secondary")
        how.setText(w.t("report.send.how"))
        layout.addWidget(how)
        return step

    def _buttons(self):
        """Build the row of buttons under the steps.

        Returns:
        Its layout.
        """
        w = self._ui.words
        row = QHBoxLayout()
        self.copy_button = QPushButton(w.t("report.copy"))
        self.copy_button.setToolTip(w.t("report.copy_tip"))
        self.copy_button.clicked.connect(self._copy)
        row.addWidget(self.copy_button)
        row.addStretch()
        cancel = QPushButton(w.t("report.cancel"))
        cancel.clicked.connect(self.reject)
        self.back_button = QPushButton(w.t("report.back"))
        self.back_button.clicked.connect(lambda: self._go(-1))
        self.next_button = QPushButton(w.t("report.next"))
        self.next_button.setObjectName("primary")
        self.next_button.setDefault(True)
        self.next_button.clicked.connect(self._next)
        for button in (cancel, self.back_button, self.next_button):
            row.addWidget(button)
        return row

    # ---- opening -----------------------------------------------------

    def open_report(self, with_error=False):
        """Open the window for a new report.

        Arguments:
        with_error -- True attaches the error the app caught last (from
                      the "Report it" banner) and chooses its area
        """
        self._vm.reset()
        if with_error:
            self._vm.attach_latest_error()
        self.description.clear()
        self.frequency.setCurrentIndex(0)
        self.include_log.setChecked(self._vm.include_log)
        self._select_in_list(self._vm.area)
        # Straight to "what happened" when the area is already known.
        self.steps.setCurrentIndex(1 if self._vm.area else 0)
        self._refresh()
        self.show()
        self.raise_()
        self.activateWindow()

    # ---- moving between steps ----------------------------------------

    def _go(self, change):
        """Move to the previous or next step.

        Arguments:
        change -- -1 for back, +1 for next
        """
        index = self.steps.currentIndex() + change
        self.steps.setCurrentIndex(max(0, min(SEND_STEP, index)))
        if self.steps.currentIndex() == 1:
            self.description.setFocus()
        self._refresh()

    def _next(self):
        """Go to the next step, or open GitHub on the last one."""
        if not self._vm.can_continue(self.steps.currentIndex()):
            return
        if self.steps.currentIndex() == SEND_STEP:
            self._open_github()
        else:
            self._go(1)

    def _refresh(self):
        """Bring the labels, buttons and preview up to date."""
        w = self._ui.words
        step = self.steps.currentIndex()
        self.step_label.setText(w.t("report.step", step=step + 1,
                                    steps=STEPS))
        self.back_button.setEnabled(step > 0)
        ready = self._vm.can_continue(step)
        self.next_button.setEnabled(ready)
        self.next_button.setText(w.t("report.open_github")
                                 if step == SEND_STEP
                                 else w.t("report.next"))
        self.copy_button.setVisible(step == SEND_STEP)
        self.missing.setText("" if ready else w.t(MISSING[step]))
        self.chosen.setVisible(bool(self._vm.area))
        self.chosen.setText(w.t("report.where.chosen",
                                area=self._vm.area_name))
        self.error_note.setText(self._vm.error_summary)
        self.error_note.setVisible(bool(self._vm.error_summary))
        if step == SEND_STEP:
            self.preview.setPlainText(self._vm.preview())

    # ---- choosing the area -------------------------------------------

    def _start_picking(self):
        """Hide this window and let the person point at the problem."""
        self.hide()
        self._picker.start()

    def _on_picked(self, key):
        """Take the area the person pointed at, and go on.

        Arguments:
        key -- the area's key
        """
        self._vm.set_area(key)
        self._select_in_list(self._vm.area)
        self._back_from_picking()
        self._go(1)

    def _back_from_picking(self):
        """Show this window again after pointing (or cancelling)."""
        self.show()
        self.raise_()
        self.activateWindow()
        self._refresh()

    def _on_list_choice(self, item, _previous):
        """Take the area chosen in the list.

        Arguments:
        item -- the chosen list entry, or None
        _previous -- the entry chosen before (not needed)
        """
        if item is not None:
            self._vm.set_area(item.data(KEY_ROLE))
            self._refresh()

    def _select_in_list(self, key):
        """Show an area as chosen in the list.

        Arguments:
        key -- the area's key, or '' for none
        """
        self.area_list.blockSignals(True)
        self.area_list.setCurrentRow(-1)
        for row in range(self.area_list.count()):
            if self.area_list.item(row).data(KEY_ROLE) == key:
                self.area_list.setCurrentRow(row)
        self.area_list.blockSignals(False)

    # ---- the description and options ---------------------------------

    def _on_description(self):
        """Keep the description in the ViewModel as it is typed."""
        self._vm.description = self.description.toPlainText()
        self._refresh()

    def _on_frequency(self, index):
        """Keep the "how often" choice.

        Arguments:
        index -- the chosen entry
        """
        self._vm.frequency = self.frequency.itemData(index)

    def _on_include_log(self, on):
        """Keep the "include the log" choice and update the preview.

        Arguments:
        on -- True to include the recent log lines
        """
        self._vm.include_log = on
        self._refresh()

    # ---- sending -----------------------------------------------------

    def _copy(self):
        """Copy the whole report, for pasting anywhere."""
        QApplication.clipboard().setText(self._vm.preview())
        self.missing.setText(self._ui.words.t("report.copied"))

    def _open_github(self):
        """Open the filled-in issue in the browser and close the window.

        If the report is too long to fit in the address, the log is
        left out of it and the whole report is copied, so the person
        can paste it into the issue; the closing message says so.
        """
        w = self._ui.words
        link = self._vm.link()
        if link is None:
            self._copy()
            self._ui.dialogs.inform(w.t("report.window_title"),
                                    w.t("report.no_github"))
            return
        if not link.complete:
            QApplication.clipboard().setText(self._vm.preview())
        QDesktopServices.openUrl(QUrl(link.url))
        self.accept()
        done = "report.done" if link.complete else "report.done_paste"
        self._ui.dialogs.inform(w.t("report.window_title"), w.t(done))
