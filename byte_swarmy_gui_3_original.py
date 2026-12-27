#!/usr/bin/env python3
"""Prototipo GUI Byte SwarmY — entrypoint.

La UI (widget/helper/costanti) è in GUI/gui3_ui.py per facilitare il
trasporto su nuove interfacce grafiche.
"""
import os
import sys
from PyQt6.QtWidgets import QProgressBar, QCompleter, QDialog, QComboBox
from pathlib import Path

_THIS = Path(__file__).resolve()
for _c in (_THIS.parent, _THIS.parent.parent):
    if (_c / "CORE").is_dir() and (_c / "GUI").is_dir():
        if str(_c) not in sys.path:
            sys.path.insert(0, str(_c))
        os.chdir(str(_c))
        break

import GUI.gui3_ui as gui3_ui  # noqa: F401
from GUI.gui3_ui import (
    BASE_DIR,
    BEE,
    DropArea,
    HAVE_SWARM,
    Monitor,
    Path,
    ProjectTabBar,
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QColor,
    QColorDialog,
    QDesktopServices,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QIcon,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPixmap,
    QPlainTextEdit,
    QPushButton,
    QSS,
    QStackedWidget,
    QTabBar,
    QTimer,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QUrl,
    QVBoxLayout,
    QWidget,
    Qt,
    SOFT,
    SlantTabs,
    Spider,
    TILES,
    TINTS,
    _ACTIVE_STATUSES,
    _DeviceAdapter,
    _ORCH_BASE,
    _REAL_PANELS,
    _ZoomEventFilter,
    _real_ollama_host,
    _real_temp_warning,
    _STATUS_GLYPH,
    _rag_class,
    _rag_icon,
    _zoom_apply_inline_styles,
    _zoom_scale_css,
    add_task,
    approve_task,
    button,
    card,
    cleanup_done_tasks,
    combo,
    delete_task,
    grid,
    label,
    load_tasks,
    page,
    reset_task,
    settings_store,
    shutil,
    stop_task,
    tile,
    update_task_labels,
)
globals().update({k: v for k, v in vars(gui3_ui).items() if k.startswith('_') and not k.startswith('__')})

