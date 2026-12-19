"""VIEW: the processor power card on the Settings page.

Lets the person change the "Don't ask for my password again" choice
later, or remove the power reader from the system altogether. Both
change system files, so the desktop asks for the password.
"""

from PyQt6.QtWidgets import QCheckBox, QHBoxLayout, QPushButton

from .widgets import Card, label, mark_area, paragraph


class PowerCard(Card):
    """The "Processor power draw" settings."""

    def __init__(self, ui, power):
        """Build the card.

        Arguments:
        ui -- the UiContext
        power -- the PowerViewModel
        """
        super().__init__(ui)
        w = ui.words
        mark_area(self, "area.tile.cpu_power")
        self.body.addWidget(label(w.t("power_settings.title"),
                                  "sectionTitle"))
        note = paragraph(ui, "secondary")
        note.setText(w.t("power_settings.note"))
        self.body.addWidget(note)
        self.never_ask = QCheckBox(w.t("power_dialog.never_ask"))
        self.never_ask.setChecked(power.never_ask)
        # "clicked" (not "toggled"): only the person's own click
        # changes the rule; setting the box back after a cancelled
        # password must not start another change.
        self.never_ask.clicked.connect(self._change)
        self.body.addWidget(self.never_ask)
        risk = paragraph(ui, "secondary")
        risk.setText(w.t("power_dialog.risk"))
        self.body.addWidget(risk)
        row = QHBoxLayout()
        row.addStretch()
        remove = QPushButton(w.t("power_settings.remove"))
        remove.setToolTip(w.t("power_settings.remove_tip"))
        remove.clicked.connect(self._remove)
        row.addWidget(remove)
        self.body.addLayout(row)
        self.status = paragraph(ui, "secondary")
        self.body.addWidget(self.status)
        power.settingStatus.connect(self._show_status)
        self._power = power
        self._words = w
        self.setEnabled(power.supported)

    def _change(self, on):
        """Change the "don't ask again" choice (asks the password).

        Arguments:
        on -- the box's new state
        """
        self.status.setText(self._words.t("power_settings.working"))
        self._power.set_never_ask(on)

    def _remove(self):
        """Remove the power reader from the system (asks the password)."""
        self.status.setText(self._words.t("power_settings.working"))
        self._power.remove()

    def _show_status(self, text):
        """Show how a change went, and keep the box truthful.

        Arguments:
        text -- the words to show
        """
        self.status.setText(text)
        self.never_ask.setChecked(self._power.never_ask)
