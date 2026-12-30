from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTextEdit, QMessageBox
)


class VoiceInputDialog(QDialog):
    """Dialog semplice per dettatura via TinyASR (demo locale/browser)."""

    def __init__(self, parent=None, on_create_task=None):
        super().__init__(parent)
        self._on_create_task = on_create_task
        self.setWindowTitle("Voice input (TinyASR)")
        self.resize(760, 460)
        layout = QVBoxLayout(self)

        info = QLabel(
            "1) Apri TinyASR (locale se presente, altrimenti demo online)\n"
            "2) Detta il testo e copia la trascrizione\n"
            "3) Incolla qui sotto e premi 'Usa come task'"
        )
        info.setWordWrap(True)
        layout.addWidget(info)

        row = QHBoxLayout()
        self.btn_open = QPushButton("🎙️ Apri TinyASR")
        self.btn_open.clicked.connect(self._open_demo)
        row.addWidget(self.btn_open)
        row.addStretch(1)
        layout.addLayout(row)

        self.text = QTextEdit()
        self.text.setPlaceholderText("Incolla qui la trascrizione...")
        layout.addWidget(self.text, 1)

        actions = QHBoxLayout()
        self.btn_copy = QPushButton("Copia")
        self.btn_copy.clicked.connect(self._copy)
        self.btn_use = QPushButton("Invia al prompt")
        self.btn_use.clicked.connect(self._use_as_task)
        close = QPushButton("Chiudi")
        close.clicked.connect(self.close)
        actions.addWidget(self.btn_copy)
        actions.addStretch(1)
        actions.addWidget(self.btn_use)
        actions.addWidget(close)
        layout.addLayout(actions)

    def _demo_url(self):
        local = Path(__file__).resolve().parents[1] / "PATCH_chiedere" / "tinyasr" / "web" / "index.html"
        if local.exists():
            return QUrl.fromLocalFile(str(local)), True
        return QUrl("https://dkaraush.github.io/tinyasr/web/"), False

    def _open_demo(self):
        url, is_local = self._demo_url()
        QDesktopServices.openUrl(url)
        msg = "Demo TinyASR locale aperta." if is_local else "Demo TinyASR online aperta (fallback)."
        if self.parent() and hasattr(self.parent(), "_status"):
            self.parent()._status(msg)

    def _copy(self):
        from PyQt6.QtWidgets import QApplication
        QApplication.clipboard().setText(self.text.toPlainText())
        if self.parent() and hasattr(self.parent(), "_status"):
            self.parent()._status("Trascrizione copiata")

    def _use_as_task(self):
        txt = (self.text.toPlainText() or "").strip()
        if not txt:
            QMessageBox.warning(self, "Voice input", "Nessuna trascrizione.")
            return
        if callable(self._on_create_task):
            self._on_create_task(txt)
            self.accept()
            return
        QMessageBox.information(self, "Voice input", "Trascrizione pronta, ma nessun callback task collegato.")