class Main(QMainWindow, *_ORCH_BASE):
    def __init__(self):
        super().__init__()
        global _MAIN_WINDOW
        _MAIN_WINDOW = self
        try:
            gui3_ui._MAIN_WINDOW = self
        except Exception:
            pass
        self.setWindowTitle("Byte SwarmY · Control Center" + ("" if HAVE_SWARM else " (prototipo)"))
        try:
            _icon = BASE_DIR / "IMG" / "icona.png"
            if _icon.exists():
                self.setWindowIcon(QIcon(str(_icon)))
        except Exception:
            pass
        self._restore_window_geometry()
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
        self._setup_cmd_completers()
        self._settings_refresh_labels()
        self._zoom_filter = _ZoomEventFilter(self)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self._zoom_filter)
        menu = QMenu(self)
        for i, name in enumerate(["Lavoro", "Plancia", "Documenti RAG", "Circuiti", "Miglioramenti", "Impostazioni"]):
            menu.addAction(name, lambda i=i: self.stack.setCurrentIndex(i))
        menu.addSeparator()
        menu.addAction("Chat (prova modello)", self._open_chat_panel)
        menu.addAction("Info / Log errori", self._show_info_logs)
        menu.addAction("Apri cartella progetto", self._open_project_folder)
        menu.addAction("Apri cartella log", self._open_logs_folder)
        menu.addAction("Code Explorer", self._open_code_explorer)
        menu.addSeparator()
        menu.addAction("Ringraziamenti", self._show_credits)
        for title in self.stack.findChildren(QToolButton, "title"):
            title.setMenu(menu)
        self._credits_overlay = None
        self._energy_tick = 0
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
            sync.timeout.connect(self._gui3_heartbeat)
            sync.start(3000)
            self._heartbeat = sync
            if self._zoom != 100:
                self._apply_zoom_visual(self._zoom)

    def header(self):
        row = QHBoxLayout()
        logo = QToolButton()
        self.logo_btn = logo
        pix = QPixmap()
        pix.loadFromData(BEE, "SVG")
        logo.setIcon(QIcon(pix))
        logo.setIconSize(pix.size() * (40 / max(1, pix.width())))
        logo.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        logo.setText(" Byte SwarmY")
        logo.setStyleSheet("font-size:19px; font-weight:bold;")
        logo.clicked.connect(self._show_credits)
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
        self.play_btn = button("▶ Avvia", "Avvia o metti in pausa", primary=True)
        self.play_btn.setMinimumWidth(90)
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
        lst.setStyleSheet(
            "QTreeWidget::item{padding:4px 6px; border-radius:6px;}"
            "QTreeWidget::item:selected{background:#dbeafe; color:#1f3354;}"
            "QTreeWidget::item:selected:!active{background:#e5eefc; color:#1f3354;}"
            "QTreeWidget::item:hover{background:#eef2f7;}"
        )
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
        self.info_btn = button("ℹ️", "Info e log errori", on_click=self._show_info_logs)
        self.info_btn.setFixedSize(28, 28)
        self.info_btn.setStyleSheet("padding:0px; min-height:0px; border-radius:14px; font-weight:bold;")
        row.addWidget(self.info_btn)
        self.status_lbl = label("Pronto", 12)
        row.addWidget(self.status_lbl)
        self._completion_label = QLabel("")
        self._completion_label.setStyleSheet("color:#6b7280; padding-left:10px;")
        row.addWidget(self._completion_label)
        self._completion_bar = QProgressBar()
        self._completion_bar.setFixedWidth(160)
        self._completion_bar.setFixedHeight(14)
        self._completion_bar.setTextVisible(True)
        self._completion_bar.setRange(0, 100)
        self._completion_bar.setValue(0)
        self._completion_bar.setFormat("Pronto")
        self._completion_bar.hide()
        row.addWidget(self._completion_bar)
        self._approval_badge = QLabel("")
        self._approval_badge.setStyleSheet("color:#7c2d12; background:#fde8d7; border-radius:8px; padding:2px 8px;")
        self._approval_badge.hide()
        row.addWidget(self._approval_badge)
        self._debug_lbl = QLabel("")
        self._debug_lbl.setStyleSheet("color:#6b7280; font-size:10px; padding-left:8px;")
        self._debug_lbl.hide()
        row.addWidget(self._debug_lbl)
        row.addStretch()
        self.engine = combo("🟦 Ollama", "🟪 Strata", "🟩 llama.cpp", "🟦 ik_llama.cpp", "🟥 vLLM",
                            "🔷 LM Studio", "🟧 KoboldCpp", "🟫 ExLlamaV3")
        self.engine.setStyleSheet(
            "QComboBox { background:#eef2f7; border:1px solid #d5dbe5; border-radius:14px; padding:4px 14px; min-height:20px; color:#1f3354; }"
            "QComboBox:hover { background:#e7edf5; }"
            "QComboBox::drop-down { border:0px; width:0px; margin:0px; }"
            "QComboBox::down-arrow { image:none; width:0px; height:0px; }"
            "QComboBox QAbstractItemView { border:1px solid #d5dbe5; border-radius:8px; background:white; selection-background-color:#dbeafe; padding:4px; }"
        )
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

    def statusBar(self):
        # Compat con mixin originali: messaggi vicino a ℹ️ nella stessa riga.
        if not hasattr(self, '_statusbar_proxy'):
            main = self
            class _P:
                def showMessage(self, msg, timeout=0):
                    try:
                        main._status(str(msg))
                    except Exception:
                        pass
                def clearMessage(self):
                    try:
                        main._status('Pronto')
                    except Exception:
                        pass
            self._statusbar_proxy = _P()
        return self._statusbar_proxy

    def _show_info_logs(self):
        """Mostra log/errori gestiti per categoria."""
        dlg = QDialog(self)
        dlg.setWindowTitle("Info / Log errori")
        dlg.resize(980, 620)
        lay = QVBoxLayout(dlg)
        top = QHBoxLayout()
        top.addWidget(QLabel("Categoria:"))
        cat = QComboBox()
        categories = [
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

        def load():
            idx = cat.currentIndex()
            name, rel = categories[idx] if 0 <= idx < len(categories) else ("", "")
            path = BASE_DIR / rel
            lines = []
            if path.exists():
                try:
                    raw = path.read_text(encoding='utf-8', errors='replace').splitlines()
                except Exception as e:
                    raw = [f"Errore lettura log: {e}"]
                raw = raw[-800:]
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
            else:
                lines = [f"(file non trovato: {path})"]
            view.setPlainText(f"[{name}] {path}\n\n" + "\n".join(lines[-500:]))
            view.verticalScrollBar().setValue(view.verticalScrollBar().maximum())

        cat.currentIndexChanged.connect(load)
        only_err.toggled.connect(load)
        reload_btn.clicked.connect(load)
        load()
        dlg.exec()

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


    # --- credits / heartbeat / close -----------------------------------------

    def _show_credits(self):
        try:
            from GUI.credits_overlay import CreditsOverlay
        except Exception as e:
            self._status(f"Crediti non disponibili: {e}")
            return
        if self._credits_overlay:
            try:
                self._credits_overlay.deleteLater()
            except Exception:
                pass
        self._credits_overlay = CreditsOverlay(self.centralWidget())
        self._credits_overlay.closed.connect(self._close_credits)
        cw = self.centralWidget().size()
        try:
            self._credits_overlay.scale_to(cw.width() - 24, cw.height() - 24)
        except Exception:
            pass
        self._credits_overlay.move(
            max(12, (cw.width() - self._credits_overlay.width()) // 2),
            max(12, (cw.height() - self._credits_overlay.height()) // 2),
        )
        self._credits_overlay.show()
        self._credits_overlay.raise_()

    def _close_credits(self):
        if self._credits_overlay:
            try:
                self._credits_overlay.deleteLater()
            except Exception:
                pass
            self._credits_overlay = None

    def _gui3_heartbeat(self):
        """Heartbeat leggero: monitor/live activity/badge approvazioni/completamento."""
        self._energy_tick = getattr(self, '_energy_tick', 0) + 1
        try:
            self._refresh_debug_info()
        except Exception:
            pass
        try:
            mon = getattr(self, 'monitor', None)
            if mon is not None and hasattr(mon, 'refresh'):
                mon.refresh()
        except Exception:
            pass
        try:
            self._update_live_activity()
        except Exception:
            pass
        if self._energy_tick % 2 == 0:
            try:
                self._tick_metrics()
            except Exception:
                pass
        if self._energy_tick % 2 == 1:
            self._update_approval_badge()
            self._update_completion_bar()

    def _update_live_activity(self):
        """Legge ultima attività live; dettagli in Info, status resta pulita."""
        try:
            pth = BASE_DIR / 'state' / 'streaming.txt'
            txt = ''
            if pth.exists():
                txt = pth.read_text(encoding='utf-8', errors='replace')
            last = ''
            for line in reversed(txt.splitlines()):
                if line.strip():
                    last = line.strip()
                    break
            if not last:
                return
            if last == getattr(self, '_last_live_activity', ''):
                return
            self._last_live_activity = last
            self._last_live_raw = last
            short = last
            try:
                import json as _json
                if last.startswith('{'):
                    obj = _json.loads(last)
                    short = obj.get('thought') or obj.get('message') or obj.get('status') or obj.get('detail') or 'attività in corso'
            except Exception:
                pass
            short = str(short).strip().replace('\n', ' ')
            if len(short) > 90:
                short = short[:87] + '…'
            try:
                if hasattr(self, 'status_lbl'):
                    self.status_lbl.setToolTip("Dettagli live nel pulsante ℹ️ (in basso a sinistra)")
                    cur = self.status_lbl.text() if hasattr(self.status_lbl, 'text') else ''
                    if cur in ('Pronto', '', '…') or cur.startswith('[live]'):
                        self.status_lbl.setText(f"[live] {short}")
            except Exception:
                pass
        except Exception:
            pass

    def _update_approval_badge(self):
        try:
            from GUI.task_queue import load_tasks
            tasks = load_tasks(None)
            n = len([t for t in tasks if t.get('status') == 'awaiting_human_approval'])
            if n > 0:
                self._approval_badge.setText(f"🔒 {n}")
                self._approval_badge.show()
            else:
                self._approval_badge.hide()
        except Exception:
            try:
                self._approval_badge.hide()
            except Exception:
                pass

    def _update_completion_bar(self):
        try:
            from GUI.task_queue import load_tasks
            proj = self.get_current_project_path() if hasattr(self, 'get_current_project_path') else None
            tasks = load_tasks(proj)
            total = len(tasks)
            done = len([t for t in tasks if t.get('status') in ('done', 'completed')])
            active = len([t for t in tasks if t.get('status') in _ACTIVE_STATUSES])
            if total <= 0:
                self._completion_label.setText("")
                if hasattr(self, '_completion_bar'):
                    self._completion_bar.hide()
            else:
                pct = int((done * 100) / max(1, total))
                self._completion_label.setText(f"Task: {done}/{total} ({pct}%)" + (f" · attivi {active}" if active else ""))
                if hasattr(self, '_completion_bar'):
                    self._completion_bar.show()
                    if active > 0:
                        # mostra progresso ma segnala lavoro in corso
                        self._completion_bar.setRange(0, 100)
                        self._completion_bar.setValue(max(0, min(100, pct)))
                        self._completion_bar.setFormat(f"{pct}% · {active} attivi")
                    else:
                        self._completion_bar.setRange(0, 100)
                        self._completion_bar.setValue(100 if done == total else pct)
                        self._completion_bar.setFormat("Completato" if done == total else f"{pct}%")
        except Exception:
            pass

    def _orchestrator_pid(self):
        """PID orchestratore da state/orchestrator.pid con validazione sicura."""
        base = str(BASE_DIR)
        pid_file = os.path.join(base, 'state', 'orchestrator.pid')
        try:
            if not os.path.exists(pid_file):
                return None, False
            raw = open(pid_file).read().strip()
            if not raw.isdigit():
                return None, False
            pid = int(raw)
            os.kill(pid, 0)
        except Exception:
            return None, False
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as _fh:
                cmdline = _fh.read().decode(errors="replace")
            if "orchestrator" not in cmdline and "watchdog" not in cmdline:
                return None, False
        except Exception:
            pass
        return pid, True

    @staticmethod
    def _pid_alive(pid: int) -> bool:
        try:
            os.kill(pid, 0)
        except Exception:
            return False
        try:
            with open(f"/proc/{pid}/stat", "rb") as _fh:
                tail = _fh.read().decode(errors="replace").rpartition(")")[2]
            fields = tail.split()
            return bool(fields) and fields[0] != "Z"
        except Exception:
            return True

    def _terminate_orchestrator_blocking(self, timeout_s: float = 5.0) -> bool:
        import time, signal
        pid, alive = self._orchestrator_pid()
        if pid is None or not alive:
            return True
        pid_file = os.path.join(str(BASE_DIR), 'state', 'orchestrator.pid')
        try:
            self._status(f"⏹ Chiusura orchestratore (PID {pid})...")
            QApplication.processEvents()
        except Exception:
            pass
        try:
            os.kill(pid, signal.SIGTERM)
        except Exception:
            pass
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            if not self._pid_alive(pid):
                break
            time.sleep(0.2)
        else:
            try:
                os.kill(pid, signal.SIGKILL)
            except Exception:
                pass
            t2 = time.monotonic() + 2.0
            while time.monotonic() < t2:
                if not self._pid_alive(pid):
                    break
                time.sleep(0.2)
        try:
            if os.path.exists(pid_file):
                os.remove(pid_file)
        except Exception:
            pass
        return not self._pid_alive(pid)

    def _stop_gui3_timers(self):
        try:
            hb = getattr(self, '_heartbeat', None)
            if hb is not None:
                hb.stop()
        except Exception:
            pass

    def _finalize_close(self, event):
        self._stop_gui3_timers()
        try:
            super().closeEvent(event)
        except Exception:
            event.accept()

    def _window_state_path(self):
        return BASE_DIR / 'data' / 'state' / 'gui3_window.json'

    def _restore_window_geometry(self):
        try:
            import json
            p = self._window_state_path()
            if p.exists():
                data = json.loads(p.read_text(encoding='utf-8'))
                geo = data.get('geometry')
                if isinstance(geo, list) and len(geo) == 4:
                    x, y, w, h = [int(v) for v in geo]
                    self.setGeometry(x, y, max(800, w), max(500, h))
                    return
        except Exception:
            pass
        self.resize(1360, 820)

    def _save_window_geometry(self):
        try:
            import json
            p = self._window_state_path()
            p.parent.mkdir(parents=True, exist_ok=True)
            g = self.geometry()
            p.write_text(json.dumps({'geometry': [g.x(), g.y(), g.width(), g.height()]}), encoding='utf-8')
        except Exception:
            pass

    def closeEvent(self, event):
        """Chiusura: salva zoom/geometria e gestisce orchestratore attivo (stop/keep/chiedi)."""
        try:
            if HAVE_SWARM:
                settings_store.set_zoom_level(getattr(self, '_zoom', 100))
        except Exception:
            pass
        try:
            self._save_window_geometry()
        except Exception:
            pass

        pid, alive = (None, False)
        try:
            pid, alive = self._orchestrator_pid()
        except Exception:
            pid, alive = (None, False)

        if pid is None or not alive:
            self._finalize_close(event)
            return

        remembered = "ask"
        try:
            remembered = settings_store.get_close_action()
        except Exception:
            remembered = "ask"

        if remembered == "keep":
            self._finalize_close(event)
            return

        if remembered != "stop":
            box = QMessageBox(self)
            box.setWindowTitle("Chiudi BYTE-SWARMY")
            box.setIcon(QMessageBox.Icon.Question)
            box.setText("L'orchestratore è ancora attivo in background.\nCosa vuoi fare?")
            btn_stop = box.addButton("Termina e chiudi", QMessageBox.ButtonRole.AcceptRole)
            btn_stop.setDefault(True)
            box.addButton("Lascia attivo in background", QMessageBox.ButtonRole.NoRole)
            btn_cancel = box.addButton("Annulla", QMessageBox.ButtonRole.RejectRole)
            cb = QCheckBox("Ricorda questa scelta")
            box.setCheckBox(cb)
            box.exec()
            clicked = box.clickedButton()
            if clicked is btn_cancel:
                event.ignore()
                return
            if cb.isChecked():
                try:
                    settings_store.set_close_action("stop" if clicked is btn_stop else "keep")
                except Exception:
                    pass
            if clicked is not btn_stop:
                self._finalize_close(event)
                return

        ok = self._terminate_orchestrator_blocking()
        if ok:
            self._status("⏹ Orchestratore fermato")
            self._finalize_close(event)
        else:
            box = QMessageBox(self)
            box.setWindowTitle("Orchestratore ancora attivo")
            box.setIcon(QMessageBox.Icon.Warning)
            box.setText(f"Il processo orchestratore (PID {pid}) non si è fermato.\nCosa vuoi fare?")
            btn_close = box.addButton("Chiudi comunque", QMessageBox.ButtonRole.AcceptRole)
            box.addButton("Annulla (resta aperto)", QMessageBox.ButtonRole.RejectRole)
            box.exec()
            if box.clickedButton() is btn_close:
                self._finalize_close(event)
            else:
                event.ignore()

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
            if event.key() == Qt.Key.Key_D and (event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
                self._toggle_debug_info()
                return
        return super().keyPressEvent(event)

    def _toggle_debug_info(self):
        lbl = getattr(self, '_debug_lbl', None)
        if lbl is None:
            return
        if lbl.isVisible():
            lbl.hide()
            self._status("Debug GUI: off")
            return
        lbl.show()
        self._refresh_debug_info()
        self._status("Debug GUI: on (Ctrl+Shift+D)")

    def _refresh_debug_info(self):
        lbl = getattr(self, '_debug_lbl', None)
        if lbl is None or not lbl.isVisible():
            return
        try:
            w = QApplication.focusWidget()
            name = w.objectName() if w is not None else '-'
            cls = type(w).__name__ if w is not None else '-'
            proj = Path(self.get_current_project_path()).name
            self._debug_lbl.setText(f"[debug] focus={cls}:{name} proj={proj} zoom={getattr(self,'_zoom',100)}%")
        except Exception:
            pass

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

    def _file_open_mode(self):
        mode = getattr(self, '_file_open_mode_pref', None)
        if mode in ('integrated', 'system'):
            return mode
        pref_path = BASE_DIR / 'data' / 'state' / 'gui3_prefs.json'
        try:
            import json as _json
            if pref_path.exists():
                mode = (_json.loads(pref_path.read_text(encoding='utf-8')) or {}).get('file_open_mode', 'ask')
        except Exception:
            mode = 'ask'
        if mode in ('integrated', 'system'):
            self._file_open_mode_pref = mode
            return mode
        box = QMessageBox(self)
        box.setWindowTitle("Apri file")
        box.setIcon(QMessageBox.Icon.Question)
        box.setText("Vuoi usare l'editor integrato nel software o quello del sistema operativo?")
        btn_int = box.addButton("Integrato nel software", QMessageBox.ButtonRole.AcceptRole)
        btn_sys = box.addButton("Editor sistema operativo", QMessageBox.ButtonRole.ActionRole)
        box.addButton("Annulla", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is btn_int:
            mode = 'integrated'
        elif clicked is btn_sys:
            mode = 'system'
        else:
            return 'cancel'
        self._file_open_mode_pref = mode
        try:
            import json as _json
            pref_path.parent.mkdir(parents=True, exist_ok=True)
            data = {}
            if pref_path.exists():
                data = _json.loads(pref_path.read_text(encoding='utf-8')) or {}
            data['file_open_mode'] = mode
            pref_path.write_text(_json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
        except Exception:
            pass
        return mode

    def _open_text_integrated(self, path: Path):
        dlg = QDialog(self)
        dlg.setWindowTitle(f"File — {path.name}")
        dlg.resize(980, 700)
        lay = QVBoxLayout(dlg)
        info = QLabel(str(path))
        info.setStyleSheet("color:#6b7280; font-size:11px;")
        info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(info)
        edit = QPlainTextEdit()
        edit.setStyleSheet("font-family:monospace; font-size:12px;")
        try:
            edit.setPlainText(path.read_text(encoding='utf-8', errors='replace'))
        except Exception as e:
            edit.setPlainText(f"Errore lettura file: {e}")
        lay.addWidget(edit, 1)
        row = QHBoxLayout()
        save_btn = QPushButton("Salva")
        close_btn = QPushButton("Chiudi")
        row.addStretch()
        row.addWidget(save_btn)
        row.addWidget(close_btn)
        lay.addLayout(row)
        def _save():
            try:
                path.write_text(edit.toPlainText(), encoding='utf-8')
                self._status(f"Salvato: {path.name}")
            except Exception as e:
                self._status(f"Errore salvataggio: {e}")
        save_btn.clicked.connect(_save)
        close_btn.clicked.connect(dlg.close)
        dlg.exec()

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
        # chiedi una sola volta per file di testo
        text_exts = {'.txt','.md','.py','.json','.toml','.yaml','.yml','.ini','.cfg','.log','.sh','.qss','.xml','.csv','.rst'}
        if path.suffix.lower() in text_exts:
            mode = self._file_open_mode()
            if mode == 'cancel':
                return
            if mode == 'integrated':
                self._open_text_integrated(path)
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

    def _open_chat_panel(self):
        """Apre pannello Chat per provare il modello senza creare task/agent."""
        try:
            from GUI.chat_panel import ChatPanel
            w = ChatPanel()
            w.setWindowTitle("ByteSwarmY — Chat")
            w.resize(900, 700)
            w.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
            w.show()
            self._open_windows.append(w)
            self._status("Chat aperta (test modello diretto)")
        except Exception as e:
            self._status(f"Chat non disponibile: {e}")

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

    def _play_label_mode(self):
        mode = getattr(self, '_play_label_mode_pref', None)
        if mode in ('playstop', 'avviaferma'):
            return mode
        pref_path = BASE_DIR / 'data' / 'state' / 'gui3_prefs.json'
        try:
            import json as _json
            if pref_path.exists():
                mode = (_json.loads(pref_path.read_text(encoding='utf-8')) or {}).get('play_label_mode', 'ask')
        except Exception:
            mode = 'ask'
        if mode in ('playstop', 'avviaferma'):
            self._play_label_mode_pref = mode
            return mode
        box = QMessageBox(self)
        box.setWindowTitle("Pulsante avvio")
        box.setIcon(QMessageBox.Icon.Question)
        box.setText("Come vuoi mostrare il pulsante di avvio/arresto?")
        btn_a = box.addButton("Play / Stop", QMessageBox.ButtonRole.AcceptRole)
        btn_b = box.addButton("Avvia / Ferma (▶ ⏸)", QMessageBox.ButtonRole.ActionRole)
        box.addButton("Annulla", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is btn_a:
            mode = 'playstop'
        elif clicked is btn_b:
            mode = 'avviaferma'
        else:
            return 'avviaferma'
        self._play_label_mode_pref = mode
        try:
            import json as _json
            pref_path.parent.mkdir(parents=True, exist_ok=True)
            data = {}
            if pref_path.exists():
                data = _json.loads(pref_path.read_text(encoding='utf-8')) or {}
            data['play_label_mode'] = mode
            pref_path.write_text(_json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
        except Exception:
            pass
        return mode

    def _refresh_play_stop_label(self):
        btn = getattr(self, 'play_btn', None)
        if btn is None:
            return
        try:
            import os
            base = str(BASE_DIR)
            pause_file = os.path.join(base, 'state', 'pause.flag')
            running = False
            try:
                if hasattr(self, '_is_orchestrator_running'):
                    running = bool(self._is_orchestrator_running())
                else:
                    pid_file = os.path.join(base, 'state', 'orchestrator.pid')
                    if os.path.exists(pid_file):
                        pid = int(open(pid_file).read().strip())
                        os.kill(pid, 0)
                        running = True
            except Exception:
                running = False
            paused = os.path.exists(pause_file)
            mode = getattr(self, '_play_label_mode_pref', None)
            if mode not in ('playstop', 'avviaferma'):
                try:
                    import json as _json
                    pref_path = BASE_DIR / 'data' / 'state' / 'gui3_prefs.json'
                    if pref_path.exists():
                        mode = (_json.loads(pref_path.read_text(encoding='utf-8')) or {}).get('play_label_mode')
                except Exception:
                    mode = None
            if mode not in ('playstop', 'avviaferma'):
                mode = 'avviaferma'
            if running and not paused:
                btn.setText("■ Stop" if mode == 'playstop' else "■ Ferma")
                btn.setToolTip("Ferma/Pausa orchestratore")
            elif running and paused:
                btn.setText("▶ Play" if mode == 'playstop' else "▶ Riprendi")
                btn.setToolTip("Riprendi orchestratore")
            else:
                btn.setText("▶ Play" if mode == 'playstop' else "▶ Avvia")
                btn.setToolTip("Avvia orchestratore")
            btn.setMinimumWidth(90)
        except Exception:
            pass

    def _sync_toggle_icon(self):
        try:
            super()._sync_toggle_icon()
        except Exception:
            pass
        self._refresh_play_stop_label()

    def _toggle_orchestrator(self):
        # chiedi una sola volta la preferenza etichetta
        try:
            self._play_label_mode()
        except Exception:
            pass
        try:
            super()._toggle_orchestrator()
        finally:
            self._refresh_play_stop_label()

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

    def _setup_cmd_completers(self):
        try:
            from PyQt6.QtCore import QStringListModel
            self._skill_model = QStringListModel(self)
            self._label_model = QStringListModel(self)
            self._refresh_cmd_completion_models()
            self.skill_completer = QCompleter(self._skill_model, self)
            self.skill_completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
            self.skill_completer.setFilterMode(Qt.MatchFlag.MatchContains)
            self.skill_completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
            self.skill_completer.activated.connect(self._on_skill_mention_activated)
            self.label_completer = QCompleter(self._label_model, self)
            self.label_completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
            self.label_completer.setFilterMode(Qt.MatchFlag.MatchContains)
            self.label_completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
            self.label_completer.activated.connect(self._on_label_mention_activated)
            self.cmd_input.textEdited.connect(self._on_cmd_text_changed)
        except Exception:
            pass

    def _refresh_cmd_completion_models(self):
        try:
            names = []
            skills_dir = BASE_DIR / '.opencode' / 'skill'
            if skills_dir.exists():
                for d in sorted(skills_dir.iterdir()):
                    if d.is_dir():
                        names.append(d.name)
            self._skill_model.setStringList(names)
        except Exception:
            pass
        try:
            from CORE.labels import list_labels
            self._label_model.setStringList([l.get('name','') for l in list_labels() if l.get('name')])
        except Exception:
            try:
                self._label_model.setStringList([])
            except Exception:
                pass

    def _on_cmd_text_changed(self, text: str) -> None:
        try:
            cursor = self.cmd_input.cursorPosition()
            before = text[:cursor]
            trigger_idx = -1
            trigger_char = ""
            for i in range(len(before) - 1, -1, -1):
                ch = before[i]
                if ch in "@#":
                    prev = before[i - 1] if i > 0 else " "
                    if prev.isspace() or i == 0:
                        trigger_idx = i
                        trigger_char = ch
                    break
                if ch.isspace():
                    break
            if trigger_idx < 0:
                if hasattr(self, 'skill_completer'):
                    self.skill_completer.popup().hide()
                if hasattr(self, 'label_completer'):
                    self.label_completer.popup().hide()
                return
            after = text[trigger_idx + 1:cursor]
            if " " in after or "\n" in after:
                if hasattr(self, 'skill_completer'):
                    self.skill_completer.popup().hide()
                if hasattr(self, 'label_completer'):
                    self.label_completer.popup().hide()
                return
            if trigger_char == "@" and hasattr(self, 'skill_completer'):
                self._refresh_cmd_completion_models()
                self.cmd_input.setCompleter(self.skill_completer)
                self.skill_completer.setCompletionPrefix(after)
                self.skill_completer.complete(self.cmd_input.cursorRect())
            elif trigger_char == "#" and hasattr(self, 'label_completer'):
                self._refresh_cmd_completion_models()
                self.cmd_input.setCompleter(self.label_completer)
                self.label_completer.setCompletionPrefix(after)
                self.label_completer.complete(self.cmd_input.cursorRect())
        except Exception:
            pass

    def _on_skill_mention_activated(self, _index=None) -> None:
        text = self.cmd_input.text()
        if not text.endswith(" "):
            self.cmd_input.setText(text + " ")
        self.cmd_input.setCursorPosition(len(self.cmd_input.text()))

    def _on_label_mention_activated(self, _index=None) -> None:
        text = self.cmd_input.text()
        if not text.endswith(" "):
            self.cmd_input.setText(text + " ")
        self.cmd_input.setCursorPosition(len(self.cmd_input.text()))

    def _send_command(self):
        txt = (self.cmd_input.text() or "").strip()
        if not txt:
            return
        if txt.startswith('/'):
            cmd = txt.split()[0].lower()
            if cmd in ('/help', '/?'):
                QMessageBox.information(self, "Comandi", "/help\n/chat apre chat modello\n/info apre log e diagnostica\n/logs apre log utente\n/clear pulisce input\n\nMenzioni: @skill  #etichetta")
            elif cmd == '/chat':
                self._open_chat_panel()
            elif cmd == '/info':
                self._show_info_logs()
            elif cmd == '/logs':
                try:
                    pth = BASE_DIR / 'logs' / 'user_actions.log'
                    if pth.exists():
                        QDesktopServices.openUrl(QUrl.fromLocalFile(str(pth)))
                    else:
                        self._show_info_logs()
                except Exception:
                    self._show_info_logs()
            elif cmd == '/clear':
                self.cmd_input.clear()
                return
            else:
                self._status(f"Comando sconosciuto: {cmd} (usa /help)")
            self.cmd_input.clear()
            return

        if not HAVE_SWARM:
            QMessageBox.information(self, "Comando", f"Demo: {txt}")
            return
        extra = []
        for tok in txt.split():
            tok = tok.strip('"\'')
            pth = Path(tok)
            if pth.exists() and pth.is_file():
                extra.append(str(pth))
        for f in (getattr(self, '_cmd_attachments', []) + extra):
            try:
                from CORE.rag_store import ingest
                meta = ingest(f)
                self._status(f"📚 Ingest RAG: {meta.name}")
            except Exception as e:
                self._status(f"⚠️ Ingest {Path(f).name}: {e}")
        self._cmd_attachments = []
        try:
            from CORE.task_queue import add_task
            add_task(title=txt[:120], description=txt,
                     project_path=self._current_project_path or None)
            self._status("Comando inviato alla coda task")
            self._refresh_tasks()
            self._refresh_work_page()
        except Exception as e:
            QMessageBox.warning(self, "Errore", f"Invio comando fallito: {e}")
            return
        self.cmd_input.clear()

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

    def _open_chat_panel(self):
        """Apre pannello Chat per provare il modello senza creare task/agent."""
        try:
            from GUI.chat_panel import ChatPanel
            w = ChatPanel()
            w.setWindowTitle("ByteSwarmY — Chat")
            w.resize(900, 700)
            w.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
            w.show()
            self._open_windows.append(w)
            self._status("Chat aperta (test modello diretto)")
        except Exception as e:
            self._status(f"Chat non disponibile: {e}")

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

    def _play_label_mode(self):
        mode = getattr(self, '_play_label_mode_pref', None)
        if mode in ('playstop', 'avviaferma'):
            return mode
        pref_path = BASE_DIR / 'data' / 'state' / 'gui3_prefs.json'
        try:
            import json as _json
            if pref_path.exists():
                mode = (_json.loads(pref_path.read_text(encoding='utf-8')) or {}).get('play_label_mode', 'ask')
        except Exception:
            mode = 'ask'
        if mode in ('playstop', 'avviaferma'):
            self._play_label_mode_pref = mode
            return mode
        box = QMessageBox(self)
        box.setWindowTitle("Pulsante avvio")
        box.setIcon(QMessageBox.Icon.Question)
        box.setText("Come vuoi mostrare il pulsante di avvio/arresto?")
        btn_a = box.addButton("Play / Stop", QMessageBox.ButtonRole.AcceptRole)
        btn_b = box.addButton("Avvia / Ferma (▶ ⏸)", QMessageBox.ButtonRole.ActionRole)
        box.addButton("Annulla", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is btn_a:
            mode = 'playstop'
        elif clicked is btn_b:
            mode = 'avviaferma'
        else:
            return 'avviaferma'
        self._play_label_mode_pref = mode
        try:
            import json as _json
            pref_path.parent.mkdir(parents=True, exist_ok=True)
            data = {}
            if pref_path.exists():
                data = _json.loads(pref_path.read_text(encoding='utf-8')) or {}
            data['play_label_mode'] = mode
            pref_path.write_text(_json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
        except Exception:
            pass
        return mode

    def _refresh_play_stop_label(self):
        btn = getattr(self, 'play_btn', None)
        if btn is None:
            return
        try:
            import os
            base = str(BASE_DIR)
            pause_file = os.path.join(base, 'state', 'pause.flag')
            running = False
            try:
                if hasattr(self, '_is_orchestrator_running'):
                    running = bool(self._is_orchestrator_running())
                else:
                    pid_file = os.path.join(base, 'state', 'orchestrator.pid')
                    if os.path.exists(pid_file):
                        pid = int(open(pid_file).read().strip())
                        os.kill(pid, 0)
                        running = True
            except Exception:
                running = False
            paused = os.path.exists(pause_file)
            mode = getattr(self, '_play_label_mode_pref', None)
            if mode not in ('playstop', 'avviaferma'):
                try:
                    import json as _json
                    pref_path = BASE_DIR / 'data' / 'state' / 'gui3_prefs.json'
                    if pref_path.exists():
                        mode = (_json.loads(pref_path.read_text(encoding='utf-8')) or {}).get('play_label_mode')
                except Exception:
                    mode = None
            if mode not in ('playstop', 'avviaferma'):
                mode = 'avviaferma'
            if running and not paused:
                btn.setText("■ Stop" if mode == 'playstop' else "■ Ferma")
                btn.setToolTip("Ferma/Pausa orchestratore")
            elif running and paused:
                btn.setText("▶ Play" if mode == 'playstop' else "▶ Riprendi")
                btn.setToolTip("Riprendi orchestratore")
            else:
                btn.setText("▶ Play" if mode == 'playstop' else "▶ Avvia")
                btn.setToolTip("Avvia orchestratore")
            btn.setMinimumWidth(90)
        except Exception:
            pass

    def _sync_toggle_icon(self):
        try:
            super()._sync_toggle_icon()
        except Exception:
            pass
        self._refresh_play_stop_label()

    def _toggle_orchestrator(self):
        # chiedi una sola volta la preferenza etichetta
        try:
            self._play_label_mode()
        except Exception:
            pass
        try:
            super()._toggle_orchestrator()
        finally:
            self._refresh_play_stop_label()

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

    def _setup_cmd_completers(self):
        try:
            from PyQt6.QtCore import QStringListModel
            self._skill_model = QStringListModel(self)
            self._label_model = QStringListModel(self)
            self._refresh_cmd_completion_models()
            self.skill_completer = QCompleter(self._skill_model, self)
            self.skill_completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
            self.skill_completer.setFilterMode(Qt.MatchFlag.MatchContains)
            self.skill_completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
            self.skill_completer.activated.connect(self._on_skill_mention_activated)
            self.label_completer = QCompleter(self._label_model, self)
            self.label_completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
            self.label_completer.setFilterMode(Qt.MatchFlag.MatchContains)
            self.label_completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
            self.label_completer.activated.connect(self._on_label_mention_activated)
            self.cmd_input.textEdited.connect(self._on_cmd_text_changed)
        except Exception:
            pass

    def _refresh_cmd_completion_models(self):
        try:
            names = []
            skills_dir = BASE_DIR / '.opencode' / 'skill'
            if skills_dir.exists():
                for d in sorted(skills_dir.iterdir()):
                    if d.is_dir():
                        names.append(d.name)
            self._skill_model.setStringList(names)
        except Exception:
            pass
        try:
            from CORE.labels import list_labels
            self._label_model.setStringList([l.get('name','') for l in list_labels() if l.get('name')])
        except Exception:
            try:
                self._label_model.setStringList([])
            except Exception:
                pass

    def _on_cmd_text_changed(self, text: str) -> None:
        try:
            cursor = self.cmd_input.cursorPosition()
            before = text[:cursor]
            trigger_idx = -1
            trigger_char = ""
            for i in range(len(before) - 1, -1, -1):
                ch = before[i]
                if ch in "@#":
                    prev = before[i - 1] if i > 0 else " "
                    if prev.isspace() or i == 0:
                        trigger_idx = i
                        trigger_char = ch
                    break
                if ch.isspace():
                    break
            if trigger_idx < 0:
                if hasattr(self, 'skill_completer'):
                    self.skill_completer.popup().hide()
                if hasattr(self, 'label_completer'):
                    self.label_completer.popup().hide()
                return
            after = text[trigger_idx + 1:cursor]
            if " " in after or "\n" in after:
                if hasattr(self, 'skill_completer'):
                    self.skill_completer.popup().hide()
                if hasattr(self, 'label_completer'):
                    self.label_completer.popup().hide()
                return
            if trigger_char == "@" and hasattr(self, 'skill_completer'):
                self._refresh_cmd_completion_models()
                self.cmd_input.setCompleter(self.skill_completer)
                self.skill_completer.setCompletionPrefix(after)
                self.skill_completer.complete(self.cmd_input.cursorRect())
            elif trigger_char == "#" and hasattr(self, 'label_completer'):
                self._refresh_cmd_completion_models()
                self.cmd_input.setCompleter(self.label_completer)
                self.label_completer.setCompletionPrefix(after)
                self.label_completer.complete(self.cmd_input.cursorRect())
        except Exception:
            pass

    def _on_skill_mention_activated(self, _index=None) -> None:
        text = self.cmd_input.text()
        if not text.endswith(" "):
            self.cmd_input.setText(text + " ")
        self.cmd_input.setCursorPosition(len(self.cmd_input.text()))

    def _on_label_mention_activated(self, _index=None) -> None:
        text = self.cmd_input.text()
        if not text.endswith(" "):
            self.cmd_input.setText(text + " ")
        self.cmd_input.setCursorPosition(len(self.cmd_input.text()))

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



    def _open_logs_folder(self):
        pth = BASE_DIR / 'logs'
        pth.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(pth)))

    def _open_code_explorer(self):
        try:
            from GUI.code_explorer import CodeExplorerWindow
            w = CodeExplorerWindow()
            w.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
            w.show()
            self._open_windows.append(w)
        except Exception as e:
            self._status(f"Code Explorer non disponibile: {e}")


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
