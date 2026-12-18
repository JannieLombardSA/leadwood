"""VIEW – the window. It only shows what the ViewModel gives it and passes
button clicks back. No hardware or driver logic lives here.
"""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
    QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from .. import APP_NAME
from ..viewmodels.main_viewmodel import DriverPanel, GpuCard, MainViewModel


def _value_label() -> QLabel:
    label = QLabel()
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


class CardWidget(QGroupBox):
    """Shows one GpuCard. Updates values in place so it doesn't flicker."""

    def __init__(self, card: GpuCard):
        super().__init__(card.title)
        self._form = QFormLayout(self)
        self._labels: dict[str, QLabel] = {}
        self.layout_key = tuple(label for label, _ in card.rows)
        for label, _ in card.rows:
            value = _value_label()
            self._form.addRow(f"{label}:", value)
            self._labels[label] = value
        self.show_card(card)

    def show_card(self, card: GpuCard):
        for label, value in card.rows:
            self._labels[label].setText(value)


class MainWindow(QMainWindow):
    def __init__(self, vm: MainViewModel):
        super().__init__()
        self.vm = vm
        self.setWindowTitle(APP_NAME)
        self.resize(620, 800)
        self._card_widgets: list[CardWidget] = []
        self._build()
        self._bind()

    # ---- layout ----------------------------------------------------------

    def _build(self):
        central = QWidget()
        root = QVBoxLayout(central)

        heading = QLabel("Your NVIDIA graphics")
        font = heading.font()
        font.setPointSize(font.pointSize() + 4)
        font.setBold(True)
        heading.setFont(font)
        root.addWidget(heading)

        self.cards_area = QWidget()
        self.cards_layout = QVBoxLayout(self.cards_area)
        self.cards_layout.setContentsMargins(0, 0, 0, 0)
        self.no_cards_label = QLabel("Looking for NVIDIA cards…")
        self.cards_layout.addWidget(self.no_cards_label)
        self.cards_layout.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.cards_area)
        root.addWidget(scroll, stretch=3)

        self.live_box = QCheckBox("Live figures (temperature, load, power) – "
                                  "on laptops this keeps the NVIDIA chip awake")
        self.live_box.setChecked(self.vm.live_figures)
        root.addWidget(self.live_box)

        driver_box = QGroupBox("Driver")
        form = QFormLayout(driver_box)
        self.system_lbl, self.method_lbl, self.sb_lbl = _value_label(), _value_label(), _value_label()
        self.installed_lbl, self.available_lbl = _value_label(), _value_label()
        self.recommended_lbl, self.status_lbl = _value_label(), _value_label()
        form.addRow("System:", self.system_lbl)
        form.addRow("Update method:", self.method_lbl)
        form.addRow("Secure Boot:", self.sb_lbl)
        form.addRow("Installed:", self.installed_lbl)
        form.addRow("Newest available:", self.available_lbl)
        form.addRow("Recommended:", self.recommended_lbl)
        form.addRow(self.status_lbl)
        root.addWidget(driver_box)

        buttons = QHBoxLayout()
        self.refresh_btn = QPushButton("Refresh")
        self.check_btn = QPushButton("Check for updates")
        self.update_btn = QPushButton("Update driver")
        self.update_btn.setEnabled(False)
        for button in (self.refresh_btn, self.check_btn, self.update_btn):
            buttons.addWidget(button)
        root.addLayout(buttons)

        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(5000)
        self.log.setPlaceholderText("The progress of a driver update shows here.")
        root.addWidget(self.log, stretch=2)

        self.setCentralWidget(central)

    # ---- binding to the ViewModel -----------------------------------------

    def _bind(self):
        vm = self.vm
        vm.cardsChanged.connect(self._show_cards)
        vm.driverChanged.connect(self._show_driver)
        vm.statusChanged.connect(self.status_lbl.setText)
        vm.canUpdateChanged.connect(self.update_btn.setEnabled)
        vm.updatingChanged.connect(self._on_updating)
        vm.checkingChanged.connect(lambda busy: self.check_btn.setEnabled(not busy))
        vm.logCleared.connect(self.log.clear)
        vm.logAppended.connect(self._append_log)
        vm.restartSuggested.connect(self._ask_restart)

        self.refresh_btn.clicked.connect(vm.refresh)
        self.check_btn.clicked.connect(vm.check_for_updates)
        self.update_btn.clicked.connect(self._confirm_update)
        self.live_box.toggled.connect(vm.set_live_figures)

    def _show_cards(self, cards: list[GpuCard]):
        self.no_cards_label.setVisible(not cards)
        if not cards:
            self.no_cards_label.setText("No NVIDIA graphics card found in this computer.")
        same_shape = (len(cards) == len(self._card_widgets) and all(
            w.layout_key == tuple(l for l, _ in c.rows)
            for w, c in zip(self._card_widgets, cards)))
        if same_shape:
            for widget, card in zip(self._card_widgets, cards):
                widget.show_card(card)
            return
        for widget in self._card_widgets:
            widget.deleteLater()
        self._card_widgets = [CardWidget(card) for card in cards]
        for i, widget in enumerate(self._card_widgets):
            self.cards_layout.insertWidget(i + 1, widget)

    def _show_driver(self, panel: DriverPanel):
        self.system_lbl.setText(panel.system)
        self.method_lbl.setText(panel.method)
        self.sb_lbl.setText(panel.secure_boot)
        self.installed_lbl.setText(panel.installed)
        self.available_lbl.setText(panel.available)
        self.recommended_lbl.setText(panel.recommended)

    def _append_log(self, text: str):
        self.log.appendPlainText(text.rstrip("\n"))

    def _on_updating(self, updating: bool):
        self.refresh_btn.setEnabled(not updating)
        self.check_btn.setEnabled(not updating)

    def _confirm_update(self):
        question = self.vm.update_confirmation()
        if question is None:
            return
        answer = QMessageBox.question(self, "Update driver", question)
        if answer == QMessageBox.StandardButton.Yes:
            self.vm.start_update()

    def _ask_restart(self):
        answer = QMessageBox.question(self, "Restart?", "The driver is updated.\n\nRestart now?")
        if answer == QMessageBox.StandardButton.Yes:
            self.vm.restart_computer()

    def closeEvent(self, event):
        # Closing mid-update could leave the system half-updated.
        if self.vm.is_updating:
            QMessageBox.warning(self, "Please wait",
                                "A driver update is still running. Wait for it to finish.")
            event.ignore()
        else:
            event.accept()
