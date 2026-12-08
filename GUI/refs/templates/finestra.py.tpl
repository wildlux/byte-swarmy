"""PyQt6 template — minimal window (E3 / py-gui-scaffold).

Copy and replace the values marked `# SLOT:`. Do not invent new APIs:
verify every symbol with `api_lookup('PyQt6.QtWidgets', symbol,
strict=True)` before using it. No timestamp: the template is deterministic.
"""
# SLOT: titolo della finestra
TITLE = "Title"
# SLOT: dimensioni iniziali (larghezza, altezza)
WIDTH, HEIGHT = 640, 480

from PyQt6.QtWidgets import QApplication, QLabel, QMainWindow


def build_window():
    """Build the window without showing it (offscreen-testable)."""
    win = QMainWindow()
    win.setWindowTitle(TITLE)
    win.resize(WIDTH, HEIGHT)
    win.setCentralWidget(QLabel(TITLE))
    return win


if __name__ == "__main__":
    app = QApplication([])
    window = build_window()
    window.show()
    app.exec()
