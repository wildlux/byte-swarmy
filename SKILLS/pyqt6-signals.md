---
id: pyqt6-signals
title: PyQt6 window with custom signals and slots (single file)
keywords: segnali, segnale, signal, signals, pyqtsignal, slot, slots, custom signal, segnali custom, finestra con segnali
---
# Recipe: PyQt6 window with custom signals and slots

STEPS (follow in order):
1. Create project/main.py using the TEMPLATE below.
2. Replace ONLY the {{...}} placeholders.
3. Call lint_code("main.py") to verify it compiles.
4. done=true with a one-line result.

TEMPLATE (keep every line that has no {{...}} exactly as-is):
```python
import sys

from PyQt6.QtCore import pyqtSignal, pyqtSlot
from PyQt6.QtWidgets import (
    QApplication, QLabel, QLineEdit, QMainWindow, QPushButton,
    QVBoxLayout, QWidget,
)


class MainWindow(QMainWindow):
    # Custom signal: declares the event type (str).
    message_changed = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("{{ TITLE }}")

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)

        self.input = QLineEdit()
        self.input.setPlaceholderText("{{ PLACEHOLDER }}")
        layout.addWidget(self.input)

        self.button = QPushButton("{{ BUTTON TEXT }}")
        layout.addWidget(self.button)

        self.label = QLabel("{{ INITIAL TEXT }}")
        layout.addWidget(self.label)

        # Signal -> slot connection.
        self.button.clicked.connect(self.emit_message)
        self.message_changed.connect(self.on_message)

    def emit_message(self):
        self.message_changed.emit(self.input.text())

    @pyqtSlot(str)
    def on_message(self, text):
        self.label.setText(text)


def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
```

RULES:
- ONE file only: project/main.py. Standard library + PyQt6 only.
- ALWAYS declare custom signals as class attributes: `message_changed = pyqtSignal(str)`.
- ALWAYS connect signal to slot and decorate the slot with `@pyqtSlot(str)`.
- Use `app.exec()` — NEVER `app.exec_()`.
- Do NOT replace pyqtSignal with a plain method or a comment.

DONE WHEN:
- project/main.py contains `pyqtSignal` and a connected slot, and lint_code passes.
