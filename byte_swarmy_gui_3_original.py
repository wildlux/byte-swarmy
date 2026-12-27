#!/usr/bin/env python3
"""Prototipo GUI Byte SwarmY — entrypoint.

La UI (widget/helper/costanti) è in GUI/gui3_ui.py per facilitare il
trasporto su nuove interfacce grafiche.
"""
import os
import sys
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
    _real_ollama_host,
    _real_temp_warning,
    _STATUS_GLYPH,
    _rag_class,
    _rag_icon,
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
            sync.start(3000)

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

    def _on_theme_changed(self, index):
        if not HAVE_SWARM:
            return
        name = self._themes[index]
        try:
            settings_store.set_theme(name)
            app = QApplication.instance()
            if app:
                from GUI.theme import theme as theme_mod
                new_qss = theme_mod.load_stylesheet(name) + "\n" + QSS
                app.setStyleSheet(new_qss)
                # reset basi zoom per evitare riscalatura su base già scalata
                self._zoom_base_app_qss = app.styleSheet() or ''
                self._zoom_base_win_qss = self.styleSheet() or ''
                self._set_zoom(getattr(self, '_zoom', 100))
            self._status(f"Tema: {name}")
        except Exception as e:
            self._status(f"Errore tema: {e}")

    # --- zoom ----------------------------------------------------------------

    def _apply_zoom_delta(self, delta):
        self._set_zoom(max(70, min(180, self._zoom + delta)))

    def _zoom_scale_css(self, css: str, factor: float) -> str:
        import re
        def repl(m):
            val = float(m.group(1))
            unit = m.group(2)
            scaled = val * factor
            if unit.lower() == 'px':
                return f"{max(1, int(round(scaled)))}px"
            return f"{max(1.0, scaled):.1f}pt"
        return re.sub(r'(\d+(?:\.\d+)?)(px|pt)', repl, css)

    def _set_zoom(self, level):
        self._zoom = int(level)
        if HAVE_SWARM:
            try:
                settings_store.set_zoom_level(self._zoom)
            except Exception:
                pass
        if hasattr(self, "zoom_lbl"):
            self.zoom_lbl.setText(f"{self._zoom}%")
        app = QApplication.instance()
        if not app:
            return
        factor = max(0.5, min(2.0, self._zoom / 100.0))
        # cattura base (100%) una volta; se il tema cambia, la base va resettata
        if not hasattr(self, '_zoom_base_app_qss'):
            self._zoom_base_app_qss = app.styleSheet() or ''
        if not hasattr(self, '_zoom_base_win_qss'):
            self._zoom_base_win_qss = self.styleSheet() or ''
        f = app.font()
        f.setPointSizeF(max(7.0, 10.5 * factor))
        app.setFont(f)
        try:
            app.setStyleSheet(self._zoom_scale_css(self._zoom_base_app_qss, factor))
            self.setStyleSheet(self._zoom_scale_css(self._zoom_base_win_qss, factor))
        except Exception:
            pass
        for w in app.allWidgets():
            try:
                w.style().unpolish(w)
                w.style().polish(w)
                w.update()
            except Exception:
                pass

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
        has = item is not None
        menu = QMenu(self)
        menu.addAction("Dettagli / Mostra nel Lavoro", self._show_task_details)
        menu.addSeparator()
        menu.addAction("🔄 Aggiorna", self._refresh_tasks)
        menu.addAction("➕ Nuovo task", self._new_task)
        menu.addAction("☐ Seleziona tutti / Deseleziona", self._toggle_task_selection)
        menu.addSeparator()
        # Etichette (stile macOS: pallino colore + nome)
        label_menu = menu.addMenu("🏷️ Etichetta")
        try:
            from CORE import labels as _L
            from GUI.label_swatch import make_swatch
            task_labels = []
            if has:
                tid0 = item.data(0, Qt.ItemDataRole.UserRole)
                try:
                    tasks = load_tasks(self._current_project_path or None)
                    t0 = next((x for x in tasks if str(x.get('id')) == str(tid0)), None)
                    task_labels = (t0.get('labels') or []) if t0 else []
                    if isinstance(task_labels, str):
                        import json as _json
                        task_labels = _json.loads(task_labels) or []
                except Exception:
                    task_labels = []
            for lab in _L.list_labels():
                mark = "✓ " if lab['name'] in task_labels else "   "
                act = label_menu.addAction(make_swatch(lab['color'], 12), mark + lab['name'])
                act.triggered.connect(lambda _=False, tid=str(item.data(0, Qt.ItemDataRole.UserRole)) if has else '', n=lab['name']: self._toggle_task_label(tid, n))
                act.setEnabled(has)
            label_menu.addSeparator()
            act_new = label_menu.addAction("➕ Nuova etichetta...")
            act_new.triggered.connect(lambda _=False, tid=str(item.data(0, Qt.ItemDataRole.UserRole)) if has else '': self._new_task_label(tid))
            act_new.setEnabled(has)
        except Exception:
            label_menu.addAction("(etichette non disponibili)").setEnabled(False)
        menu.addSeparator()
        act_reset = menu.addAction("↩️ Rimetti in coda", self._task_reset_selected)
        act_stop = menu.addAction("⏹️ Ferma", self._task_stop_selected)
        act_approve = menu.addAction("✅ Approva", self._task_approve_selected)
        menu.addSeparator()
        act_del = menu.addAction("🗑️ Elimina", self._delete_task)
        menu.addAction("🧹 Pulisci completati", self._clear_done_tasks)
        has = item is not None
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
        self.work_status.setText(f"{glyph}  stato: {status}  ·  id: {self._work_task_id}")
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

    def _toggle_task_label(self, task_id: str, label_name: str) -> None:
        if not HAVE_SWARM or not task_id:
            return
        helper = getattr(self, '_details_helper', None)
        if helper is not None:
            try:
                helper._current_project_path = self._current_project_path
                helper.main_win = self
                helper._toggle_task_label(task_id, label_name)
                self._refresh_tasks()
                return
            except Exception:
                pass
        # fallback minimo: aggiorna direttamente la coda
        try:
            import json as _json, sqlite3
            db_path = BASE_DIR / 'tasks' / 'queue.db'
            con = sqlite3.connect(str(db_path))
            row = con.execute("SELECT labels FROM tasks WHERE id=?", (task_id,)).fetchone()
            labels = []
            if row and row[0]:
                try:
                    labels = _json.loads(row[0]) or []
                except Exception:
                    labels = []
            if label_name in labels:
                labels = [x for x in labels if x != label_name]
            else:
                labels.append(label_name)
            con.execute("UPDATE tasks SET labels=? WHERE id=?", (_json.dumps(labels, ensure_ascii=False), task_id))
            con.commit(); con.close()
            self._refresh_tasks()
        except Exception as e:
            self._status(f"Errore etichetta: {e}")

    def _new_task_label(self, task_id: str) -> None:
        if not HAVE_SWARM:
            return
        name, ok = QInputDialog.getText(self, "Nuova etichetta", "Nome etichetta (es. bug, UI, urgente):")
        name = (name or "").strip()
        if not ok or not name:
            return
        try:
            from CORE.labels import get_or_create_label
            get_or_create_label(name)
        except Exception:
            pass
        if task_id:
            self._toggle_task_label(task_id, name)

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
            labels = t.get("labels") or []
            if isinstance(labels, str):
                try:
                    import json as _json
                    labels = _json.loads(labels) or []
                except Exception:
                    labels = []
            dot = ""
            if labels:
                # pallini colore macOS-like
                try:
                    from CORE import labels as _L
                    colors = [_L.get_color(x) for x in labels[:3]]
                    dot = " " + "".join("●" for _ in colors)
                except Exception:
                    dot = " ●"
            it = QTreeWidgetItem([f"{glyph}{dot}  {title}"])
            it.setData(0, Qt.ItemDataRole.UserRole, str(t.get("id", "")))
            # colore primo label come icona/swatch
            try:
                if labels:
                    from CORE import labels as _L
                    from GUI.label_swatch import make_swatch
                    it.setIcon(0, make_swatch(_L.get_color(labels[0]), 10))
            except Exception:
                pass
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
                ic = '☑' if selected else '☐'
                nm = 'Deseleziona tutti' if selected else 'Seleziona tutti'
                b.setToolTip(nm)
                mode = getattr(self, '_button_mode', 1)
                b.setText([ic, f"{ic}\n{nm}", f"{ic} {nm}", f"{nm} {ic}", nm][mode])
                try:
                    idx = self.tool_buttons.index((b, icon, name))
                    self.tool_buttons[idx] = (b, ic, nm)
                except Exception:
                    pass
                break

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
        self.work_status.setText(f"{glyph}  stato: {status}  ·  id: {self._work_task_id}")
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
    if HAVE_SWARM:
        try:
            from GUI.theme import theme as theme_mod
            app.setStyleSheet(theme_mod.load_stylesheet(settings_store.get_theme()) + "\n" + QSS)
        except Exception:
            app.setStyleSheet(QSS)
    else:
        app.setStyleSheet(QSS)
    window = Main()
    window._set_zoom(window._zoom)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
