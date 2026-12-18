"""VIEW: the Panel widget card on the Settings page."""

from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout,
)

from .widgets import Card, label, paragraph


class PanelCard(Card):
    """Switches the panel widget on and chooses what it shows."""

    def __init__(self, ui, panel):
        """Build the card.

        Arguments:
        ui -- the UiContext
        panel -- the PanelViewModel
        """
        super().__init__(ui)
        self._ui = ui
        self._panel = panel
        self._slots = []        # PCI slots, in the drop-down's order
        w = ui.words
        self.body.addWidget(label(w.t("panel_settings.title"),
                                  "sectionTitle"))
        note = paragraph(ui, "secondary")
        note.setText(panel.note)
        self.body.addWidget(note)
        enable = QCheckBox(w.t("panel_settings.enable"))
        enable.setChecked(panel.enabled)
        enable.toggled.connect(panel.set_enabled)
        self.body.addWidget(enable)
        self._options = []
        self._build_options()
        self._enable_options(panel.enabled)
        enable.toggled.connect(self._enable_options)
        self.status = paragraph(ui, "secondary")
        self.body.addWidget(self.status)
        panel.statusChanged.connect(self.status.setText)

    def _build_options(self):
        """Add the figure, card and start-at-login choices."""
        ui = self._ui
        w = ui.words
        layout = self.body
        self._options.append(label(w.t("panel_settings.figures")))
        layout.addWidget(self._options[-1])
        row = QHBoxLayout()
        row.setSpacing(ui.theme.size("gap"))
        for key, title, chosen in self._panel.figure_choices():
            box = QCheckBox(title)
            box.setChecked(chosen)
            box.toggled.connect(
                lambda on, k=key: self._panel.set_figure(k, on))
            row.addWidget(box)
            self._options.append(box)
        row.addStretch()
        layout.addLayout(row)
        card_row = QHBoxLayout()
        card_label = label(w.t("panel_settings.card"))
        card_row.addWidget(card_label)
        self.cards = QComboBox()
        self._options += [card_label, self.cards]
        self.cards.activated.connect(self._card_chosen)
        card_row.addWidget(self.cards)
        card_row.addStretch()
        layout.addLayout(card_row)
        if not self._panel.plasma:
            login = QCheckBox(w.t("panel_settings.login"))
            login.setChecked(self._panel.start_at_login)
            login.toggled.connect(self._panel.set_start_at_login)
            layout.addWidget(login)
            self._options.append(login)
        battery = paragraph(ui, "secondary")
        battery.setText(w.t("panel_settings.battery"))
        layout.addWidget(battery)

    def _enable_options(self, on):
        """Let the choices be changed only while the widget is on.

        Arguments:
        on -- True to allow changes
        """
        for widget in self._options:
            widget.setEnabled(on)

    def show_cards(self, choices):
        """Fill the card drop-down.

        Arguments:
        choices -- ((PCI slot, card name), ...); the list is only
                   rebuilt when the cards change, so a reading doesn't
                   reset an open drop-down
        """
        slots = [slot for slot, _ in choices]
        if slots == self._slots:
            return
        self._slots = slots
        self.cards.clear()
        for _, name in choices:
            self.cards.addItem(name)
        chosen = self._panel.config.card
        self.cards.setCurrentIndex(slots.index(chosen)
                                   if chosen in slots else 0)
        self.cards.setEnabled(self._panel.enabled and len(slots) > 1)

    def _card_chosen(self, index):
        """Pass the chosen card to the ViewModel.

        Arguments:
        index -- the drop-down entry chosen
        """
        if 0 <= index < len(self._slots):
            self._panel.set_card(self._slots[index])
