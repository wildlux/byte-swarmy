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

# Funziona sia da root repo sia da CLAUDE/ sia da GUI/
_THIS = Path(__file__).resolve()
_CANDIDATES = [_THIS.parent, _THIS.parent.parent, _THIS.parent.parent.parent]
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
                             QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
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



# Re-export espliciti: usati da byte_swarmy_gui_3_original.py (entrypoint) via globals()
_EXPORTS = (
    shutil, QUrl, QDesktopServices, QIcon, QPixmap, QColor, QColorDialog,
    QApplication, QCheckBox, QFileDialog, QInputDialog, QListWidget, QListWidgetItem,
    QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QStackedWidget, QTabBar,
    QTreeWidget, QTreeWidgetItem, QAbstractItemView,
    settings_store, ProjectTabBar, add_task, approve_task, cleanup_done_tasks,
    delete_task, load_tasks, reset_task, stop_task, update_task_labels,
)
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
TINTS = {"➕": "#e0f2e4", "📁": "#fbefc4", "🔄": "#e0ecfd", "🗑️": "#fde0e0", "☐": "#ece3fb", "🧹": "#fde8d7", "✏️": "#e8f0fe"}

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
    "hermes": ("GUI.hermes_panel", "HermesPanel", "Hermes Agent"),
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
    ("🪽", "Hermes Agent", "Collega Telegram/WhatsApp/Email su un PC", "#efe7fb", "hermes"),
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
    name_lbl = label(name, 17, True)
    desc_lbl = label(text, 13)
    desc_lbl.setObjectName("tile_desc")
    b._tile_desc = desc_lbl
    b._tile_name = name_lbl
    b._tile_icon = square
    for w in (square, name_lbl, desc_lbl):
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
    head.addStretch()
    w.search_edit = None
    if search:
        edit = QLineEdit()
        edit.setPlaceholderText(search)
        edit.setMaximumWidth(320)
        head.addWidget(edit)
        w.search_edit = edit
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



def show_info_logs_dialog(parent, base_dir):
    # Dialog log/errori gestiti per categoria.
    dlg = QDialog(parent)
    dlg.setWindowTitle("Info / Log errori")
    dlg.resize(980, 620)
    lay = QVBoxLayout(dlg)
    top = QHBoxLayout()
    top.addWidget(QLabel("Categoria:"))
    cat = QComboBox()
    categories = [
        ("GUI3 (questo log)", "logs/gui3.log"),
        ("GUI", "logs/gui_manual.log"),
        ("Orchestratore", "logs/orchestrator.log"),
        ("Watchdog", "logs/watchdog.log"),
        ("Sicurezza", "logs/security.log"),
        ("Azioni utente", "logs/user_actions.log"),
        ("Startup", "logs/startup_test.log"),
        ("Crash", "logs/crash.log"),
        ("Stdout", "logs/stdout.log"),
    ]
    for name, _path in categories:
        cat.addItem(name)
    top.addWidget(cat, 1)
    only_err = QCheckBox("Solo errori/warning")
    only_err.setChecked(True)
    top.addWidget(only_err)
    reload_btn = QPushButton("Aggiorna")
    top.addWidget(reload_btn)
    lay.addLayout(top)

    info = QLabel("Log locali (sola lettura). Filtra errori/warning/traceback.")
    info.setStyleSheet("color:#6b7280;")
    lay.addWidget(info)

    view = QPlainTextEdit()
    view.setReadOnly(True)
    view.setStyleSheet("font-family:monospace; font-size:12px;")
    lay.addWidget(view, 1)

    def _clean_ansi(s: str) -> str:
        import re
        return re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", s)

    def load():
        idx = cat.currentIndex()
        name, rel = categories[idx] if 0 <= idx < len(categories) else ("", "")
        path = base_dir / rel
        lines = []
        note = ""
        if path.exists():
            try:
                raw = path.read_text(encoding="utf-8", errors="replace").splitlines()
            except Exception as e:
                raw = [f"Errore lettura log: {e}"]
            raw = [_clean_ansi(x) for x in raw[-800:]]
            if only_err.isChecked():
                keys = ("error", "errore", "warning", "warn", "traceback", "exception", "failed", "critical")
                for ln in raw:
                    low = ln.lower()
                    if any(k in low for k in keys):
                        lines.append(ln)
                if not lines:
                    lines = ["(nessun errore/warning trovato nelle ultime righe)"]
            else:
                lines = raw
            # nota utile per security log: molti CRITICAL/WARNING sono blocchi attesi
            if rel.endswith("security.log"):
                blocked = sum(1 for ln in lines if "blocked_" in ln.lower() or "approval_required" in ln.lower() or "unknown_tool" in ln.lower())
                if blocked:
                    note = f"\nNota: {blocked} righe sono eventi sicurezza/blocchi (spesso attesi: test o azioni non consentite).\n"
        else:
            lines = [f"(file non trovato: {path})"]
        view.setPlainText(f"[{name}] {path}\n{note}\n" + "\n".join(lines[-500:]))
        view.verticalScrollBar().setValue(view.verticalScrollBar().maximum())

    cat.currentIndexChanged.connect(load)
    only_err.toggled.connect(load)
    reload_btn.clicked.connect(load)
    load()
    dlg.exec()


