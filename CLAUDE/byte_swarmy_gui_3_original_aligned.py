#!/usr/bin/env python3
"""Prototipo della nuova GUI di Byte SwarmY — collegato al software reale.

Design identico a byte_swarmy_gui_3_original.py; quando il file viene
eseguito dalla root del progetto byte-swarmy i dati demo sono sostituiti
dai dati reali:

  - progetti, file e coda task reali (GUI.project_tab_bar, GUI.task_queue);
  - invio comandi alla coda reale, con allegati (RAG ingest) e registrazione
    vocale opzionale (QtMultimedia);
  - avvio/pausa dell'orchestratore tramite OrchestratorMixin — stessa
    fonte di verità del ControlCenter (state/pause.flag + pid file);
  - CPU/temperature reali (psutil + sensori /sys) e num_ctx da CONFIG;
  - tessere della Plancia che aprono i pannelli reali (modelli/attori,
    test, clean code, CI/CD, integrità, debito tecnico, hardware, ventole,
    coda, audit, sicurezza);
  - sezione Modelli in Impostazioni (ActorsPanel: LLM, Decision, Timestral);
  - documenti RAG reali (CORE.rag_store: ingest/elenco/lettura);
  - circuiti e miglioramenti con i pannelli reali;
  - impostazioni persistenti (GUI.settings_store) e tema reale.

Avvio (dalla root del progetto, consigliato):
    .venv/bin/python CLAUDE/byte_swarmy_gui_3_original.py

Avvio standalone (senza il software: dati dimostrativi):
    pip install PyQt6  &&  python3 byte_swarmy_gui_3_original.py
"""
import math
import os
import random
import re
import shutil
import sys
from pathlib import Path

# Funziona sia da root repo sia da CLAUDE/
_THIS = Path(__file__).resolve()
_CANDIDATES = [_THIS.parent, _THIS.parent.parent]
BASE_DIR = _THIS.parent
for _c in _CANDIDATES:
    if (_c / "CORE").is_dir() and (_c / "GUI").is_dir():
        BASE_DIR = _c
        break
_IS_REPO_ROOT = (BASE_DIR / "CORE").is_dir() and (BASE_DIR / "GUI").is_dir()
if _IS_REPO_ROOT:
    if str(BASE_DIR) not in sys.path:
        sys.path.insert(0, str(BASE_DIR))
    os.chdir(str(BASE_DIR))

from PyQt6.QtCore import QEvent, QObject, QPointF, Qt, QTimer, QUrl
from PyQt6.QtGui import (QColor, QDesktopServices, QIcon, QPainter, QPainterPath,
                         QPen, QPixmap, QPolygonF)
from PyQt6.QtWidgets import (QApplication, QCheckBox, QColorDialog, QComboBox,
                             QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                             QInputDialog, QLabel, QLineEdit, QListWidget,
                             QListWidgetItem, QMainWindow, QMenu, QMessageBox,
                             QPlainTextEdit, QPushButton, QStackedWidget, QTabBar,
                             QToolButton, QVBoxLayout, QWidget, QTreeWidget,
                             QTreeWidgetItem, QAbstractItemView)

# --- Collegamento al software reale (attivo solo se si è dentro al repo) ---
try:
    from GUI import settings_store
    from GUI.cc_orchestrator import OrchestratorMixin
    from GUI.project_tab_bar import ProjectTabBar
    from GUI.task_queue import (add_task, approve_task, cleanup_done_tasks,
                                delete_task, load_tasks, reset_task, stop_task,
                                update_task_labels)
    HAVE_SWARM = True
except Exception:
    HAVE_SWARM = False

try:
    import psutil
    HAVE_PSUTIL = True
except Exception:
    HAVE_PSUTIL = False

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

# --- Zoom: riscala i font-size di QSS/app e degli stylesheet inline --------
# I font-size espliciti (px nei widget, pt nel tema) vincono su
# QApplication.setFont(): per uno zoom visibile vanno riscalati dalla base
# a 100%. Base/applicato sono proprietà dinamiche del widget C++ (nessun
# registry Python: niente callback in distruzione Sip).
_ZOOM_FS_RE = re.compile(r"(font-size\s*:\s*)(\d+(?:\.\d+)?)\s*(px|pt)")
_ZOOM_BASE_PROP = "_bsw_zoom_base_style"
_ZOOM_APPLIED_PROP = "_bsw_zoom_applied_style"


def _zoom_scale_css(css: str, factor: float) -> str:
    """Riscala i font-size (px e pt) di un CSS con il fattore indicato."""
    if abs(factor - 1.0) < 1e-9:
        return css

    def _scale(m):
        try:
            n = float(m.group(2)) * factor
        except Exception:
            n = float(m.group(2))
        n = max(6.0, n)
        return f"{m.group(1)}{n:.2f}{m.group(3)}"

    return _ZOOM_FS_RE.sub(_scale, css)


def _zoom_apply_inline_styles(app, factor: float) -> None:
    """Riscala gli stylesheet inline di tutti i widget dalla base a 100%.

    Se lo stylesheet è cambiato fuori dallo zoom (es. cambio stile pulsanti),
    il nuovo valore diventa la base: nessun doppio riscalamento. Cattura
    anche i widget creati dopo l'ultimo zoom.
    """
    for widget in app.allWidgets():
        try:
            ss = widget.styleSheet()
            base = widget.property(_ZOOM_BASE_PROP)
            applied = widget.property(_ZOOM_APPLIED_PROP)
            if base is None or ss != applied:
                base = ss
            if "font-size" in base:
                new_ss = _zoom_scale_css(base, factor)
            else:
                new_ss = ss
            widget.setProperty(_ZOOM_BASE_PROP, base)
            widget.setProperty(_ZOOM_APPLIED_PROP, new_ss)
            if new_ss != ss:
                widget.setStyleSheet(new_ss)
        except Exception:
            pass


