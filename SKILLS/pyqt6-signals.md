---
id: pyqt6-signals
title: PyQt6 window with custom signals and slots (single file)
keywords: segnali, segnale, signal, signals, pyqtsignal, slot, slots, custom signal, segnali custom, finestra con segnali
---
# Recipe: PyQt6 custom signals and slots

STEPS: create project/main.py from TEMPLATE, replace only {{...}}, lint_code, done.

TEMPLATE:
```python
import sys
from PyQt6.QtCore import pyqtSignal, pyqtSlot
from PyQt6.QtWidgets import (
    QApplication, QLabel, QLineEdit, QMainWindow,
    QPushButton, QVBoxLayout, QWidget,
)

class MainWindow(QMainWindow):
    message_changed = pyqtSignal(str)  # custom signal

    def __init__(self):
        super().__init__()
        self.setWindowTitle("{{ TITLE }}")
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        self.input = QLineEdit()
        layout.addWidget(self.input)
        self.button = QPushButton("{{ BUTTON }}")
        layout.addWidget(self.button)
        self.label = QLabel("{{ LABEL }}")
        layout.addWidget(self.label)
        self.button.clicked.connect(self.emit_message)
        self.message_changed.connect(self.on_message)

    def emit_message(self):
        self.message_changed.emit(self.input.text())

    @pyqtSlot(str)
    def on_message(self, text):
        self.label.setText(text)

def main():
    app = QApplication(sys.argv)
    w = MainWindow()
    w.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
```
RULES: ONE file project/main.py. Keep `pyqtSignal` import+class attribute+emit+connect+@pyqtSlot. Use app.exec().
