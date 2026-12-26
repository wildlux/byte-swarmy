#!/usr/bin/env python3
"""GUI Byte SwarmY basata su byte_swarmy_gui_3.py (prototipo) con funzioni reali collegate.
Avvio dalla root progetto:
  cd /home/wildlux/Documents/byte-swarmy
  .venv/bin/python CLAUDE/byte_swarmy_gui_3.py
"""
import math
import os
import random
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
os.chdir(str(BASE_DIR))

from PyQt6.QtCore import QPointF, Qt, QTimer, QUrl
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PyQt6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout,
                             QLabel, QLineEdit, QListWidget, QMainWindow, QMenu, QPlainTextEdit,
                             QPushButton, QStackedWidget, QTabBar, QToolButton, QVBoxLayout, QWidget,
                             QFileDialog)

from GUI import settings_store
from GUI.theme import theme as theme_mod
from GUI.project_tab_bar import ProjectTabBar
from GUI.device_panel import DevicePanel
from GUI.center_area import CenterArea
from GUI.file_tree_drawer import FileTreeDrawer
from CORE.task_queue import TaskQueue

NAVY, GOLD, SOFT, RED, BLUE = "#1f3354", "#ecd49a", "#f7f8fa", "#c4564c", "#2f6fde"
QSS = f"""
QWidget {{ background:#fff; color:{NAVY}; font-family:Ubuntu,'Noto Sans'; font-size:14px; }}
QFrame#panel, QListWidget, QPlainTextEdit {{ background:{SOFT}; border:none; border-radius:14px; padding:6px; }}
QFrame#panel QLabel {{ background:{SOFT}; }}
QPushButton, QToolButton {{ background:{SOFT}; border:none; border-radius:16px; min-height:18px; padding:7px 14px; }}
QPushButton:hover, QToolButton:hover {{ background:#f7f0dc; }}
QPushButton#primary {{ background:{NAVY}; color:#fff; font-weight:bold; }}
QPushButton#tile {{ border-radius:22px; min-height:120px; border:2px solid transparent; padding:18px; text-align:left; font-size:16px; }}
QPushButton#tile:hover {{ border:2px solid #d9b45b; }}
QPushButton#tile:pressed {{ background:{GOLD}; }}
QTabBar::tab {{ background:#fff; border:none; border-radius:8px; padding:6px 12px; margin-right:6px; }}
QTabBar::tab:selected {{ background:#f7f0dc; font-weight:bold; }}
QToolButton::menu-indicator {{ image:none; }}
QToolButton#title {{ font-size:24px; font-weight:bold; background:#fff; }}
QToolButton#title:hover {{ background:#f7f0dc; }}
QMenu {{ background:#fff; border:1px solid #c9ced8; padding:6px; }}
QMenu::item {{ padding:8px 26px; }}
QMenu::item:selected {{ background:#ecd49a; }}
QFrame#drop {{ background:#fbf8ef; border:2px dashed #d9b45b; border-radius:18px; }}
QFrame#drop QLabel {{ border:none; }}
QLineEdit {{ border:1px solid {NAVY}; border-radius:18px; padding:8px 16px; }}
QComboBox {{ background:{SOFT}; border:1px solid #c9ced8; border-radius:10px; padding:6px 12px; }}
"""


def label(text, size=14, bold=False):
    w = QLabel(text)
    w.setStyleSheet(f"font-size:{size}px; font-weight:{'bold' if bold else 'normal'}; background:transparent;")
    w.setWordWrap(True)
    return w


def button(text, tip="", primary=False, on_click=None):
    b = QPushButton(text)
    b.setToolTip(tip)
    if primary:
        b.setObjectName("primary")
    if on_click:
        b.clicked.connect(on_click)
    return b


def combo(*items):
    c = QComboBox()
    c.addItems(items)
    return c


BEE = (b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 96 96">'
       b'<path d="M48 4L86 26V70L48 92L10 70V26Z" fill="#1f3354" stroke="#d9b45b" stroke-width="5"/>'
       b'<g fill="none" stroke="#d9b45b" stroke-width="3"><path d="M42 40C28 20 14 30 22 42C28 50 38 48 43 46'
       b'M54 40C68 20 82 30 74 42C68 50 58 48 53 46M42 50L26 58V68M54 50L70 58V68M44 30L38 22M52 30L58 22"/></g>'
       b'<g fill="#d9b45b"><circle cx="48" cy="34" r="6"/><path d="M48 40L57 47L48 54L39 47ZM39 57h18l-2 7H41Z'
       b'M42 68h12l-2 7h-8ZM45 79h6l-3 6Z"/></g></svg>')
