"""PyQt6 template — worker in QThread with clean shutdown (E3 / py-gui-scaffold).

Copy and replace the values marked `# SLOT:`. Rule: the worker is a QObject
moved into the thread; the done signal stops the thread and updates the GUI
only through a signal (never touch widgets from the worker thread).
"""
from PyQt6.QtCore import QObject, QThread, Qt, pyqtSignal

# SLOT: messaggio emesso a fine lavoro
DONE_MESSAGE = "ok"


class Worker(QObject):
    """CPU work: no widgets, signals only."""

    done = pyqtSignal(str)

    def run(self):
        self.done.emit(DONE_MESSAGE)


class Controller(QObject):
    """Start the worker and report the result via signal."""

    finished = pyqtSignal(str)

    def start(self):
        self.thread = QThread()
        self.worker = Worker()
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.done.connect(self.finished.emit)
        # DirectConnection: quit() must run in the worker thread, otherwise
        # it stays queued in the main loop and wait() never finishes.
        self.worker.done.connect(
            self.thread.quit, Qt.ConnectionType.DirectConnection)
        self.thread.start()
        return self.thread
