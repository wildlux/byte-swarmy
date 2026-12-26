#!/usr/bin/env python3
"""Prototipo della nuova GUI di Byte SwarmY (dati dimostrativi).
Avvio: pip install PyQt6  &&  python3 byte_swarmy_gui.py"""
import math
import random
import sys

from PyQt6.QtCore import QPointF, Qt, QTimer
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PyQt6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout,
                             QLabel, QLineEdit, QListWidget, QMainWindow, QMenu, QPlainTextEdit,
                             QPushButton, QStackedWidget, QTabBar, QToolButton, QVBoxLayout, QWidget)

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


def tile(icon, name, text, tint):
    b = QPushButton()
    b.setObjectName("tile")
    b.setMinimumHeight(150)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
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


class Monitor(QWidget):
    """Tracciato CPU/GPU stile monitor medico. Clic per ingrandire."""
    def __init__(self):
        super().__init__()
        self.data = {"CPU": [34] * 60, "GPU": [9] * 60}
        self.temps = {"CPU": 58, "GPU": 53}
        self.max_tokens = 8192  # valore di esempio: contesto del modello caricato
        self.big = False
        self.setFixedSize(430, 48)
        self.setToolTip("Valori simulati. Clic per ingrandire o ridurre")
        timer = QTimer(self)
        timer.timeout.connect(self.tick)
        timer.start(500)

    def tick(self):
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
            p.setPen(QColor(RED if heat > 60 else NAVY))  # rosso oltre il limite di 60 °C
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
    NAMES = ["🎨 Aspetto", "⚙️ Sistema", "🔧 Avanzate"]
    W, H, S = 170, 44, 22

    def __init__(self, on_change):
        super().__init__()
        self.current, self.on_change = 0, on_change
        self.setFixedSize(self.W * 3 + 10, self.H + 2)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, e):
        self.current = min(2, int(e.position().x() // self.W))
        self.on_change(self.current)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for i, name in enumerate(self.NAMES):
            x = i * self.W
            path = QPainterPath(QPointF(x + (self.S if i else 0), 1))
            if i < 2:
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
    if search:
        edit = QLineEdit()
        edit.setPlaceholderText(search)
        head.addWidget(edit, 1)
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


class Main(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Byte SwarmY · Control Center (prototipo)")
        self.resize(1360, 820)
        self.tool_buttons = []
        self.stack = QStackedWidget()
        root = QWidget()
        outer = QVBoxLayout(root)
        outer.addLayout(self.header())
        middle = QHBoxLayout()
        side = QVBoxLayout()
        side.addWidget(self.panel("Archivio progetto", ["➕ Nuovo file", "📁 Cartella", "🔄 Aggiorna", "🗑️ Elimina"],
                                  ["tasks", "main.py", "db_schema.sql", "rubrica.json"]))
        side.addWidget(self.panel("Lavori e compiti", ["☐ Seleziona", "🔄 Aggiorna", "➕ Nuovo", "🗑️ Elimina", "🧹 Svuota"], []))
        holder = QWidget()
        holder.setLayout(side)
        holder.setFixedWidth(290)
        middle.addWidget(holder)
        right = QVBoxLayout()
        right.addWidget(self.stack, 1)
        command = QHBoxLayout()
        edit = QLineEdit()
        edit.setPlaceholderText("Cosa deve fare lo sciame?")
        command.addWidget(edit, 1)
        for text, tip in (("🎙️", "Registra"), ("📎", "Allega file")):
            command.addWidget(button(text, tip))
        command.addWidget(button("Invia", primary=True))
        right.addLayout(command)
        middle.addLayout(right, 1)
        outer.addLayout(middle, 1)
        outer.addLayout(self.status())
        self.setCentralWidget(root)
        self.pages()
        menu = QMenu(self)
        for i, name in enumerate(["Lavoro", "Plancia", "Documenti RAG", "Circuiti", "Miglioramenti", "Impostazioni"]):
            menu.addAction(name, lambda i=i: self.stack.setCurrentIndex(i))
        for title in self.stack.findChildren(QToolButton, "title"):
            title.setMenu(menu)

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
        row.addWidget(logo)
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
        row.addWidget(Monitor())
        play = button("▶", "Avvia o metti in pausa", primary=True)
        play.setFixedSize(44, 44)
        play.setStyleSheet("border-radius:22px; padding:0; font-size:18px;")
        play.clicked.connect(lambda: play.setText("⏸" if play.text() == "▶" else "▶"))
        row.addWidget(play)
        return row

    def panel(self, title, actions, items):
        f = QFrame()
        f.setObjectName("panel")
        box = QVBoxLayout(f)
        box.addWidget(label(title, 15, True))
        buttons = []
        for text in actions:
            icon, name = text.split(" ", 1)
            b = button(icon, name)
            b.setStyleSheet(f"padding:6px 0; border-radius:12px; background:{TINTS[icon]};")
            buttons.append(b)
            self.tool_buttons.append((b, icon, name))
        self.action_grid = grid(buttons, len(buttons))
        box.addLayout(self.action_grid)
        lst = QListWidget()
        lst.addItems(items)
        box.addWidget(lst)
        return f

    def button_style(self, mode):
        for b, icon, name in self.tool_buttons:
            b.setText([icon, f"{icon}\n{name}", f"{icon} {name}", f"{name} {icon}", name][mode])
            b.setStyleSheet(f"padding:4px 0; border-radius:12px; background:{TINTS[icon]}; font-size:{14 if mode == 0 else 9}px;")

    def status(self):
        row = QHBoxLayout()
        row.addWidget(label("Pronto", 12))
        row.addStretch()
        row.addWidget(combo("🟦 Ollama", "🟪 Strata", "🟩 llama.cpp", "🟦 ik_llama.cpp", "🟥 vLLM",
                            "🔷 LM Studio", "🟧 KoboldCpp", "🟫 ExLlamaV3"))
        save = label("💾")
        save.setToolTip("Salvataggio automatico")
        row.addWidget(save)
        row.addWidget(label("−  120%  +  ↻", 12))
        return row

    def pages(self):
        w, box = page("Lavoro")
        box.addWidget(label("Esempio: aggiungi la ricerca in rubrica", 16, True))
        diff = QPlainTextEdit('  def cerca(rubrica, testo):\n-     return rubrica\n+     t = testo.lower()\n'
                              '+     return [c for c in rubrica if t in c["nome"].lower()]')
        diff.setReadOnly(True)
        diff.setStyleSheet("font-family:monospace;")
        box.addWidget(diff, 1)
        box.addWidget(label("✗ 1 test fallito: con il testo vuoto restituisce tutti i contatti"))
        row = QHBoxLayout()
        row.addStretch()
        accept = button("Accetta")
        accept.setEnabled(False)
        for b in (button("Correggi", primary=True), button("Annulla"), accept):
            row.addWidget(b)
        box.addLayout(row)
        self.stack.addWidget(w)

        w, box = page("Plancia", "Cosa vuoi fare?")
        tiles = [tile(*t) for t in (
            ("🧪", "Prova il programma", "Vedi se funziona tutto", "#fde8d7"),
            ("✨", "Riordina il codice", "Più chiaro e pulito", "#ece3fb"),
            ("🚀", "Pubblica", "Prepara e consegna", "#fde0e0"),
            ("🔍", "Cerca problemi", "Trova punti deboli", "#e0ecfd"),
            ("📋", "Da sistemare", "Lavori rimandati", "#f7ecd0"),
            ("🖥️", "Il tuo computer", "Cosa riesce a fare", "#d9f0f3"),
            ("🌀", "Raffredda il PC", "Gestisci le ventole", "#dceefb"),
            ("✅", "Attività", "Cosa c’è da fare", "#e0f2e4"),
            ("📊", "Analizza", "Capisci il progetto", "#e6e9f5"),
            ("🛡️", "Proteggi", "Controlli di sicurezza", "#e4efe0"))]
        box.addLayout(grid(tiles, 4))
        box.addStretch()
        self.stack.addWidget(w)

        w, box = page("Documenti RAG", "Cerca dentro i tuoi documenti…")
        drop = QFrame()
        drop.setObjectName("drop")
        row = QHBoxLayout(drop)
        row.setContentsMargins(24, 20, 24, 20)
        row.addWidget(label("📥  Trascina qui i tuoi documenti: l’assistente li userà per risponderti", 16, True), 1)
        row.addWidget(button("Sfoglia…", primary=True))
        box.addWidget(drop)
        chips = QHBoxLayout()
        for name in ("Tutti", "🎧 Audio", "📕 PDF", "📝 Testo"):
            chips.addWidget(button(name))
        chips.addStretch()
        box.addLayout(chips)
        columns = QHBoxLayout()
        lst = QListWidget()
        lst.addItem("🎧  chat_recording_cmd.m4a\n      Audio trascritto, 44 caratteri   ✓ pronto")
        columns.addWidget(lst, 3)
        preview = QFrame()
        preview.setObjectName("panel")
        side = QVBoxLayout(preview)
        side.addWidget(label("Anteprima", 17, True))
        side.addWidget(label("Il testo estratto compare qui", 13), 1)
        side.addWidget(button("Chiedi su questo documento", primary=True))
        side.addWidget(button("🗑️ Rimuovi"))
        columns.addWidget(preview, 2)
        box.addLayout(columns, 1)
        self.stack.addWidget(w)

        w, box = page("Circuiti")
        spec = QPlainTextEdit('{"battery": "9V", "switch": "closed", "resistor": "330Ω", "led": true}')
        box.addWidget(spec, 1)
        box.addWidget(card("21,2 mA", "Corrente d’esempio, con LED a 2 V"))
        self.stack.addWidget(w)

        w, box = page("Miglioramenti")
        row = QHBoxLayout()
        row.addWidget(Spider(), 1)
        row.addLayout(grid([card(v, n) for v, n in (("3/3", "D2/D4"), ("9/10", "Sysadmin S6"), ("9/10", "Planner C5"),
                                                     ("1749", "Test superati"), ("53", "Skill"), ("64", "Tool"))], 2), 1)
        box.addLayout(row, 1)
        self.stack.addWidget(w)

        w, box = page("Impostazioni", "Cerca: tema, lingua, temperatura…")
        sub = QStackedWidget()
        box.addWidget(SlantTabs(sub.setCurrentIndex))
        box.addWidget(sub, 1)
        style = combo("Solo icone", "Testo sotto", "Testo a destra", "Testo a sinistra", "Solo testo")
        style.currentIndexChanged.connect(self.button_style)
        theme = combo("Chiaro miele  ⚪🟡🔵", "Chiaro ghiaccio  ⚪🔵", "Chiaro menta  ⚪🟢")
        for rows in ([("Tema", theme), ("Lingua", combo("Italiano")), ("Pulsanti", style)],
                     [("Motore AI", combo("Ollama", "Strata", "llama.cpp", "vLLM")), ("Avviso temperatura", combo("60 °C")),
                      ("Salvataggio automatico", QCheckBox("Attivo"))],
                     [("Controlla prima di inviare", QCheckBox("Attivo")), ("Usa la scheda grafica", QCheckBox("Attivo")),
                      ("Indirizzo del motore", QLineEdit("localhost:11434"))]):
            tab = QWidget()
            g = QGridLayout(tab)
            for i, (name, control) in enumerate(rows):
                g.addWidget(label(name, bold=True), i, 0)
                g.addWidget(control, i, 1)
            g.setRowStretch(len(rows), 1)
            g.setColumnStretch(1, 1)
            sub.addWidget(tab)
        self.stack.addWidget(w)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyleSheet(QSS)
    window = Main()
    window.show()
    sys.exit(app.exec())