class _ZoomEventFilter(QObject):
    """Cattura Ctrl++ / Ctrl+- / Ctrl+0 anche con focus su un widget figlio."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window

    def eventFilter(self, obj, event):
        try:
            if (event.type() == QEvent.Type.KeyPress
                    and self.window.isActiveWindow()):
                mods = event.modifiers()
                if mods & Qt.KeyboardModifier.ControlModifier:
                    key = event.key()
                    if key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
                        self.window._apply_zoom_delta(10)
                        return True
                    if key == Qt.Key.Key_Minus:
                        self.window._apply_zoom_delta(-10)
                        return True
                    if key == Qt.Key.Key_0:
                        self.window._set_zoom(100)
                        return True
        except Exception:
            pass
        return super().eventFilter(obj, event)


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


# --- Letture dal software reale (tutte difensive: mai crashare la GUI) ------

def _real_max_context() -> int:
    """num_ctx più alto tra i modelli configurati (CONFIG/config.toml)."""
    if not HAVE_SWARM:
        return 8192
    try:
        from CORE.config_model import load_typed_config
        models = load_typed_config().models
        values = [m.num_ctx for m in vars(models).values() if hasattr(m, "num_ctx")]
        extra = getattr(models, "extra", {}) or {}
        values += [m.num_ctx for m in extra.values() if hasattr(m, "num_ctx")]
        return max(values) if values else 8192
    except Exception:
        return 8192


def _real_cpu_temp() -> float:
    """Temperatura CPU reale: coretemp (VENTOLA) → thermal_zone0 → 0."""
    try:
        from VENTOLA.ventola import cpu_core_temp
        t = float(cpu_core_temp() or 0)
        if t > 0:
            return t
    except Exception:
        pass
    try:
        from GUI.gui_backend import get_cpu_temp
        return float(get_cpu_temp() or 0)
    except Exception:
        return 0.0


def _real_gpu_temp() -> float:
    try:
        from GUI.gui_backend import get_gpu_temp
        return float(get_gpu_temp() or 0)
    except Exception:
        return 0.0


def _real_gpu_load() -> int:
    """Carico GPU da nvidia-smi; -1 se non disponibile."""
    try:
        import subprocess as _sp
        out = _sp.run(["nvidia-smi", "--query-gpu=utilization.gpu",
                       "--format=csv,noheader,nounits"],
                      capture_output=True, text=True, timeout=3).stdout.strip()
        return max(0, min(98, int(out.splitlines()[0])))
    except Exception:
        return -1


def _real_hot_threshold() -> int:
    """Soglia temperatura 'calda' da config (thermal.temp_warm)."""
    if not HAVE_SWARM:
        return 60
    try:
        from CORE.config_model import load_typed_config
        return int(load_typed_config().thermal.temp_warm)
    except Exception:
        return 60


def _real_ollama_host() -> str:
    if not HAVE_SWARM:
        return "localhost:11434"
    try:
        from CORE.config_model import load_typed_config
        return load_typed_config().ollama.host
    except Exception:
        return "localhost:11434"


def _real_temp_warning() -> str:
    if not HAVE_SWARM:
        return "60 °C"
    try:
        from CORE.config_model import load_typed_config
        return f"{load_typed_config().thermal.temp_warm:.0f} °C (soglia da config)"
    except Exception:
        return "60 °C"


BEE = (b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 96 96">'
       b'<path d="M48 4L86 26V70L48 92L10 70V26Z" fill="#1f3354" stroke="#d9b45b" stroke-width="5"/>'
       b'<g fill="none" stroke="#d9b45b" stroke-width="3"><path d="M42 40C28 20 14 30 22 42C28 50 38 48 43 46'
       b'M54 40C68 20 82 30 74 42C68 50 58 48 53 46M42 50L26 58V68M54 50L70 58V68M44 30L38 22M52 30L58 22"/></g>'
       b'<g fill="#d9b45b"><circle cx="48" cy="34" r="6"/><path d="M48 40L57 47L48 54L39 47ZM39 57h18l-2 7H41Z'
       b'M42 68h12l-2 7h-8ZM45 79h6l-3 6Z"/></g></svg>')
TINTS = {"➕": "#e0f2e4", "📁": "#fbefc4", "🔄": "#e0ecfd", "🗑️": "#fde0e0", "☐": "#ece3fb", "☑": "#ece3fb", "🧹": "#fde8d7", "✏️": "#e8f0fe"}

# Stato task → glifo (stessa semantica della coda reale in queue.db)
_STATUS_GLYPH = {"pending": "⏳", "queued": "⏳", "planned": "🧭", "running": "▶",
                 "retry": "🔁", "done": "✅", "failed": "❌", "failed_definitively": "⛔",
                 "stuck": "⚠", "needs_human": "🙋", "awaiting_human_approval": "✋",
                 "paused": "⏸", "thermal_paused": "🌡", "stopped": "🛑"}
_ACTIVE_STATUSES = {"pending", "queued", "planned", "running", "retry", "needs_human",
                    "awaiting_human_approval", "failed", "stuck"}

# Pannelli reali aperti dalle tessere della Plancia: chiave → (modulo, classe, titolo)
_REAL_PANELS = {
    "modelli": ("GUI.actors_panel", "ActorsPanel", "Modelli e attori"),
    "test": ("GUI.test_suite_panel", "TestSuitePanel", "Prova il programma"),
    "clean_code": ("GUI.clean_code_panel", "CleanCodePanel", "Riordina il codice"),
    "cicd": ("GUI.cicd_pipeline_panel", "CICDPipelinePanel", "Pubblica"),
    "integrity": ("GUI.integrity_tests_panel", "IntegrityTestsPanel", "Cerca problemi"),
    "debt_ledger": ("GUI.debt_ledger_panel", "DebtLedgerPanel", "Da sistemare"),
    "hardware": ("GUI.hardware_panel", "HardwarePanel", "Il tuo computer"),
    "fan_control": ("GUI.fan_panel", "FanPanel", "Raffredda il PC"),
    "coda": ("GUI.task_scheduler_panel", "TaskSchedulerPanel", "Attività"),
    "audit_project": ("GUI.audit_project_panel", "AuditProjectPanel", "Analizza"),
    "security": ("GUI.software_security_panel", "SoftwareSecurityPanel", "Proteggi"),
}

# Tessere della Plancia: (icona, nome, descrizione, tinta, chiave pannello reale)
TILES = [
    ("🤖", "Modelli", "Imposta LLM, Decision e Timestral", "#e8eefc", "modelli"),
    ("🧪", "Prova il programma", "Vedi se funziona tutto", "#fde8d7", "test"),
    ("✨", "Riordina il codice", "Più chiaro e pulito", "#ece3fb", "clean_code"),
    ("🚀", "Pubblica", "Prepara e consegna", "#fde0e0", "cicd"),
    ("🔍", "Cerca problemi", "Trova punti deboli", "#e0ecfd", "integrity"),
    ("📋", "Da sistemare", "Lavori rimandati", "#f7ecd0", "debt_ledger"),
    ("🖥️", "Il tuo computer", "Cosa riesce a fare", "#d9f0f3", "hardware"),
    ("🌀", "Raffredda il PC", "Gestisci le ventole", "#dceefb", "fan_control"),
    ("✅", "Attività", "Cosa c’è da fare", "#e0f2e4", "coda"),
    ("📊", "Analizza", "Capisci il progetto", "#e6e9f5", "audit_project"),
    ("🛡️", "Proteggi", "Controlli di sicurezza", "#e4efe0", "security"),
]

_RAG_AUDIO = {"m4a", "mp3", "wav", "ogg", "flac"}
_RAG_TEXT = {"txt", "md", "py", "json", "csv", "rst", "html", "xml"}


def _rag_class(ext: str) -> str:
    e = (ext or "").lower().lstrip(".")
    if e in _RAG_AUDIO:
        return "audio"
    if e == "pdf":
        return "pdf"
    if e in _RAG_TEXT:
        return "text"
    return "other"


def _rag_icon(ext: str) -> str:
    cls = _rag_class(ext)
    return {"audio": "🎧", "pdf": "📕", "text": "📝"}.get(cls, "📄")


def tile(icon, name, text, tint, key=None):
    b = QPushButton()
    b.setObjectName("tile")
    b.setMinimumHeight(150)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if key:
        b.clicked.connect(lambda _=False, k=key: _open_real_panel(k))
    box = QVBoxLayout(b)
    box.setContentsMargins(20, 16, 20, 14)
    square = QLabel(icon)
    square.setFixedSize(58, 58)
    square.setAlignment(Qt.AlignmentFlag.AlignCenter)
    square.setStyleSheet(f"background:{tint}; border-radius:18px; font-size:27px;")
    for w in (square, label(name, 17, True), label(text, 13)):
        w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        box.addWidget(w)
    return b


# La finestra principale viene registrata a runtime: le tessere hanno bisogno
# del metodo _open_real_panel dell'istanza (status label, riferimento finestre).
_MAIN_WINDOW = None


def _open_real_panel(key):
    if _MAIN_WINDOW is not None:
        _MAIN_WINDOW.open_real_panel(key)


class DropArea(QFrame):
    """Area di trascinamento documenti (pagina RAG)."""

    def __init__(self, on_files):
        super().__init__()
        self.setObjectName("drop")
        self._on_files = on_files
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        files = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if files:
            self._on_files(files)


class _DeviceAdapter:
    """Adatta il pulsante ▶ del prototipo all'interfaccia che
    OrchestratorMixin si aspetta (device_panel.pause_btn)."""

    def __init__(self, play_button):
        self.pause_btn = play_button


class Monitor(QWidget):
    """Tracciato CPU/GPU stile monitor medico. Clic per ingrandire.

    live=True: valori reali (psutil, sensori /sys, num_ctx da CONFIG).
    live=False: dati dimostrativi come nel prototipo originale.
    """
    def __init__(self, live=False):
        super().__init__()
        self.live = bool(live and HAVE_SWARM)
        self.data = {"CPU": [34] * 60, "GPU": [9] * 60}
        self.temps = {"CPU": 58, "GPU": 53}
        self.max_tokens = _real_max_context() if self.live else 8192
        self._hot = _real_hot_threshold() if self.live else 60
        self._tick_count = 0
        self.big = False
        self.setFixedSize(430, 48)
        self.setToolTip("Valori reali. Clic per ingrandire o ridurre" if self.live
                        else "Valori simulati. Clic per ingrandire o ridurre")
        timer = QTimer(self)
        timer.timeout.connect(self.tick)
        timer.start(1000 if self.live else 500)

    def tick(self):
        self._tick_count += 1
        if self.live:
            cpu = self.data["CPU"]
            if HAVE_PSUTIL:
                cpu.append(max(2, min(98, int(psutil.cpu_percent(interval=None)))))
            else:
                cpu.append(max(2, min(98, cpu[-1] + random.randint(-9, 9))))
            del cpu[0]
            gpu = self.data["GPU"]
            gpu.append(max(2, min(98, gpu[-1] + random.randint(-4, 4))))
            del gpu[0]
            if self._tick_count % 5 == 0:  # nvidia-smi ogni ~5s, non a ogni tick
                load = _real_gpu_load()
                if load >= 0:
                    gpu[-1] = load
            t = _real_cpu_temp()
            if t > 0:
                self.temps["CPU"] = int(round(t))
            t = _real_gpu_temp()
            if t > 0:
                self.temps["GPU"] = int(round(t))
        else:
            for values in self.data.values():
                values.append(max(2, min(98, values[-1] + random.randint(-9, 9))))
                del values[0]
            for name in self.temps:
                self.temps[name] = max(45, min(75, self.temps[name] + random.randint(-1, 1)))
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
            p.setPen(QColor(RED if heat > self._hot else NAVY))
            p.drawText(70, y, f"🌡 {heat} °C")
            step = (self.width() - 260) / (len(values) - 1)
            p.setPen(QPen(QColor(color), 1.6))
            p.drawPolyline(QPolygonF([QPointF(140 + i * step, (row + 1) * half - 3 - v / 100 * (half - 6))
                                      for i, v in enumerate(values)]))
        p.setPen(QColor(NAVY))
        p.drawText(self.width() - 105, 0, 105, self.height(), Qt.AlignmentFlag.AlignCenter,
                   f"Token max\n{self.max_tokens:,}".replace(",", "."))


class Spider(QWidget):
    VALUES = [("D2/D4", 1), ("Sysadmin", .9), ("Planner C5", .9), ("Test", 1), ("S1", .5), ("S0", 7 / 11)]

    def __init__(self):
        super().__init__()
        self.setMinimumSize(360, 340)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QPointF(self.width() / 2, self.height() / 2)
        radius = min(self.width(), self.height()) / 2 - 45

        def point(i, v):
            a = math.radians(i * 60 - 90)
            return c + QPointF(math.cos(a), math.sin(a)) * (radius * v)

        p.setPen(QColor("#d5dae3"))
        for ring in (.25, .5, .75, 1):
            p.drawPolygon(QPolygonF([point(i, ring) for i in range(6)]))
        fill = QColor("#d9b45b")
        fill.setAlpha(90)
        p.setBrush(fill)
        p.setPen(QPen(QColor(NAVY), 2))
        p.drawPolygon(QPolygonF([point(i, v) for i, (_, v) in enumerate(self.VALUES)]))
        for i, (name, v) in enumerate(self.VALUES):
            q = point(i, 1.22)
            p.drawText(int(q.x() - 40), int(q.y() - 8), 80, 18, Qt.AlignmentFlag.AlignCenter, f"{name} {v:.0%}")


class SlantTabs(QWidget):
    """Schede oblique su una riga, ultima estremità tonda."""
    NAMES = ["🎨 Aspetto", "⚙️ Sistema", "🔧 Avanzate", "🤖 Modelli", "🏷️ Etichette"]
    W, H, S = 170, 44, 22

    def __init__(self, on_change, names=None):
        super().__init__()
        self.names = list(names or self.NAMES)
        self.current, self.on_change = 0, on_change
        self.setFixedSize(self.W * len(self.names) + 10, self.H + 2)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, e):
        self.current = min(len(self.names) - 1, int(e.position().x() // self.W))
        self.on_change(self.current)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for i, name in enumerate(self.names):
            x = i * self.W
            path = QPainterPath(QPointF(x + (self.S if i else 0), 1))
            if i < len(self.names) - 1:
                path.lineTo(x + self.W + self.S - 4, 1)
                path.lineTo(x + self.W - 4, self.H)
            else:
                path.lineTo(x + self.W - 20, 1)
                path.arcTo(x + self.W - 42, 1, self.H - 1, self.H - 1, 90, -180)
            path.lineTo(x, self.H)
            path.closeSubpath()
            on = i == self.current
            p.setBrush(QColor(GOLD if on else "#eef0f4"))
            p.setPen(QPen(QColor(NAVY if on else "#c9ced8"), 1.5))
            p.drawPath(path)
            p.setPen(QColor(NAVY))
            p.drawText(x + self.S, 0, self.W - self.S, self.H, Qt.AlignmentFlag.AlignCenter, name)


def page(title, search=None):
    w = QWidget()
    box = QVBoxLayout(w)
    head = QHBoxLayout()
    name = QToolButton()
    name.setObjectName("title")
    name.setText(f"{title}  ▾")
    name.setCursor(Qt.CursorShape.PointingHandCursor)
    name.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    head.addWidget(name)
    w.search_edit = None
    if search:
        edit = QLineEdit()
        edit.setPlaceholderText(search)
        head.addWidget(edit, 1)
        w.search_edit = edit
    else:
        head.addStretch()
    box.addLayout(head)
    return w, box


def grid(widgets, columns):
    g = QGridLayout()
    for i, w in enumerate(widgets):
        g.addWidget(w, i // columns, i % columns)
    return g


def card(title, text):
    f = QFrame()
    f.setObjectName("panel")
    box = QVBoxLayout(f)
    box.addWidget(label(title, 24, True))
    box.addWidget(label(text, 13))
    return f


_ORCH_BASE = (OrchestratorMixin,) if HAVE_SWARM else ()


class Main(QMainWindow, *_ORCH_BASE):
    def __init__(self):
        super().__init__()
        global _MAIN_WINDOW
        _MAIN_WINDOW = self
        self.setWindowTitle("Byte SwarmY · Control Center" + ("" if HAVE_SWARM else " (prototipo)"))
        try:
            _icon = BASE_DIR / "IMG" / "icona.png"
            if _icon.exists():
                self.setWindowIcon(QIcon(str(_icon)))
        except Exception:
            pass
        self.resize(1360, 820)
        self.tool_buttons = []
        self._button_mode = 1
        self._current_project_path = ""
        self._cmd_attachments = []
        self._cmd_recording = False
        self._open_windows = []
        self._rag_filter = ""
        self._rag_doc_name = ""
        self._work_task_id = ""
        self._app_qss_base = None
        self._zoom = 100
        if HAVE_SWARM:
            try:
                self._zoom = int(settings_store.get_zoom_level())
            except Exception:
                self._zoom = 100
        self.stack = QStackedWidget()
        root = QWidget()
        outer = QVBoxLayout(root)
        outer.addLayout(self.header())
        # OrchestratorMixin si aspetta self.device_panel.pause_btn
        if HAVE_SWARM:
            self.device_panel = _DeviceAdapter(self.play_btn)
        middle = QHBoxLayout()
        side = QVBoxLayout()
        if HAVE_SWARM:
            f, lst = self.panel("Archivio progetto",
                                ["➕ File", "📁 Cartella", "✏️ Rinomina", "🔄 Aggiorna", "🗑️ Elimina"], [],
                                {"➕": self._new_file, "📁": self._new_folder,
                                 "✏️": self._rename_file, "🔄": self._refresh_files,
                                 "🗑️": self._delete_file})
            self.files_list = lst
            side.addWidget(f)
            f, lst = self.panel("Lavori e compiti",
                                ["➕ Nuovo", "☐ Seleziona tutti", "🔄 Aggiorna", "🧹 Svuota", "🗑️ Elimina"], [],
                                {"➕": self._new_task, "☐": self._toggle_task_selection,
                                 "🔄": self._refresh_tasks, "🧹": self._clear_done_tasks,
                                 "🗑️": self._delete_task})
            self.tasks_list = lst
            side.addWidget(f)
        else:
            side.addWidget(self.panel("Archivio progetto", ["➕ Nuovo file", "📁 Cartella", "🔄 Aggiorna", "🗑️ Elimina"],
                                      ["tasks", "main.py", "db_schema.sql", "rubrica.json"])[0])
            side.addWidget(self.panel("Lavori e compiti", ["☐ Seleziona", "🔄 Aggiorna", "➕ Nuovo", "🗑️ Elimina", "🧹 Svuota"], [])[0])
        holder = QWidget()
        holder.setLayout(side)
        holder.setFixedWidth(290)
        middle.addWidget(holder)
        right = QVBoxLayout()
        right.addWidget(self.stack, 1)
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
        self.pages()
        self._settings_refresh_labels()
        self._zoom_filter = _ZoomEventFilter(self)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self._zoom_filter)
        menu = QMenu(self)
        for i, name in enumerate(["Lavoro", "Plancia", "Documenti RAG", "Circuiti", "Miglioramenti", "Impostazioni"]):
            menu.addAction(name, lambda i=i: self.stack.setCurrentIndex(i))
        for title in self.stack.findChildren(QToolButton, "title"):
            title.setMenu(menu)
        if HAVE_SWARM:
            try:
                from GUI.file_tree_drawer import FileTreeDrawer as _FTD
                self._details_helper = _FTD(self)
                self._details_helper.hide()
            except Exception:
                self._details_helper = None
            self._install_context_menus()
            self._refresh_files()
            self._refresh_tasks()
            self._refresh_work_page()
            self._refresh_rag()
            sync = QTimer(self)
            sync.timeout.connect(self._sync_play_icon)
            sync.timeout.connect(self._zoom_catchup)
            sync.start(3000)
            if self._zoom != 100:
                self._apply_zoom_visual(self._zoom)

    def header(self):
        row = QHBoxLayout()
        logo = QToolButton()
        pix = QPixmap()
        pix.loadFromData(BEE, "SVG")
        logo.setIcon(QIcon(pix))
        logo.setIconSize(pix.size() * (40 / max(1, pix.width())))
        logo.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        logo.setText(" Byte SwarmY")
        logo.setStyleSheet("font-size:19px; font-weight:bold;")
        logo.clicked.connect(self.show_menu)
        row.addWidget(logo)
        if HAVE_SWARM:
            self.project_tabs = ProjectTabBar()
            self.project_tabs.current_project_changed.connect(self._on_project_changed)
            row.addWidget(self.project_tabs, 1)
        else:
            tabs = QTabBar()
            tabs.setExpanding(False)
            tabs.setDrawBase(False)
            for name in ("TEST_progetto", "TEST_refactoring"):
                i = tabs.addTab(name)
                close = QPushButton("✕")
                close.setFixedSize(20, 20)
                close.setStyleSheet("background:transparent; padding:0; min-height:0; border-radius:10px;")
                close.clicked.connect(lambda _, b=close: tabs.removeTab(
                    next(n for n in range(tabs.count()) if tabs.tabButton(n, QTabBar.ButtonPosition.RightSide) is b)))
                tabs.setTabButton(i, QTabBar.ButtonPosition.RightSide, close)
            row.addWidget(tabs)
            row.addStretch()
        row.addWidget(Monitor(live=HAVE_SWARM))
        self.play_btn = button("▶", "Avvia o metti in pausa", primary=True)
        self.play_btn.setFixedSize(44, 44)
        self.play_btn.setStyleSheet("border-radius:22px; padding:0; font-size:18px;")
        if HAVE_SWARM:
            self.play_btn.clicked.connect(self._toggle_orchestrator)
        else:
            self.play_btn.clicked.connect(lambda: self.play_btn.setText(
                "⏸" if self.play_btn.text() == "▶" else "▶"))
        row.addWidget(self.play_btn)
        return row

    def panel(self, title, actions, items, handlers=None):
        f = QFrame()
        f.setObjectName("panel")
        box = QVBoxLayout(f)
        box.addWidget(label(title, 15, True))
        buttons = []
        for text in actions:
            icon, name = text.split(" ", 1)
            b = button(icon, name, on_click=(handlers or {}).get(icon))
            b.setStyleSheet(f"padding:6px 0; border-radius:12px; background:{TINTS.get(icon, SOFT)};")
            buttons.append(b)
            self.tool_buttons.append((b, icon, name))
        self.action_grid = grid(buttons, len(buttons))
        box.addLayout(self.action_grid)
        lst = QTreeWidget()
        lst.setHeaderHidden(True)
        lst.setColumnCount(1)
        lst.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        lst.setAnimated(True)
        for it in items:
            QTreeWidgetItem(lst, [it])
        box.addWidget(lst)
        return f, lst

    def button_style(self, mode):
        self._button_mode = mode
        for b, icon, name in self.tool_buttons:
            b.setText([icon, f"{icon}\n{name}", f"{icon} {name}", f"{name} {icon}", name][mode])
            b.setStyleSheet(f"padding:4px 0; border-radius:12px; background:{TINTS.get(icon, SOFT)}; font-size:{14 if mode == 0 else 9}px;")

    def status(self):
        row = QHBoxLayout()
        self.status_lbl = label("Pronto", 12)
        row.addWidget(self.status_lbl)
        row.addStretch()
        self.engine = combo("🟦 Ollama", "🟪 Strata", "🟩 llama.cpp", "🟦 ik_llama.cpp", "🟥 vLLM",
                            "🔷 LM Studio", "🟧 KoboldCpp", "🟫 ExLlamaV3")
        if HAVE_SWARM:
            saved = self._setting_get("ai_engine_ui", "🟦 Ollama")
            i = self.engine.findText(saved)
            if i >= 0:
                self.engine.setCurrentIndex(i)
            self.engine.currentTextChanged.connect(self._on_engine_changed)
        row.addWidget(self.engine)
        save = label("💾")
        save.setToolTip("Salvataggio automatico")
        row.addWidget(save)
        self.zoom_out_btn = button("−", "Zoom −", on_click=lambda: self._apply_zoom_delta(-10))
        self.zoom_in_btn = button("+", "Zoom +", on_click=lambda: self._apply_zoom_delta(10))
        self.zoom_reset_btn = button("↻", "Zoom 100%", on_click=lambda: self._set_zoom(100))
        for b in (self.zoom_out_btn, self.zoom_in_btn, self.zoom_reset_btn):
            b.setFixedSize(30, 30)
            b.setStyleSheet("padding:0px; min-height:0px; border-radius:15px; font-weight:bold;")
        self.zoom_lbl = QLabel(f"{self._zoom}%")
        self.zoom_lbl.setStyleSheet("color:#6b7280; font-size:12px; min-width:44px;")
        self.zoom_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.zoom_out_btn)
        row.addWidget(self.zoom_lbl)
        row.addWidget(self.zoom_in_btn)
        row.addWidget(self.zoom_reset_btn)
        return row

    def pages(self):
        w, box = page("Lavoro")
        self.work_title = label("…" if HAVE_SWARM else "Esempio: aggiungi la ricerca in rubrica", 16, True)
        box.addWidget(self.work_title)
        self.work_desc = QPlainTextEdit('  def cerca(rubrica, testo):\n-     return rubrica\n+     t = testo.lower()\n'
                                        '+     return [c for c in rubrica if t in c["nome"].lower()]'
                                        if not HAVE_SWARM else "")
        self.work_desc.setReadOnly(True)
        self.work_desc.setStyleSheet("font-family:monospace;")
        box.addWidget(self.work_desc, 1)
        self.work_status = label("✗ 1 test fallito: con il testo vuoto restituisce tutti i contatti"
                                 if not HAVE_SWARM else "", 13)
        box.addWidget(self.work_status)
        row = QHBoxLayout()
        row.addStretch()
        self.work_accept = button("Accetta", on_click=self._work_accept)
        self.work_accept.setEnabled(False)
        for b in (button("Correggi", primary=True, on_click=self._work_fix),
                  button("Annulla", on_click=self._work_cancel), self.work_accept):
            row.addWidget(b)
        box.addLayout(row)
        self.stack.addWidget(w)

        w, box = page("Plancia", "Cosa vuoi fare?")
        self.plancia_search = w.search_edit
        self._plancia_tiles = [(tile(*t), (t[1] + " " + t[2]).lower()) for t in TILES]
        box.addLayout(grid([tw for tw, _ in self._plancia_tiles], 4))
        box.addStretch()
        self.stack.addWidget(w)
        if self.plancia_search:
            self.plancia_search.textChanged.connect(self._filter_plancia_tiles)

        w, box = page("Documenti RAG", "Cerca dentro i tuoi documenti…")
        self.rag_search = w.search_edit
        if self.rag_search:
            self.rag_search.textChanged.connect(self._refresh_rag)
        drop = DropArea(self._ingest_files)
        row = QHBoxLayout(drop)
        row.setContentsMargins(24, 20, 24, 20)
        row.addWidget(label("📥  Trascina qui i tuoi documenti: l’assistente li userà per risponderti", 16, True), 1)
        row.addWidget(button("Sfoglia…", primary=True, on_click=self._browse_rag_files))
        box.addWidget(drop)
        chips = QHBoxLayout()
        for name, flt in (("Tutti", ""), ("🎧 Audio", "audio"), ("📕 PDF", "pdf"), ("📝 Testo", "text")):
            chips.addWidget(button(name, on_click=lambda _=False, f=flt: self._set_rag_filter(f)))
        chips.addStretch()
        box.addLayout(chips)
        columns = QHBoxLayout()
        self.rag_list = QListWidget()
        self.rag_list.itemClicked.connect(self._show_rag_preview)
        columns.addWidget(self.rag_list, 3)
        preview = QFrame()
        preview.setObjectName("panel")
        side = QVBoxLayout(preview)
        side.addWidget(label("Anteprima", 17, True))
        self.rag_preview = QPlainTextEdit()
        self.rag_preview.setReadOnly(True)
        self.rag_preview.setPlaceholderText("Il testo estratto compare qui")
        side.addWidget(self.rag_preview, 1)
        side.addWidget(button("Chiedi su questo documento", primary=True, on_click=self._ask_about_doc))
        side.addWidget(button("🗑️ Rimuovi", tip="Lo store RAG non supporta ancora la rimozione",
                              on_click=lambda: self._status("Rimozione documenti non supportata dallo store RAG")))
        columns.addWidget(preview, 2)
        box.addLayout(columns, 1)
        self.stack.addWidget(w)

        w, box = page("Circuiti")
        real_circuit = None
        if HAVE_SWARM:
            try:
                from GUI.circuit_panel import CircuitPanel
                real_circuit = CircuitPanel()
            except Exception:
                real_circuit = None
        if real_circuit is not None:
            box.addWidget(real_circuit, 1)
        else:
            spec = QPlainTextEdit('{"battery": "9V", "switch": "closed", "resistor": "330Ω", "led": true}')
            box.addWidget(spec, 1)
            box.addWidget(card("21,2 mA", "Corrente d’esempio, con LED a 2 V"))
        self.stack.addWidget(w)

        w, box = page("Miglioramenti")
        row = QHBoxLayout()
        row.addWidget(Spider(), 1)
        real_improvements = None
        if HAVE_SWARM:
            try:
                from GUI.improvements_panel import ImprovementsPanel
                real_improvements = ImprovementsPanel()
            except Exception:
                real_improvements = None
        if real_improvements is not None:
            row.addWidget(real_improvements, 1)
        else:
            row.addLayout(grid([card(v, n) for v, n in (("3/3", "D2/D4"), ("9/10", "Sysadmin S6"), ("9/10", "Planner C5"),
                                                        ("1749", "Test superati"), ("53", "Skill"), ("64", "Tool"))], 2), 1)
        box.addLayout(row, 1)
        self.stack.addWidget(w)

        w, box = page("Impostazioni", "Cerca: tema, lingua, temperatura…")
        sub = QStackedWidget()
        box.addWidget(SlantTabs(sub.setCurrentIndex))
        box.addWidget(sub, 1)
        style = combo("Solo icone", "Testo sotto", "Testo a destra", "Testo a sinistra", "Solo testo")
        style.setCurrentIndex(int(self._setting_get("prototype_button_style", 0) or 0))
        self.button_style(style.currentIndex())
        style.currentIndexChanged.connect(self._on_button_style)
        if HAVE_SWARM:
            from GUI.theme import theme as theme_mod
            self._themes = theme_mod.available_themes()
            theme = combo(*[theme_mod.theme_display_name(t) for t in self._themes])
            try:
                current = settings_store.get_theme()
                if current in self._themes:
                    theme.setCurrentIndex(self._themes.index(current))
            except Exception:
                pass
            theme.currentIndexChanged.connect(self._on_theme_changed)
            lang = combo("Italiano", "English")
            try:
                lang.setCurrentIndex(1 if settings_store.get_language() == "en" else 0)
            except Exception:
                pass
            lang.currentTextChanged.connect(
                lambda t: settings_store.set_language("en" if t == "English" else "it"))
            self.engine_setting = combo("🟦 Ollama", "🟪 Strata", "🟩 llama.cpp", "🟦 ik_llama.cpp", "🟥 vLLM",
                                        "🔷 LM Studio", "🟧 KoboldCpp", "🟫 ExLlamaV3")
            i = self.engine_setting.findText(self.engine.currentText())
            if i >= 0:
                self.engine_setting.setCurrentIndex(i)
            self.engine_setting.currentTextChanged.connect(self._on_engine_setting_changed)
            gpu = QCheckBox("Attivo")
            try:
                gpu.setChecked(bool(settings_store.is_gpu_available()))
            except Exception:
                pass
            warn = combo(_real_temp_warning())
            addr = QLineEdit(_real_ollama_host())
        else:
            theme = combo("Chiaro miele  ⚪🟡🔵", "Chiaro ghiaccio  ⚪🔵", "Chiaro menta  ⚪🟢")
            lang = combo("Italiano")
            self.engine_setting = combo("Ollama", "Strata", "llama.cpp", "vLLM")
            gpu = QCheckBox("Attivo")
            warn = combo("60 °C")
            addr = QLineEdit("localhost:11434")
        for rows in ([("Tema", theme), ("Lingua", lang), ("Pulsanti", style)],
                     [("Motore AI", self.engine_setting), ("Avviso temperatura", warn),
                      ("Salvataggio automatico", QCheckBox("Attivo"))],
                     [("Controlla prima di inviare", QCheckBox("Attivo")), ("Usa la scheda grafica", gpu),
                      ("Indirizzo del motore", addr)]):
            tab = QWidget()
            g = QGridLayout(tab)
            for i, (name, control) in enumerate(rows):
                g.addWidget(label(name, bold=True), i, 0)
                g.addWidget(control, i, 1)
            g.setRowStretch(len(rows), 1)
            g.setColumnStretch(1, 1)
            sub.addWidget(tab)
        models_tab = QWidget()
        models_box = QVBoxLayout(models_tab)
        models_box.setContentsMargins(0, 0, 0, 0)
        self.models_panel = None
        if HAVE_SWARM:
            try:
                from GUI.actors_panel import ActorsPanel
                panel = ActorsPanel()
                for back in panel.findChildren(QPushButton, "back_btn"):
                    back.hide()
                self.models_panel = panel
                models_box.addWidget(panel, 1)
            except Exception as e:
                models_box.addWidget(label(f"Modelli non disponibili: {e}", 12))
        else:
            models_box.addWidget(label(
                "La configurazione dei modelli (LLM, Decision, Timestral) è "
                "disponibile solo nel progetto completo.", 12))
        sub.addWidget(models_tab)
        self.models_settings_tab = models_tab
        self.settings_stack = sub
        labels_tab = QWidget()
        labels_box = QVBoxLayout(labels_tab)
        labels_box.addWidget(label(
            "Gestisci qui le etichette (tag) dei task: nome, colore, rinomina, "
            "eliminazione. Dal menu tasto destro su un task puoi assegnarle o "
            "rimuoverle; digita #nome nel comando per crearne una al volo.", 12))
        self.labels_settings_list = QListWidget()
        self.labels_settings_list.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection)
        self.labels_settings_list.itemDoubleClicked.connect(
            lambda _item=None: self._settings_rename_label())
        labels_box.addWidget(self.labels_settings_list, 1)
        label_btns = QHBoxLayout()
        for text, tip, handler in (
            ("➕ Nuova", "Crea una nuova etichetta", self._settings_new_label),
            ("✏️ Rinomina", "Rinomina l'etichetta selezionata", self._settings_rename_label),
            ("🎨 Colore", "Cambia il colore dell'etichetta selezionata", self._settings_color_label),
            ("🗑️ Elimina", "Elimina l'etichetta selezionata", self._settings_delete_label),
        ):
            label_btns.addWidget(button(text, tip, on_click=handler))
        label_btns.addStretch()
        labels_box.addLayout(label_btns)
        sub.addWidget(labels_tab)
        self.stack.addWidget(w)

    # --- helper messaggi di stato ------------------------------------------

    def _status(self, text):
        if hasattr(self, "status_lbl"):
            self.status_lbl.setText(text)

    # --- impostazioni persistenti (CONFIG/settings.json) -------------------

    def _setting_get(self, key, default):
        if not HAVE_SWARM:
            return default
        try:
            return settings_store.load_settings().get(key, default)
        except Exception:
            return default

    def _setting_set(self, key, value):
        if not HAVE_SWARM:
            return
        try:
            s = settings_store.load_settings()
            s[key] = value
            settings_store.save_settings(s)
        except Exception:
            pass

    def _on_engine_changed(self, text):
        self._setting_set("ai_engine_ui", text)
        if hasattr(self, "engine_setting"):
            self.engine_setting.blockSignals(True)
            i = self.engine_setting.findText(text)
            if i >= 0:
                self.engine_setting.setCurrentIndex(i)
            self.engine_setting.blockSignals(False)

    def _on_engine_setting_changed(self, text):
        self._setting_set("ai_engine_ui", text)
        self.engine.blockSignals(True)
        i = self.engine.findText(text)
        if i >= 0:
            self.engine.setCurrentIndex(i)
        self.engine.blockSignals(False)

    def _on_button_style(self, mode):
        self.button_style(mode)
        self._setting_set("prototype_button_style", int(mode))
        if getattr(self, "_zoom", 100) != 100:
            self._zoom_catchup()

    def _on_theme_changed(self, index):
        if not HAVE_SWARM:
            return
        name = self._themes[index]
        try:
            settings_store.set_theme(name)
            from GUI.theme import theme as theme_mod
            self._apply_app_stylesheet(theme_mod.load_stylesheet(name) + "\n" + QSS)
            self._apply_zoom_visual(self._zoom)
            self._status(f"Tema: {name}")
        except Exception as e:
            self._status(f"Errore tema: {e}")

    # --- zoom ----------------------------------------------------------------

    def _apply_zoom_delta(self, delta):
        self._set_zoom(max(70, min(180, self._zoom + delta)))

    def _apply_app_stylesheet(self, base_qss):
        """Installa il QSS app-level (tema + base) riscalato allo zoom."""
        self._app_qss_base = base_qss or ""
        self._refresh_app_qss()

    def _refresh_app_qss(self):
        base = getattr(self, "_app_qss_base", None)
        if base is None:
            return
        app = QApplication.instance()
        if app is None:
            return
        factor = max(0.5, min(2.0, self._zoom / 100.0))
        app.setStyleSheet(_zoom_scale_css(base, factor))

    def _apply_zoom_visual(self, level):
        """Riscala QSS app-level, font app e stylesheet inline allo zoom."""
        app = QApplication.instance()
        if app is None:
            return
        factor = max(0.5, min(2.0, int(level) / 100.0))
        try:
            f = app.font()
            f.setPointSizeF(10.5 * factor)
            app.setFont(f)
        except Exception:
            pass
        _zoom_apply_inline_styles(app, factor)
        self._refresh_app_qss()
        if hasattr(self, "zoom_lbl"):
            self.zoom_lbl.setText(f"{int(level)}%")

    def _zoom_catchup(self):
        """Ricattura i widget creati dopo l'ultimo zoom (pannelli, dialoghi)."""
        if int(getattr(self, "_zoom", 100)) == 100:
            return
        app = QApplication.instance()
        if app is None:
            return
        factor = max(0.5, min(2.0, self._zoom / 100.0))
        _zoom_apply_inline_styles(app, factor)

    def _set_zoom(self, level):
        self._zoom = int(level)
        if HAVE_SWARM:
            try:
                settings_store.set_zoom_level(self._zoom)
            except Exception:
                pass
        self._apply_zoom_visual(self._zoom)

    def keyPressEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if event.key() in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
                self._apply_zoom_delta(10)
                return
            if event.key() == Qt.Key.Key_Minus:
                self._apply_zoom_delta(-10)
                return
            if event.key() == Qt.Key.Key_0:
                self._set_zoom(100)
                return
        return super().keyPressEvent(event)

    # --- progetti ------------------------------------------------------------

    def _on_project_changed(self, path):
        if not path:
            return
        self._current_project_path = path
        self._status(f"Progetto: {Path(path).name}")
        self._refresh_files()
        self._refresh_tasks()
        self._refresh_work_page()

    def get_current_project_path(self):
        """Compatibilità con interfaccia ControlCenter (usata da dialog/drawer)."""
        return self._current_project_path or str(BASE_DIR / 'project')

    def _project_root(self):
        p = Path(self._current_project_path) if self._current_project_path else (BASE_DIR / "project")
        return p if p.is_dir() else (BASE_DIR / "project")

    def _install_context_menus(self):
        # Archivio progetto
        self.files_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.files_list.customContextMenuRequested.connect(self._files_context_menu)
        self.files_list.itemDoubleClicked.connect(self._open_selected_file)
        self.files_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        # Lavori e compiti
        self.tasks_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tasks_list.customContextMenuRequested.connect(self._tasks_context_menu)
        self.tasks_list.itemDoubleClicked.connect(self._show_task_details)
        self.tasks_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        # Drag&drop: trascina un task sopra un altro per renderlo figlio
        self.tasks_list.setDragEnabled(True)
        self.tasks_list.setAcceptDrops(True)
        self.tasks_list.setDropIndicatorShown(True)
        self.tasks_list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.tasks_list.setDefaultDropAction(Qt.DropAction.MoveAction)
        orig_drop = self.tasks_list.dropEvent
        def _tasks_drop_event(event, _orig=orig_drop, self=self):
            selected = self.tasks_list.selectedItems()
            _orig(event)
            # dopo il move visivo, persisti il parent nel DB
            for it in selected:
                tid = it.data(0, Qt.ItemDataRole.UserRole)
                parent_item = it.parent()
                parent_id = parent_item.data(0, Qt.ItemDataRole.UserRole) if parent_item else None
                self._set_task_parent(str(tid), str(parent_id) if parent_id else None)
            self._refresh_tasks()
        self.tasks_list.dropEvent = _tasks_drop_event

    def _files_context_menu(self, pos):
        item = self.files_list.itemAt(pos)
        menu = QMenu(self)
        menu.addAction("Apri", self._open_selected_file)
        menu.addAction("Apri cartella progetto", self._open_project_folder)
        menu.addAction("Copia percorso", self._copy_file_path)
        menu.addSeparator()
        menu.addAction("➕ Nuovo file", self._new_file)
        menu.addAction("📁 Nuova cartella", self._new_folder)
        menu.addAction("✏️ Rinomina", self._rename_file)
        menu.addAction("🔄 Aggiorna", self._refresh_files)
        menu.addAction("☐ Seleziona tutti / Deseleziona", self._toggle_file_selection)
        menu.addSeparator()
        act_del = menu.addAction("🗑️ Elimina", self._delete_file)
        if item is None:
            act_del.setEnabled(False)
        menu.exec(self.files_list.mapToGlobal(pos))

    def _toggle_file_selection(self):
        if self.files_list.selectedItems():
            self.files_list.clearSelection()
            self._status("Selezione file annullata")
        else:
            self.files_list.selectAll()
            self._status("Tutti i file selezionati")

    def _open_selected_file(self, item=None, _col=None):
        if isinstance(item, int):
            item = None
        if item is None:
            item = self.files_list.currentItem()
        if item is None:
            self._status("Seleziona un file")
            return
        path = Path(item.data(0, Qt.ItemDataRole.UserRole) or "")
        if not path.exists():
            self._status("File non trovato")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _tasks_context_menu(self, pos):
        item = self.tasks_list.itemAt(pos)
        if item is not None and item is not self.tasks_list.currentItem():
            self.tasks_list.setCurrentItem(item)
        task_id = (str(item.data(0, Qt.ItemDataRole.UserRole) or "")
                   if item is not None else str(self._selected_task_id() or ""))
        menu = QMenu(self)
        menu.addAction("Dettagli / Mostra nel Lavoro", self._show_task_details)
        menu.addSeparator()
        label_menu = menu.addMenu("🏷️ Etichetta")
        self._populate_task_label_menu(label_menu, task_id)
        menu.addSeparator()
        menu.addAction("🔄 Aggiorna", self._refresh_tasks)
        menu.addAction("➕ Nuovo task", self._new_task)
        menu.addAction("☐ Seleziona tutti / Deseleziona", self._toggle_task_selection)
        menu.addSeparator()
        act_reset = menu.addAction("↩️ Rimetti in coda", self._task_reset_selected)
        act_stop = menu.addAction("⏹️ Ferma", self._task_stop_selected)
        act_approve = menu.addAction("✅ Approva", self._task_approve_selected)
        menu.addSeparator()
        act_del = menu.addAction("🗑️ Elimina", self._delete_task)
        menu.addAction("🧹 Pulisci completati", self._clear_done_tasks)
        has = bool(task_id) and item is not None
        for a in (act_reset, act_stop, act_approve, act_del):
            a.setEnabled(has)
        menu.exec(self.tasks_list.mapToGlobal(pos))

    def _show_task_details(self, item=None, _col=None):
        if isinstance(item, int):
            item = None
        if item is None:
            item = self.tasks_list.currentItem()
        if item is None:
            return
        tid = item.data(0, Qt.ItemDataRole.UserRole)
        if not tid:
            return
        # Usa il dialog dettagli completo del FileTreeDrawer reale (tempo, test, file, log, ecc.)
        helper = getattr(self, '_details_helper', None)
        if helper is not None:
            try:
                helper._current_project_path = self._current_project_path
                helper.main_win = self
                helper._show_task_details(str(tid))
                return
            except Exception as e:
                self._status(f"Dettagli completi non disponibili: {e}")
        # Fallback minimale
        try:
            tasks = load_tasks(self._current_project_path or None)
            t = next((x for x in tasks if str(x.get("id")) == str(tid)), None)
        except Exception:
            t = None
        if not t:
            self._status("Task non trovato")
            return
        self._work_task_id = str(t.get("id", ""))
        status = t.get("status", "")
        glyph = _STATUS_GLYPH.get(status, "•")
        self.work_title.setText(t.get("title", "")[:80])
        desc = t.get("description") or t.get("result") or "(nessuna descrizione)"
        self.work_desc.setPlainText(str(desc)[:4000])
        labels = self._task_labels(t)
        label_suffix = ("  ·  🏷 " + ", ".join(f"#{l}" for l in labels)) if labels else ""
        self.work_status.setText(
            f"{glyph}  stato: {status}  ·  id: {self._work_task_id}{label_suffix}")
        self.work_accept.setEnabled(status == "awaiting_human_approval")
        try:
            self.stack.setCurrentIndex(0)
        except Exception:
            pass

    def _task_reset_selected(self):
        tid = self._selected_task_id()
        if not tid: return
        try:
            reset_task(tid, self._current_project_path or None)
            self._status("Task rimesso in coda")
            self._refresh_tasks(); self._refresh_work_page()
        except Exception as e:
            self._status(f"Errore: {e}")

    def _task_stop_selected(self):
        tid = self._selected_task_id()
        if not tid: return
        try:
            stop_task(tid)
            self._status("Task fermato")
            self._refresh_tasks(); self._refresh_work_page()
        except Exception as e:
            self._status(f"Errore: {e}")

    def _task_approve_selected(self):
        tid = self._selected_task_id()
        if not tid: return
        try:
            approve_task(tid, self._current_project_path or None)
            self._status("Task approvato")
            self._refresh_tasks(); self._refresh_work_page()
        except Exception as e:
            self._status(f"Errore: {e}")

    def _set_task_parent(self, task_id: str, parent_id: str | None):
        # Imposta parent di un task (drag&drop).
        if not HAVE_SWARM or not task_id:
            return
        if parent_id == task_id:
            return
        try:
            import sqlite3
            db_path = BASE_DIR / 'tasks' / 'queue.db'
            if not db_path.exists():
                return
            con = sqlite3.connect(str(db_path))
            con.execute("UPDATE tasks SET parent=? WHERE id=?", (parent_id, task_id))
            con.commit()
            con.close()
        except Exception as e:
            self._status(f"Errore spostamento task: {e}")

    # --- Archivio progetto (file reali) --------------------------------------

    def _refresh_files(self):
        if not HAVE_SWARM:
            return
        root = self._project_root()
        self.files_list.clear()
        self.files_list.setHeaderHidden(True)
        count = 0

        def add_dir(parent_item, dir_path: Path, depth: int):
            nonlocal count
            if depth > 6 or count >= 400:
                return
            try:
                entries = sorted(dir_path.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))
            except Exception:
                return
            for pth in entries:
                if count >= 400:
                    return
                name = pth.name
                if name.startswith('.'):
                    continue
                label = ("📁  " if pth.is_dir() else "📄  ") + name
                it = QTreeWidgetItem([label])
                it.setData(0, Qt.ItemDataRole.UserRole, str(pth))
                if parent_item is None:
                    self.files_list.addTopLevelItem(it)
                else:
                    parent_item.addChild(it)
                count += 1
                if pth.is_dir():
                    add_dir(it, pth, depth + 1)

        try:
            add_dir(None, root, 0)
            self.files_list.expandToDepth(0)
        except Exception as e:
            self._status(f"Errore lettura file: {e}")

    def _new_file(self):
        if not HAVE_SWARM:
            self._status("Funzione disponibile solo nel progetto completo")
            return
        name, ok = QInputDialog.getText(self, "Nuovo file",
                                        "Nome del file (relativo alla cartella progetto):")
        name = (name or "").strip().replace("\\", "/")
        if not ok or not name:
            return
        root = self._project_root().resolve()
        target = (root / name).resolve()
        if root != target and root not in target.parents:
            self._status("Percorso fuori dal progetto: operazione annullata")
            return
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                target.touch()
        except Exception as e:
            self._status(f"Errore creazione file: {e}")
            return
        self._refresh_files()

    def _new_folder(self):
        if not HAVE_SWARM:
            self._status("Funzione disponibile solo nel progetto completo")
            return
        name, ok = QInputDialog.getText(self, "Nuova cartella",
                                        "Nome cartella (relativa al progetto):")
        name = (name or "").strip().replace("\\", "/")
        if not ok or not name:
            return
        root = self._project_root().resolve()
        target = (root / name).resolve()
        if root != target and root not in target.parents:
            self._status("Percorso fuori dal progetto: operazione annullata")
            return
        try:
            target.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            self._status(f"Errore creazione cartella: {e}")
            return
        self._refresh_files()

    def _rename_file(self):
        if not HAVE_SWARM:
            self._status("Funzione disponibile solo nel progetto completo")
            return
        item = self.files_list.currentItem()
        if item is None:
            self._status("Seleziona prima un file/cartella")
            return
        path = Path(item.data(0, Qt.ItemDataRole.UserRole))
        root = self._project_root().resolve()
        resolved = path.resolve()
        if root not in resolved.parents and resolved != root:
            self._status("Rinomina consentita solo dentro la cartella progetto")
            return
        new_name, ok = QInputDialog.getText(self, "Rinomina", "Nuovo nome:", text=path.name)
        new_name = (new_name or "").strip()
        if not ok or not new_name or new_name == path.name:
            return
        target = resolved.with_name(new_name)
        if root not in target.parents:
            self._status("Percorso fuori dal progetto")
            return
        try:
            resolved.rename(target)
        except Exception as e:
            self._status(f"Errore rinomina: {e}")
            return
        self._refresh_files()

    def _copy_file_path(self):
        item = self.files_list.currentItem()
        if item is None:
            self._status("Seleziona un file")
            return
        path = str(item.data(0, Qt.ItemDataRole.UserRole) or "")
        QApplication.clipboard().setText(path)
        self._status(f"Percorso copiato: {Path(path).name}")

    def _open_project_folder(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._project_root())))

    def _delete_file(self):
        if not HAVE_SWARM:
            self._status("Funzione disponibile solo nel progetto completo")
            return
        item = self.files_list.currentItem()
        if item is None:
            self._status("Seleziona prima un file nell’archivio progetto")
            return
        path = Path(item.data(0, Qt.ItemDataRole.UserRole))
        root = self._project_root().resolve()
        resolved = path.resolve()
        if root not in resolved.parents:
            self._status("Eliminazione consentita solo dentro la cartella progetto")
            return
        reply = QMessageBox.question(self, "Elimina", f"Eliminare «{path.name}»?",
                                     QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply != QMessageBox.StandardButton.Yes:
            return
        try:
            if resolved.is_dir():
                shutil.rmtree(resolved)
            else:
                resolved.unlink()
        except Exception as e:
            self._status(f"Errore eliminazione: {e}")
            return
        self._refresh_files()

    # --- Lavori e compiti (coda task reale) ----------------------------------

    def _refresh_tasks(self):
        if not HAVE_SWARM:
            return
        try:
            tasks = load_tasks(self._current_project_path or None)
        except Exception as e:
            self._status(f"Errore lettura coda: {e}")
            return
        self.tasks_list.clear()
        self.tasks_list.setHeaderHidden(True)

        # indicizza per id e costruisci albero (parent -> figli)
        by_id = {str(t.get('id')): t for t in tasks}
        children = {}
        roots = []
        for t in tasks:
            tid = str(t.get('id'))
            parent = t.get('parent')
            parent = str(parent) if parent else None
            if parent and parent in by_id and parent != tid:
                children.setdefault(parent, []).append(t)
            else:
                roots.append(t)

        def make_item(t):
            glyph = _STATUS_GLYPH.get(t.get("status", ""), "•")
            title = t.get("title", "")[:70]
            labels = self._task_labels(t)
            suffix = ("  🏷 " + ", ".join(f"#{l}" for l in labels)) if labels else ""
            it = QTreeWidgetItem([f"{glyph}  {title}{suffix}"])
            it.setData(0, Qt.ItemDataRole.UserRole, str(t.get("id", "")))
            tip = str(t.get("title", ""))
            if labels:
                tip += "\nEtichette: " + ", ".join(f"#{l}" for l in labels)
            it.setToolTip(0, tip)
            return it

        def add_children(parent_item, parent_id):
            for ch in children.get(parent_id, []):
                cit = make_item(ch)
                parent_item.addChild(cit)
                add_children(cit, str(ch.get('id')))

        # mostra più recenti in alto tra i root
        for t in reversed(roots[-80:]):
            it = make_item(t)
            self.tasks_list.addTopLevelItem(it)
            add_children(it, str(t.get('id')))
        self.tasks_list.expandToDepth(1)

    def _selected_task_id(self):
        item = self.tasks_list.currentItem()
        return item.data(0, Qt.ItemDataRole.UserRole) if item else ""

    def _new_task(self):
        if not HAVE_SWARM:
            self._status("Funzione disponibile solo nel progetto completo")
            return
        title, ok = QInputDialog.getText(self, "Nuovo task", "Titolo del task:")
        title = (title or "").strip()
        if not ok or not title:
            return
        try:
            add_task(title, "", "", "code", self._current_project_path or None)
        except Exception as e:
            self._status(f"Errore creazione task: {e}")
            return
        self._refresh_tasks()
        self._refresh_work_page()

    def _delete_task(self):
        if not HAVE_SWARM:
            self._status("Funzione disponibile solo nel progetto completo")
            return
        tid = self._selected_task_id()
        if not tid:
            self._status("Seleziona prima un task")
            return
        try:
            delete_task(tid, self._current_project_path or None)
        except Exception as e:
            self._status(f"Errore eliminazione task: {e}")
            return
        self._refresh_tasks()
        self._refresh_work_page()

    def _clear_done_tasks(self):
        if not HAVE_SWARM:
            self._status("Funzione disponibile solo nel progetto completo")
            return
        try:
            n = cleanup_done_tasks(self._current_project_path or None)
        except Exception as e:
            self._status(f"Errore pulizia coda: {e}")
            return
        self._status(f"Pulizia coda: {n} task completati rimossi")
        self._refresh_tasks()

    def _toggle_task_selection(self):
        # Seleziona tutti / deseleziona tutti
        if self.tasks_list.selectedItems():
            self.tasks_list.clearSelection()
            self._status("Selezione task annullata")
            selected = False
        else:
            self.tasks_list.selectAll()
            self._status("Tutti i task selezionati")
            selected = True
        # aggiorna icona pulsante (☐ / ☑)
        for b, icon, name in getattr(self, 'tool_buttons', []):
            if icon in ('☐', '☑') and name.startswith('Seleziona'):
                b._icon = '☑' if selected else '☐'
                b.setToolTip('Deseleziona tutti' if selected else 'Seleziona tutti')
                # preserva modalità testo/icona corrente
                mode = getattr(self, '_button_mode', 1)
                ic = '☑' if selected else '☐'
                nm = 'Deseleziona tutti' if selected else 'Seleziona tutti'
                b.setText([ic, f"{ic}\n{nm}", f"{ic} {nm}", f"{nm} {ic}", nm][mode])
                # aggiorna tupla di riferimento
                try:
                    idx = self.tool_buttons.index((b, icon, name))
                    self.tool_buttons[idx] = (b, ic, nm)
                except Exception:
                    pass
                break

    # --- etichette (tag) dei task --------------------------------------------

    def _task_labels(self, task):
        """Etichette di un task normalizzate (lista, JSON stringa o NULL)."""
        labels = (task or {}).get("labels") or []
        if isinstance(labels, str):
            import json as _json
            try:
                parsed = _json.loads(labels)
                labels = parsed if isinstance(parsed, list) else []
            except Exception:
                labels = []
        return [str(name) for name in labels if str(name).strip()]

    def _task_by_id(self, task_id):
        try:
            for task in load_tasks(self._current_project_path or None):
                if str(task.get("id")) == str(task_id):
                    return task
        except Exception:
            pass
        return None

    def _labels_changed(self, message=None):
        self._refresh_tasks()
        self._refresh_work_page()
        self._settings_refresh_labels()
        if message:
            self._status(message)

    def _populate_task_label_menu(self, label_menu, task_id):
        if not HAVE_SWARM:
            act = label_menu.addAction("Disponibile solo nel progetto completo")
            act.setEnabled(False)
            return
        if not task_id:
            act = label_menu.addAction("Seleziona un task")
            act.setEnabled(False)
            return
        try:
            from CORE import labels as L
            from GUI.label_swatch import make_swatch
            task = self._task_by_id(task_id)
            labels = self._task_labels(task)
            all_labels = L.list_labels()
            for lab in all_labels:
                mark = "✓ " if lab["name"] in labels else "   "
                act = label_menu.addAction(
                    make_swatch(lab["color"]),
                    f"{mark}{lab['name']}  {lab['color']}")
                act.triggered.connect(
                    lambda _=False, tid=task_id, n=lab["name"]:
                    self._toggle_task_label(tid, n))
            if not all_labels:
                hint = label_menu.addAction("Nessuna etichetta registrata")
                hint.setEnabled(False)
            label_menu.addSeparator()
            label_menu.addAction(
                "➕ Nuova etichetta...",
                lambda _=False, tid=task_id: self._new_task_label(tid))
            label_menu.addAction(
                "✏️ Rinomina etichetta...",
                lambda _=False: self._rename_task_label())
            label_menu.addAction(
                "🎨 Cambia colore etichetta...",
                lambda _=False: self._change_task_label_color())
            label_menu.addAction(
                "🗑️ Elimina etichetta...",
                lambda _=False: self._remove_task_label())
            act_clear = label_menu.addAction(
                "🧹 Rimuovi tutte dal task",
                lambda _=False, tid=task_id: self._clear_task_labels(tid))
            act_clear.setEnabled(bool(labels))
        except Exception as e:
            act = label_menu.addAction(f"Errore etichette: {e}")
            act.setEnabled(False)

    def _toggle_task_label(self, task_id, label_name):
        if not HAVE_SWARM:
            return
        try:
            from CORE import labels as L
            task = self._task_by_id(task_id)
            if not task:
                self._status("Task non trovato")
                return
            labels = self._task_labels(task)
            if label_name in labels:
                labels = [name for name in labels if name != label_name]
            else:
                info = L.get_or_create_label(label_name)
                labels.append(info["name"])
            update_task_labels(task_id, labels, self._current_project_path or None)
            self._labels_changed(
                "Etichette task: "
                + (", ".join(f"#{name}" for name in labels) if labels else "nessuna"))
        except Exception as e:
            self._status(f"Errore etichette task: {e}")

    def _new_task_label(self, task_id=None):
        if not HAVE_SWARM:
            return
        task_id = task_id or self._selected_task_id()
        if not task_id:
            self._status("Seleziona prima un task")
            return
        name, ok = QInputDialog.getText(self, "Nuova etichetta", "Nome etichetta:")
        name = (name or "").strip().lstrip("#").strip()
        if not ok or not name:
            return
        try:
            from CORE import labels as L
            task = self._task_by_id(task_id)
            if not task:
                self._status("Task non trovato")
                return
            info = L.get_or_create_label(name)
            labels = self._task_labels(task)
            if info["name"] not in labels:
                labels.append(info["name"])
            update_task_labels(task_id, labels, self._current_project_path or None)
            self._labels_changed(f"Etichetta aggiunta: #{info['name']}")
        except Exception as e:
            self._status(f"Errore nuova etichetta: {e}")

    def _clear_task_labels(self, task_id=None):
        if not HAVE_SWARM:
            return
        task_id = task_id or self._selected_task_id()
        if not task_id:
            self._status("Seleziona prima un task")
            return
        try:
            update_task_labels(task_id, [], self._current_project_path or None)
            self._labels_changed("Etichette rimosse dal task")
        except Exception as e:
            self._status(f"Errore rimozione etichette: {e}")

    def _rename_task_label(self, task_id=None):
        if not HAVE_SWARM:
            return
        try:
            from CORE import labels as L
            from GUI.label_actions import rename_label_everywhere
            names = [lab["name"] for lab in L.list_labels()]
            if not names:
                self._status("Nessuna etichetta registrata")
                return
            old, ok = QInputDialog.getItem(
                self, "Rinomina etichetta", "Etichetta da rinominare:",
                names, 0, False)
            if not ok or not old:
                return
            new, ok2 = QInputDialog.getText(
                self, "Rinomina etichetta", "Nuovo nome:", text=old)
            new = (new or "").strip().lstrip("#").strip()
            if not ok2 or not new or new == old:
                return
            if not rename_label_everywhere(
                    old, new, self._current_project_path or None):
                QMessageBox.warning(
                    self, "Rinomina etichetta",
                    f"Impossibile rinominare «{old}» in «{new}»: "
                    "nome vuoto o già esistente.")
                return
            self._labels_changed(f"Etichetta rinominata: #{old} → #{new}")
        except Exception as e:
            self._status(f"Errore rinomina etichetta: {e}")

    def _change_task_label_color(self, task_id=None):
        if not HAVE_SWARM:
            return
        try:
            from CORE import labels as L
            names = [lab["name"] for lab in L.list_labels()]
            if not names:
                self._status("Nessuna etichetta registrata")
                return
            name, ok = QInputDialog.getItem(
                self, "Cambia colore", "Etichetta:", names, 0, False)
            if not ok or not name:
                return
            picked = QColorDialog.getColor(
                QColor(L.get_color(name)), self, "Colore etichetta")
            if not picked.isValid():
                return
            L.set_color(name, picked.name())
            self._labels_changed(f"Colore etichetta #{name}: {picked.name()}")
        except Exception as e:
            self._status(f"Errore cambio colore: {e}")

    def _remove_task_label(self, task_id=None):
        if not HAVE_SWARM:
            return
        try:
            from CORE import labels as L
            from GUI.label_actions import delete_label_everywhere
            names = [lab["name"] for lab in L.list_labels()]
            if not names:
                self._status("Nessuna etichetta registrata")
                return
            name, ok = QInputDialog.getItem(
                self, "Elimina etichetta", "Etichetta da eliminare:",
                names, 0, False)
            if not ok or not name:
                return
            reply = QMessageBox.question(
                self, "Elimina etichetta",
                f"Eliminare l'etichetta «{name}»?\n"
                "Verrà rimossa anche dai task che la usano.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if reply != QMessageBox.StandardButton.Yes:
                return
            if not delete_label_everywhere(
                    name, self._current_project_path or None):
                self._status("Etichetta non trovata nel registro")
                return
            self._labels_changed(f"Etichetta eliminata: #{name}")
        except Exception as e:
            self._status(f"Errore eliminazione etichetta: {e}")

    # --- gestione etichette in Impostazioni -----------------------------------

    def _settings_refresh_labels(self):
        lst = getattr(self, "labels_settings_list", None)
        if lst is None:
            return
        lst.clear()
        if not HAVE_SWARM:
            lst.addItem("Disponibile solo nel progetto completo")
            return
        try:
            from CORE import labels as L
            from GUI.label_swatch import make_swatch
            labels = L.list_labels()
        except Exception as e:
            lst.addItem(f"Errore lettura etichette: {e}")
            return
        for lab in labels:
            item = QListWidgetItem(
                make_swatch(lab["color"]),
                f"{lab['name']}   {lab['color']}")
            item.setData(Qt.ItemDataRole.UserRole, lab["name"])
            item.setToolTip(f"#{lab['name']} — {lab['color']}")
            lst.addItem(item)
        if not labels:
            lst.addItem("Nessuna etichetta registrata")

    def _settings_selected_label(self):
        if not HAVE_SWARM:
            return ""
        lst = getattr(self, "labels_settings_list", None)
        if lst is not None:
            item = lst.currentItem()
            if item is not None:
                value = item.data(Qt.ItemDataRole.UserRole)
                if value:
                    return str(value)
        try:
            from CORE import labels as L
            names = [lab["name"] for lab in L.list_labels()]
        except Exception:
            names = []
        if not names:
            self._status("Nessuna etichetta registrata")
            return ""
        name, ok = QInputDialog.getItem(
            self, "Etichetta", "Scegli etichetta:", names, 0, False)
        return name if ok and name else ""

    def _settings_new_label(self):
        if not HAVE_SWARM:
            return
        name, ok = QInputDialog.getText(
            self, "Nuova etichetta", "Nome etichetta:")
        name = (name or "").strip().lstrip("#").strip()
        if not ok or not name:
            return
        try:
            from CORE import labels as L
            color = L.COLOR_NAMES.get(name.lower())
            if color is None:
                picked = QColorDialog.getColor(
                    QColor(L.get_color(name)), self, "Colore etichetta")
                if not picked.isValid():
                    return
                color = picked.name()
            info = L.get_or_create_label(name)
            L.set_color(info["name"], color)
            self._labels_changed(f"Etichetta creata: #{info['name']} ({color})")
        except Exception as e:
            self._status(f"Errore creazione etichetta: {e}")

    def _settings_rename_label(self):
        if not HAVE_SWARM:
            return
        old = self._settings_selected_label()
        if not old:
            return
        new, ok = QInputDialog.getText(
            self, "Rinomina etichetta", "Nuovo nome:", text=old)
        new = (new or "").strip().lstrip("#").strip()
        if not ok or not new or new == old:
            return
        try:
            from GUI.label_actions import rename_label_everywhere
            if not rename_label_everywhere(
                    old, new, self._current_project_path or None):
                QMessageBox.warning(
                    self, "Rinomina etichetta",
                    f"Impossibile rinominare «{old}» in «{new}»: "
                    "nome vuoto o già esistente.")
                return
            self._labels_changed(f"Etichetta rinominata: #{old} → #{new}")
        except Exception as e:
            self._status(f"Errore rinomina etichetta: {e}")

    def _settings_color_label(self):
        if not HAVE_SWARM:
            return
        name = self._settings_selected_label()
        if not name:
            return
        try:
            from CORE import labels as L
            picked = QColorDialog.getColor(
                QColor(L.get_color(name)), self, "Colore etichetta")
            if not picked.isValid():
                return
            L.set_color(name, picked.name())
            self._labels_changed(f"Colore etichetta #{name}: {picked.name()}")
        except Exception as e:
            self._status(f"Errore cambio colore: {e}")

    def _settings_delete_label(self):
        if not HAVE_SWARM:
            return
        name = self._settings_selected_label()
        if not name:
            return
        reply = QMessageBox.question(
            self, "Elimina etichetta",
            f"Eliminare l'etichetta «{name}»?\n"
            "Verrà rimossa anche dai task che la usano.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply != QMessageBox.StandardButton.Yes:
            return
        try:
            from GUI.label_actions import delete_label_everywhere
            if not delete_label_everywhere(
                    name, self._current_project_path or None):
                self._status("Etichetta non trovata nel registro")
                return
            self._labels_changed(f"Etichetta eliminata: #{name}")
        except Exception as e:
            self._status(f"Errore eliminazione etichetta: {e}")

    # --- pagina Lavoro (task attivo) -----------------------------------------

    def _refresh_work_page(self):
        if not HAVE_SWARM:
            return
        try:
            tasks = load_tasks(self._current_project_path or None)
        except Exception:
            tasks = []
        active = next((t for t in tasks if t.get("status") in _ACTIVE_STATUSES), None)
        if active is None and tasks:
            active = tasks[-1]
        if active is None:
            self._work_task_id = ""
            self.work_title.setText("Nessun task in coda")
            self.work_desc.setPlainText("Scrivi un comando nella barra in basso per creare il primo task.")
            self.work_status.setText("")
            self.work_accept.setEnabled(False)
            return
        self._work_task_id = str(active.get("id", ""))
        status = active.get("status", "")
        glyph = _STATUS_GLYPH.get(status, "•")
        self.work_title.setText(active.get("title", "")[:80])
        desc = active.get("description") or active.get("result") or "(nessuna descrizione)"
        self.work_desc.setPlainText(str(desc)[:4000])
        labels = self._task_labels(active)
        label_suffix = ("  ·  🏷 " + ", ".join(f"#{l}" for l in labels)) if labels else ""
        self.work_status.setText(
            f"{glyph}  stato: {status}  ·  id: {self._work_task_id}{label_suffix}")
        self.work_accept.setEnabled(status == "awaiting_human_approval")

    def _work_fix(self):
        if not HAVE_SWARM or not self._work_task_id:
            return
        try:
            reset_task(self._work_task_id, self._current_project_path or None)
            self._status("Task rimesso in coda")
        except Exception as e:
            self._status(f"Errore: {e}")
        self._refresh_work_page()
        self._refresh_tasks()

    def _work_cancel(self):
        if not HAVE_SWARM or not self._work_task_id:
            return
        try:
            stop_task(self._work_task_id)
            self._status("Task fermato")
        except Exception as e:
            self._status(f"Errore: {e}")
        self._refresh_work_page()
        self._refresh_tasks()

    def _work_accept(self):
        if not HAVE_SWARM or not self._work_task_id:
            return
        try:
            approve_task(self._work_task_id)
            self._status("Task approvato")
        except Exception as e:
            self._status(f"Errore: {e}")
        self._refresh_work_page()
        self._refresh_tasks()

    def show_menu(self):
        menu = QMenu(self)
        mapping = {"Lavoro": 0, "Plancia": 1, "Documenti RAG": 2, "Circuiti": 3, "Miglioramenti": 4, "Impostazioni": 5}
        for name, idx in mapping.items():
            menu.addAction(name, lambda checked=False, i=idx: self.stack.setCurrentIndex(i))
        menu.addSeparator()
        menu.addAction("Credits / Info", self._show_credits)
        menu.exec(self.sender().mapToGlobal(self.sender().rect().bottomLeft()))

    def _show_credits(self):
        try:
            from GUI.credits_overlay import CreditsOverlay
            ov = CreditsOverlay(self.centralWidget())
            ov.closed.connect(ov.deleteLater)
            cw = self.centralWidget().size()
            ov.scale_to(cw.width() - 24, cw.height() - 24)
            ov.move(max(12, (cw.width() - ov.width()) // 2), max(12, (cw.height() - ov.height()) // 2))
            ov.show(); ov.raise_()
            self._credits_overlay = ov
        except Exception as e:
            self._status(f"Credits non disponibili: {e}")

    # --- Plancia: pannelli reali ----------------------------------------------

    def _install_esc_close(self, win):
        try:
            from PyQt6.QtGui import QShortcut, QKeySequence
            sc = QShortcut(QKeySequence(Qt.Key.Key_Escape), win)
            sc.activated.connect(win.close)
            # tieni riferimento per non farlo garbage-collect
            if not hasattr(win, '_esc_shortcuts'):
                win._esc_shortcuts = []
            win._esc_shortcuts.append(sc)
        except Exception:
            pass

    def open_real_panel(self, key):
        if not HAVE_SWARM:
            self._status("Prototipo: funzione disponibile solo nel progetto completo")
            return
        entry = _REAL_PANELS.get(key)
        if entry is None:
            return
        mod_name, cls_name, title = entry
        try:
            import importlib
            cls = getattr(importlib.import_module(mod_name), cls_name)
            if key == "audit_project":
                win = cls()
                # preseleziona progetto corrente se il pannello lo supporta
                try:
                    proj = self._current_project_path or str(BASE_DIR / "project")
                    if hasattr(win, "set_project"):
                        win.set_project(proj)
                    elif hasattr(win, "project_combo"):
                        idx = win.project_combo.findText(Path(proj).name)
                        if idx >= 0:
                            win.project_combo.setCurrentIndex(idx)
                except Exception:
                    pass
            elif key == "coda":
                win = cls(get_project_path=lambda: self._current_project_path or None)
            else:
                win = cls()
            win.setWindowTitle(f"Byte SwarmY · {title}")
            win.resize(980, 640)
            self._install_esc_close(win)
            win.show()
            self._open_windows.append(win)
            self._zoom_catchup()
            self._status(f"Aperto: {title}")
        except Exception as e:
            self._status(f"Impossibile aprire «{title}»: {e}")

    def _sync_play_icon(self):
        try:
            self._sync_toggle_icon()
        except Exception:
            pass

    # --- Documenti RAG ---------------------------------------------------------

    def _set_rag_filter(self, flt):
        self._rag_filter = flt
        self._refresh_rag()

    def _filter_plancia_tiles(self, text=""):
        q = (text or "").strip().lower()
        for w, hay in getattr(self, '_plancia_tiles', []):
            w.setVisible((not q) or (q in hay))

    def _refresh_rag(self):
        if not HAVE_SWARM:
            return
        try:
            from CORE.rag_store import list_docs
            docs = list_docs()
        except Exception:
            docs = []
        self.rag_list.clear()
        q = (self.rag_search.text().strip().lower() if getattr(self, 'rag_search', None) else "")
        for d in docs:
            if self._rag_filter and _rag_class(d.ext) != self._rag_filter:
                continue
            if q and q not in d.name.lower():
                continue
            it = QListWidgetItem(f"{_rag_icon(d.ext)}  {d.name}\n"
                                 f"      {d.ext.upper()} · {d.chars} caratteri   ✓ pronto")
            it.setData(Qt.ItemDataRole.UserRole, d.doc_id)
            it.setData(Qt.ItemDataRole.UserRole + 1, d.name)
            self.rag_list.addItem(it)

    def _show_rag_preview(self, item):
        doc_id = item.data(0, Qt.ItemDataRole.UserRole)
        self._rag_doc_name = item.data(0, Qt.ItemDataRole.UserRole + 1) or ""
        try:
            from CORE.rag_store import read_doc
            text = read_doc(doc_id)
        except Exception as e:
            text = f"(anteprima non disponibile: {e})"
        self.rag_preview.setPlainText(str(text)[:1200] + ("…" if len(str(text)) > 1200 else ""))

    def _browse_rag_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Documenti da aggiungere", str(BASE_DIR))
        self._ingest_files(files)

    def _ingest_files(self, files):
        if not files:
            return
        names = []
        for f in files:
            if HAVE_SWARM:
                try:
                    from CORE.rag_store import ingest
                    names.append(ingest(f).name)
                    continue
                except Exception:
                    pass
            names.append(Path(f).name)
        if HAVE_SWARM:
            self._refresh_rag()
        self._status("Documenti: " + ", ".join(names)[:120])

    def _ask_about_doc(self):
        if not self._rag_doc_name:
            self._status("Seleziona prima un documento dall’elenco")
            return
        self.cmd_input.setText(f"Rispondi usando il documento «{self._rag_doc_name}»: ")
        self.cmd_input.setFocus()
        self.cmd_input.activateWindow()

    # --- barra comandi -----------------------------------------------------------

    def _send_command(self):
        txt = (self.cmd_input.text() or "").strip()
        if not txt and not self._cmd_attachments:
            return
        tid = ""
        if HAVE_SWARM:
            desc = txt
            if self._cmd_attachments:
                desc += "\n\nAllegati:\n" + "\n".join(self._cmd_attachments)
            try:
                task = add_task(txt or "Task con allegati", desc, "", "code",
                                self._current_project_path or None)
                tid = str(task.get("id", ""))
            except Exception as e:
                self._status(f"Errore invio comando: {e}")
                return
            self._refresh_tasks()
            self._refresh_work_page()
        msg = f"Comando inviato ({tid[:18]})" if tid else "Comando registrato (modalità prototipo)"
        if HAVE_SWARM and not self._is_orchestrator_running():
            msg += "  · orchestratore non attivo: il task resta in coda"
        self._status(msg)
        self.cmd_input.clear()
        self._cmd_attachments = []

    def _attach_cmd_file(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Allega file", str(BASE_DIR))
        if not files:
            return
        names = []
        for f in files:
            self._cmd_attachments.append(f)
            if HAVE_SWARM:
                try:
                    from CORE.rag_store import ingest
                    names.append(ingest(f).name)
                    continue
                except Exception:
                    pass
            names.append(Path(f).name)
        if HAVE_SWARM:
            self._refresh_rag()
        self._status("Allegati: " + ", ".join(names)[:120])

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
            self._status("Registrazione in corso…")
        except Exception as e:
            self._status(f"Registrazione non disponibile: {e}")

    def _stop_cmd_record(self):
        try:
            if hasattr(self, "_cmd_recorder"):
                self._cmd_recorder.stop()
        except Exception:
            pass
        self._cmd_recording = False
        self.record_cmd_btn.setText("🎙️")
        path = getattr(self, "_cmd_audio_file", "")
        if path:
            self._cmd_attachments.append(path)
            self._status(f"Audio allegato: {Path(path).name}")


def main():
    app = QApplication(sys.argv)
    base_qss = QSS
    if HAVE_SWARM:
        try:
            from GUI.theme import theme as theme_mod
            base_qss = (theme_mod.load_stylesheet(settings_store.get_theme())
                        + "\n" + QSS)
        except Exception:
            base_qss = QSS
    window = Main()
    window._apply_app_stylesheet(base_qss)
    window._set_zoom(window._zoom)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
