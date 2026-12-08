"""PyQt6 template — nested layout (E3 / py-gui-scaffold).

Copy and replace the values marked `# SLOT:`. Structure: root QVBoxLayout,
QFormLayout for the fields, QHBoxLayout for the buttons.
"""
from PyQt6.QtWidgets import (
    QFormLayout, QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

# SLOT: etichetta del campo
FIELD_LABEL = "Name"
# SLOT: testi dei pulsanti
OK_TEXT, CANCEL_TEXT = "OK", "Cancel"


def build_layout():
    """Return a QWidget with the complete layout hierarchy."""
    root = QWidget()
    main = QVBoxLayout(root)

    # QFormLayout creates the QLabel for FIELD_LABEL: do not duplicate it.
    form = QFormLayout()
    form.addRow(FIELD_LABEL, QLineEdit())
    main.addLayout(form)

    buttons = QHBoxLayout()
    buttons.addWidget(QPushButton(OK_TEXT))
    buttons.addWidget(QPushButton(CANCEL_TEXT))
    main.addLayout(buttons)
    return root
