"""GUI/stt_worker.py — worker QThread per trascrizione audio non bloccante."""
from __future__ import annotations

from PyQt6.QtCore import QThread, pyqtSignal


class TranscribeWorker(QThread):
    done = pyqtSignal(str)
    error = pyqtSignal(str)

    def __init__(self, path: str):
        super().__init__()
        self.path = path

    def run(self):
        try:
            from CORE.stt import transcribe_audio
            text = (transcribe_audio(self.path) or "").strip()
            if not text:
                raise RuntimeError("trascrizione vuota")
            self.done.emit(text)
        except Exception as exc:
            self.error.emit(str(exc) or "trascrizione fallita")