TINTS = {"➕": "#e0f2e4", "📁": "#fbefc4", "🔄": "#e0ecfd", "🗑️": "#fde0e0", "☐": "#ece3fb", "🧹": "#fde8d7"}


class Monitor(QWidget):
    """Tracciato CPU/GPU stile monitor medico. Clic per ingrandire."""
    def __init__(self):
        super().__init__()
        self.data = {"CPU": [34] * 60, "GPU": [9] * 60}
        self.temps = {"CPU": 58, "GPU": 53}
        self.max_tokens = 8192
        self.big = False
        self.setFixedSize(430, 48)
        self.setToolTip("Clic per ingrandire o ridurre")
        timer = QTimer(self)
        timer.timeout.connect(self.tick)
        timer.start(1000)

    def tick(self):
        try:
            import psutil
            cpu = int(psutil.cpu_percent(interval=None))
            self.data["CPU"].append(max(2, min(98, cpu)))
            self.data["CPU"] = self.data["CPU"][-60:]
        except Exception:
            values = self.data["CPU"]
            values.append(max(2, min(98, values[-1] + random.randint(-9, 9))))
            del values[0]
        g = self.data["GPU"]
        g.append(max(2, min(98, g[-1] + random.randint(-6, 6))))
        del g[0]
        self.update()

    def mousePressEvent(self, _):
        self.big = not self.big
        self.setFixedSize(560 if self.big else 430, 120 if self.big else 48)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        half = self.height() / 2
        for row, (name, color) in enumerate((("CPU", RED), ("GPU", BLUE))):
            values = self.data[name]
            p.setPen(QColor(color))
            y = int(row * half + half / 2 + 5)
            p.drawText(0, y, f"{name} {values[-1]}%")
            heat = self.temps[name]
            p.setPen(QColor(RED if heat > 60 else NAVY))
            p.drawText(70, y, f"🌡 {heat} °C")
            step = (self.width() - 260) / max(1, (len(values) - 1))
            p.setPen(QPen(QColor(color), 1.6))
            p.drawPolyline(QPolygonF([QPointF(140 + i * step, (row + 1) * half - 3 - v / 100 * (half - 6))
                                      for i, v in enumerate(values)]))
        p.setPen(QColor(NAVY))
        p.drawText(self.width() - 105, 0, 105, self.height(), Qt.AlignmentFlag.AlignCenter,
                   f"Token max\n{self.max_tokens:,}".replace(",", "."))


