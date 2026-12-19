"""VIEW: the Panel widget card on the Settings page."""

from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QGridLayout, QHBoxLayout,
)

from ..models.panel import SYSTEM_FIGURES
from .widgets import Card, label, paragraph

# The figure boxes, in two groups: (words key of the group, which
# figures belong to it).
FIGURE_GROUPS = (("panel_settings.group_gpu", False),
                 ("panel_settings.group_system", True))
# Tick boxes per row within a group.
BOXES_PER_ROW = 3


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
        # Each group gets its own heading and rows of three boxes, so
        # nine boxes fit the narrowest window in every language.
        grid = QGridLayout()
        grid.setHorizontalSpacing(ui.theme.size("gap"))
        choices = self._panel.figure_choices()
        row = 0
        for group_key, system in FIGURE_GROUPS:
            group = label(w.t(group_key), "secondary")
            grid.addWidget(group, row, 0, 1, BOXES_PER_ROW)
            self._options.append(group)
            row += 1
            keys = [c for c in choices if (c[0] in SYSTEM_FIGURES) == system]
            for index, (key, title, chosen) in enumerate(keys):
                box = QCheckBox(title)
                box.setChecked(chosen)
                box.toggled.connect(
                    lambda on, k=key: self._panel.set_figure(k, on))
                grid.addWidget(box, row + index // BOXES_PER_ROW,
                               index % BOXES_PER_ROW)
                self._options.append(box)
            row += (len(keys) + BOXES_PER_ROW - 1) // BOXES_PER_ROW
        grid.setColumnStretch(BOXES_PER_ROW, 1)
        layout.addLayout(grid)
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
