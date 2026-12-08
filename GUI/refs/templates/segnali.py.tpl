"""PyQt6 template — signals and slots (E3 / py-gui-scaffold).

Copy and replace the values marked `# SLOT:`. Pattern: pyqtSignal declared
on the class, connect in __init__, no blocking logic in the constructor that
freezes the GUI. The signal is offscreen-testable without an event loop.
"""
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QLabel, QLineEdit, QVBoxLayout, QWidget


class LiveLabel(QWidget):
    """Show the typed text in real time (connected signals)."""

    # SLOT: tipo del segnale (str, int, ...)
    changed = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        # SLOT: placeholder del campo di testo
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Type here")
        self.label = QLabel("")
        layout = QVBoxLayout(self)
        layout.addWidget(self.edit)
        layout.addWidget(self.label)
        self.edit.textChanged.connect(self.changed.emit)
        self.changed.connect(self.label.setText)