class Main(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Byte SwarmY · Control Center")
        self.resize(1450, 900)
        self._current_project_path = str(BASE_DIR / "project")
        self._cmd_attachments = []
        self._cmd_recording = False
        self.gui_settings = type("GS", (), {})()
        try:
            from CORE.config_model import load_typed_config
            self.gui_settings = load_typed_config().gui
            self.gui_settings.zoom_level = settings_store.get_zoom_level()
        except Exception:
            self.gui_settings.zoom_level = settings_store.get_zoom_level()

        root = QWidget()
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self.header())

        middle = QHBoxLayout()
        middle.setContentsMargins(8, 8, 8, 8)
        middle.setSpacing(8)

        # Sidebar reale (stile prototipo come contenitore)
        self.drawer = FileTreeDrawer(self)
        self.drawer.setMinimumWidth(300)
        self.drawer.setMaximumWidth(420)
        middle.addWidget(self.drawer)

        right = QVBoxLayout()
        right.setSpacing(8)
        # Area centrale reale
        self.center = CenterArea(self)
        right.addWidget(self.center, 1)

        command = QHBoxLayout()
        self.cmd_input = QLineEdit()
        self.cmd_input.setPlaceholderText("Cosa deve fare lo sciame?")
        self.cmd_input.returnPressed.connect(self._send_command)
        command.addWidget(self.cmd_input, 1)
        self.record_cmd_btn = button("🎙️", "Registra", on_click=self._toggle_cmd_record)
        command.addWidget(self.record_cmd_btn)
        command.addWidget(button("📎", "Allega file", on_click=self._attach_cmd_file))
        command.addWidget(button("Invia", primary=True, on_click=self._send_command))
        right.addLayout(command)
        middle.addLayout(right, 1)

        outer.addLayout(middle, 1)
        outer.addLayout(self.status())
        self.setCentralWidget(root)

        # timer sync stato
        self._status_timer = QTimer(self)
        self._status_timer.timeout.connect(self._sync_toggle_icon)
        self._status_timer.start(3000)

    def header(self):
        row = QHBoxLayout()
        logo = QToolButton()
        pix = QPixmap()
        pix.loadFromData(BEE, "SVG")
        logo.setIcon(QIcon(pix))
        logo.setIconSize(pix.size() * (40 / max(1, pix.width())))
        logo.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        logo.setText(" Byte SwarmY")
        logo.setStyleSheet("font-size:19px; font-weight:bold; background:transparent;")
        logo.clicked.connect(self.show_menu)
        row.addWidget(logo)

        self.project_tabs = ProjectTabBar()
        self.project_tabs.current_project_changed.connect(self._on_project_changed)
        row.addWidget(self.project_tabs, 1)

        row.addWidget(Monitor())
        try:
            self.device_panel = DevicePanel(control_center=self)
            row.addWidget(self.device_panel)
        except Exception:
            self.device_panel = None
            play = button("▶", "Avvia o metti in pausa", primary=True, on_click=self._toggle_orchestrator)
            play.setFixedSize(44, 44)
            play.setStyleSheet("border-radius:22px; padding:0; font-size:18px;")
            row.addWidget(play)

        wrap = QWidget()
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.addLayout(row)
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet("color:#f0f0f0;")
        lay.addWidget(line)
        return wrap

    def status(self):
        row = QHBoxLayout()
        row.setContentsMargins(12, 4, 12, 6)
        self.status_lbl = label("Pronto", 12)
        row.addWidget(self.status_lbl)
        row.addStretch()
        self.engine = combo("🟦 Ollama", "🟪 Strata", "🟩 llama.cpp", "🟦 ik_llama.cpp", "🟥 vLLM",
                            "🔷 LM Studio", "🟧 KoboldCpp", "🟫 ExLlamaV3")
        try:
            saved = settings_store.get("ai_engine_ui", "🟦 Ollama")
            i = self.engine.findText(saved)
            if i >= 0:
                self.engine.setCurrentIndex(i)
        except Exception:
            pass
        self.engine.currentTextChanged.connect(lambda t: settings_store.set("ai_engine_ui", t))
        row.addWidget(self.engine)
        save = label("💾")
        save.setToolTip("Salvataggio automatico")
        row.addWidget(save)
        for txt, tip, fn in (("−", "Zoom -", lambda: self._apply_zoom_delta(-10)),
                             ("+", "Zoom +", lambda: self._apply_zoom_delta(10)),
                             ("↻", "Reset zoom", lambda: self._set_zoom(100))):
            b = button(txt, tip, on_click=fn)
            b.setFixedSize(28, 28)
            row.addWidget(b)
        self.zoom_lbl = QLabel(f"{settings_store.get_zoom_level()}%")
        self.zoom_lbl.setStyleSheet("color:#6b7280; font-size:12px; min-width:44px;")
        self.zoom_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.insertWidget(row.count() - 2, self.zoom_lbl)
        return row

    # --- funzioni reali / compatibilità ---
    def get_current_project_path(self):
        try:
            idx = self.project_tabs.currentIndex()
            path = self.project_tabs._path_for_tab(idx)
            return path or self._current_project_path
        except Exception:
            return self._current_project_path

    def _on_project_changed(self, path: str):
        if path:
            self._current_project_path = path
            try:
                self.drawer.set_current_folder(path)
            except Exception:
                pass

    def _is_orchestrator_running(self):
        try:
            from GUI.device_panel import DevicePanel
            return DevicePanel._orchestrator_running(self)
        except Exception:
            return False

    def _sync_toggle_icon(self):
        try:
            if hasattr(self, 'device_panel') and self.device_panel and hasattr(self.device_panel, 'pause_btn'):
                running = self._is_orchestrator_running()
                self.device_panel.pause_btn.setText("⏸" if running else "▶")
        except Exception:
            pass

    def _toggle_orchestrator(self):
        try:
            if hasattr(self, 'device_panel') and self.device_panel:
                self.device_panel._toggle_orchestrator()
                QTimer.singleShot(800, self._sync_toggle_icon)
        except Exception:
            pass

    def _send_command(self):
        txt = (self.cmd_input.text() or "").strip()
        if not txt and not self._cmd_attachments:
            return
        project_path = self.get_current_project_path() or str(BASE_DIR / "project")
        desc = txt
        if self._cmd_attachments:
            desc += "\n\nAllegati:\n" + "\n".join(self._cmd_attachments)
        try:
            from GUI.task_queue import add_task
            task = add_task(txt or "Task con allegati", desc, "", "code", project_path)
            task_id = task.get("id", "")
        except Exception:
            t = TaskQueue().add(title=(txt or "Task con allegati")[:80], description=desc, project_path=str(project_path))
            task_id = str(t.get("id", "")) if isinstance(t, dict) else str(t or "")
        self.status_lbl.setText(f"Comando inviato ({str(task_id)[:18]})")
        try:
            self.drawer._force_refresh_tasks()
        except Exception:
            pass
        try:
            self.center.task_queue_panel.refresh()
        except Exception:
            pass
        self.cmd_input.clear()
        self._cmd_attachments = []

    def _attach_cmd_file(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Allega file", str(BASE_DIR))
        if not files:
            return
        ok = []
        for f in files:
            self._cmd_attachments.append(f)
            try:
                from CORE.rag_store import ingest
                ok.append(ingest(f).name)
            except Exception:
                ok.append(Path(f).name)
        self.status_lbl.setText("Allegati: " + ", ".join(ok)[:120])

    def _toggle_cmd_record(self):
        if self._cmd_recording:
            self._stop_cmd_record()
        else:
            self._start_cmd_record()

    def _start_cmd_record(self):
        try:
            from PyQt6.QtMultimedia import QAudioInput, QMediaCaptureSession, QMediaRecorder
            out = BASE_DIR / "data" / "state" / "chat_recording_cmd.m4a"
            out.parent.mkdir(parents=True, exist_ok=True)
            self._cmd_audio_file = str(out)
            self._cmd_session = QMediaCaptureSession()
            self._cmd_audio_input = QAudioInput()
            self._cmd_session.setAudioInput(self._cmd_audio_input)
            self._cmd_recorder = QMediaRecorder()
            self._cmd_session.setRecorder(self._cmd_recorder)
            self._cmd_recorder.setOutputLocation(QUrl.fromLocalFile(self._cmd_audio_file))
            self._cmd_recorder.record()
            self._cmd_recording = True
            self.record_cmd_btn.setText("⏹️")
            self.status_lbl.setText("Registrazione in corso…")
        except Exception as e:
            self.status_lbl.setText(f"Registrazione non disponibile: {e}")

    def _stop_cmd_record(self):
        try:
            if hasattr(self, '_cmd_recorder'):
                self._cmd_recorder.stop()
        except Exception:
            pass
        self._cmd_recording = False
        self.record_cmd_btn.setText("🎙️")
        path = getattr(self, '_cmd_audio_file', '')
        if path:
            self._cmd_attachments.append(path)
            self.status_lbl.setText(f"Audio allegato: {Path(path).name}")

    def show_menu(self):
        menu = QMenu(self)
        mapping = {"Lavoro": "chat", "Plancia": "plancia", "Documenti RAG": "rag", "Circuiti": "circuit", "Miglioramenti": "improvements", "Impostazioni": "config"}
        for name, key in mapping.items():
            menu.addAction(name, lambda checked=False, k=key: self._open_panel(k))
        menu.exec(self.sender().mapToGlobal(self.sender().rect().bottomLeft()))

    def _open_panel(self, key: str):
        try:
            if key == "plancia":
                self.center.back_to_main()
            else:
                self.center.open_panel(key)
            self.status_lbl.setText(f"Sezione: {key}")
        except Exception as e:
            self.status_lbl.setText(f"Errore apertura {key}: {e}")

    def open_panel(self, key: str):
        self._open_panel(key)

    def back_to_main(self):
        try:
            self.center.back_to_main()
        except Exception:
            pass

    def _apply_zoom_delta(self, delta: int):
        cur = int(getattr(self.gui_settings, "zoom_level", settings_store.get_zoom_level()))
        self._set_zoom(max(70, min(180, cur + delta)))

    def _set_zoom(self, level: int):
        try:
            settings_store.set_zoom_level(level)
        except Exception:
            pass
        try:
            self.gui_settings.zoom_level = level
        except Exception:
            pass
        self.zoom_lbl.setText(f"{level}%")
        try:
            app = QApplication.instance()
            if app:
                f = app.font()
                f.setPointSizeF(10.5 * (level / 100.0))
                app.setFont(f)
        except Exception:
            pass

    def keyPressEvent(self, event):
        try:
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                if event.key() in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
                    self._apply_zoom_delta(10); return
                if event.key() == Qt.Key.Key_Minus:
                    self._apply_zoom_delta(-10); return
                if event.key() == Qt.Key.Key_0:
                    self._set_zoom(100); return
        except Exception:
            pass
        return super().keyPressEvent(event)


def main():
    app = QApplication(sys.argv)
    try:
        app.setStyleSheet(theme_mod.load_stylesheet(settings_store.get_theme()) + "\n" + QSS)
    except Exception:
        app.setStyleSheet(QSS)
    w = Main()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