def open_hermes_panel(parent, base_dir, status_cb=None, embedded=False):
    # Pannello collegamento Hermes Agent (Telegram/WhatsApp/Email su PC specifico).
    dlg = QDialog(parent)
    dlg.setWindowTitle("ByteSwarmY · Hermes Agent")
    dlg.resize(760, 520)
    lay = QVBoxLayout(dlg)
    lay.addWidget(label("Hermes Agent (Nous) — collega Telegram, WhatsApp o Email su un PC specifico", 14, True))
    info = QLabel(
        "Hermes Agent può girare su un PC (desktop/CLI) e collegarsi a canali come Telegram, WhatsApp, Email, ecc.\n"
        "Qui puoi salvare il PC/endpoint di riferimento e aprire rapidamente portale, docs e installazione."
    )
    info.setWordWrap(True)
    info.setStyleSheet("color:#4b5563;")
    lay.addWidget(info)

    form = QGridLayout()
    host = QLineEdit()
    note = QLineEdit()
    cmd = QLineEdit()
    cmd.setPlaceholderText("es. ssh utente@pc-hermes  oppure  curl -fsSL https://hermesagent.com/install.sh | bash")
    host.setPlaceholderText("es. 192.168.1.50 oppure nome-pc")
    note.setPlaceholderText("es. PC ufficio con Telegram/WhatsApp/Email")
    pref_path = base_dir / 'data' / 'state' / 'hermes_link.json'
    data = {}
    try:
        import json as _json
        if pref_path.exists():
            data = _json.loads(pref_path.read_text(encoding='utf-8')) or {}
    except Exception:
        data = {}
    host.setText(str(data.get('host', '')))
    note.setText(str(data.get('note', '')))
    cmd.setText(str(data.get('command', '')))
    form.addWidget(QLabel("PC / host:"), 0, 0)
    form.addWidget(host, 0, 1)
    form.addWidget(QLabel("Nota:"), 1, 0)
    form.addWidget(note, 1, 1)
    form.addWidget(QLabel("Comando/SSH:"), 2, 0)
    form.addWidget(cmd, 2, 1)
    lay.addLayout(form)

    row = QHBoxLayout()
    def _save():
        try:
            import json as _json
            pref_path.parent.mkdir(parents=True, exist_ok=True)
            pref_path.write_text(_json.dumps({
                'host': host.text().strip(),
                'note': note.text().strip(),
                'command': cmd.text().strip(),
            }, ensure_ascii=False, indent=2), encoding='utf-8')
            if status_cb: status_cb("Impostazioni Hermes salvate")
        except Exception as e:
            if status_cb: status_cb(f"Errore salvataggio Hermes: {e}")
    def _open(url):
        QDesktopServices.openUrl(QUrl(url))
    def _copy_cmd():
        QApplication.clipboard().setText(cmd.text().strip())
        if status_cb: status_cb("Comando Hermes copiato")
    for text, fn in (("Salva", _save), ("Copia comando", _copy_cmd),
                     ("Apri Portale", lambda: _open("https://portal.nousresearch.com/app")),
                     ("Docs", lambda: _open("https://hermesagent.com/docs")),
                     ("Download", lambda: _open("https://hermesagent.com/#downloads"))):
        b = QPushButton(text)
        b.clicked.connect(fn)
        row.addWidget(b)
    row.addStretch()
    lay.addLayout(row)

    hint = QLabel("Canali supportati da Hermes (lato Hermes): Telegram, WhatsApp, Email, Discord, Slack, Signal, CLI.\n"
                  "Per collegarlo su un PC specifico: installa Hermes su quel PC, poi configura lì il canale desiderato.")
    hint.setWordWrap(True)
    hint.setStyleSheet("color:#6b7280; font-size:11px;")
    lay.addWidget(hint)
    lay.addStretch()
    if embedded:
        dlg.setWindowFlags(Qt.WindowType.Widget)
        return dlg
    dlg.exec()
    return None
