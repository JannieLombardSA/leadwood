"""VIEW: the window that explains the power password before asking.

The desktop's own password window says little, so this one comes
first: why a password is needed, what "Don't ask for my password
again" allows, and what risk that leaves. Nothing is asked until the
person clicks Continue.
"""

from PyQt6.QtWidgets import (
    QCheckBox, QDialog, QHBoxLayout, QPushButton, QVBoxLayout,
)

from .widgets import label, paragraph


def ask_power_permission(ui, never_ask):
    """Explain the password and let the person choose.

    Arguments:
    ui -- the UiContext
    never_ask -- the current "don't ask again" choice, pre-ticked

    Returns:
    None when the person cancelled; otherwise their "Don't ask for my
    password again" choice (True or False).
    """
    w = ui.words
    dialog = QDialog(ui.dialogs.parent)
    dialog.setWindowTitle(w.t("power_dialog.title"))
    dialog.setMinimumWidth(ui.theme.size("report_width"))
    layout = QVBoxLayout(dialog)
    gap = ui.theme.size("gap")
    layout.setContentsMargins(gap, gap, gap, gap)
    layout.setSpacing(gap)
    layout.addWidget(label(w.t("power_dialog.heading"), "sectionTitle"))
    for key in ("power_dialog.why", "power_dialog.how"):
        text = paragraph(ui)
        text.setText(w.t(key))
        layout.addWidget(text)
    never = QCheckBox(w.t("power_dialog.never_ask"))
    never.setChecked(never_ask)
    layout.addWidget(never)
    risk = paragraph(ui, "secondary")
    risk.setText(w.t("power_dialog.risk"))
    layout.addWidget(risk)
    buttons = QHBoxLayout()
    buttons.addStretch()
    cancel = QPushButton(w.t("report.cancel"))
    cancel.clicked.connect(dialog.reject)
    go = QPushButton(w.t("power_dialog.continue"))
    go.setObjectName("primary")
    go.setDefault(True)
    go.clicked.connect(dialog.accept)
    buttons.addWidget(cancel)
    buttons.addWidget(go)
    layout.addLayout(buttons)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return None
    return never.isChecked()
