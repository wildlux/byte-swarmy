---
id: pyqt6-basics
title: PyQt6 basic app (single file)
keywords: pyqt6, qt, gui, finestra, window, widget, app, layout, QApplication, QMainWindow, QVBoxLayout, QLineEdit, QPushButton, QLabel, qthread, qthreadpool, thread
---
# Recipe: PyQt6 basic app (single file)

STEPS:
1. Create project/main.py from the TEMPLATE.
2. Replace ONLY the {{...}} placeholders; keep the structure.
3. done=true with a one-line result.

TEMPLATE (keep every line that has no {{...}} exactly as-is):
```python
import sys
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout,
    QLineEdit, QPushButton, QLabel,
)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("{{ TITLE }}")
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)

        self.input = QLineEdit()
        layout.addWidget(self.input)
        self.label = QLabel("{{ INITIAL TEXT }}")
        layout.addWidget(self.label)
        self.button = QPushButton("{{ BUTTON TEXT }}")
        self.button.clicked.connect(self.on_click)
        layout.addWidget(self.button)

    def on_click(self):
        self.label.setText(self.input.text() or "{{ EMPTY TEXT }}")


def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    print("{{ MARKER }}=ok")
    sys.exit(0)


if __name__ == "__main__":
    main()
```

RULES:
- ONE file: project/main.py. PyQt6 only.
- Import from PyQt6.QtWidgets; never PyQt5/PySide2.
- Keep QApplication + main guard; no threads/assets/styles.
- Replace every {{...}}; print the exact marker requested.
