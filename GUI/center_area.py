"""center_area.py — Area centrale del Control Center (plancia + log + stack).

Estratto da GUI/control_center.py per ridurre il monolite.
"""

from __future__ import annotations

import json

from pathlib import Path

from PyQt6 import QtWidgets
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QStackedWidget, QScrollArea,
    QSizePolicy, QTextEdit,
)
from PyQt6.QtCore import Qt, QEvent

from GUI.panel_kit import panel_header
from GUI.categorized_log_viewer import CategorizedLogViewer
from GUI.code_explorer import CodeExplorer
from GUI.backup_code_logs import BackupCodeLogs
from GUI.integrity_tests_panel import IntegrityTestsPanel
from GUI.software_security_panel import SoftwareSecurityPanel
from GUI.panels import (
    PLANCIA_CATEGORIES, wrap_in_panel_page, build_plancia_categories,
    build_scheduler_page, build_actors_page, build_config_page,
    build_cicd_page, build_clean_code_page, build_skills_page,
    build_plugins_page,
)



class CenterArea(QWidget):
    def __init__(self, parent):
        super().__init__()
        self.main_win = parent
        self._editor_column = None

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.main_stack = QStackedWidget()

        main_scroll, main_widget, main_lay = self._build_main_scroll()
        self._build_chat_and_search()
        self._build_plancia_tabs(main_lay)
        main_scroll.setWidget(main_widget)
        self.main_stack.addWidget(main_scroll)
        self._build_detail_stack()
        root.addWidget(self.main_stack, stretch=1)

        # ── Polling chiarimento (Fase 9): se il worker scrive
        # state/clarification.txt, mostra un dialog di input e scrive la
        # risposta in state/clarification_answer.txt (il worker la legge).
        try:
            from PyQt6.QtCore import QTimer as _QTimer
            from PyQt6.QtWidgets import QInputDialog as _QInputDialog
            self._clar_timer = _QTimer(self)
            self._clar_timer.setInterval(1000)

            def _poll_clarification():
                try:
                    import os as _os
                    if _os.environ.get("PYTEST_CURRENT_TEST"):
                        return
                    p = Path("state") / "clarification.txt"
                    if not p.exists():
                        return
                    text = p.read_text(encoding="utf-8")
                    if not text.strip():
                        return
                    ans, ok = _QInputDialog.getText(
                        self.main_win, "Chiarimento task",
                        "Il worker ha bisogno di chiarimenti:\n\n" + text +
                        "\n\nRisposta (es. 1,2,1):")
                    ans_path = Path("state") / "clarification_answer.txt"
                    ans_path.parent.mkdir(parents=True, exist_ok=True)
                    ans_path.write_text(ans if ok else "", encoding="utf-8")
                    try:
                        p.unlink(missing_ok=True)
                    except Exception:
                        pass
                except Exception:
                    pass

            self._clar_timer.timeout.connect(_poll_clarification)
            self._clar_timer.start()
        except Exception:
            pass

    def _build_main_scroll(self):
        main_scroll = QScrollArea()
        main_scroll.setWidgetResizable(True)
        main_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        # Sicurezza: se un pannello supera la larghezza della finestra, la
        # scrollbar compara invece di tagliare il contenuto (prima sempre
        # spenta → taglio irrecuperabile).
        main_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        main_widget = QWidget()
        main_lay = QVBoxLayout(main_widget)
        main_lay.setContentsMargins(16, 8, 16, 16)
        main_lay.setSpacing(12)
        return main_scroll, main_widget, main_lay

    def _build_chat_and_search(self):
        # Il log viewer vive nel pannello dedicato "Log — Diario di Bordo"
        # (categoria Analisi & Report), non in una sezione vuota in cima.
        self.log_viewer = CategorizedLogViewer()

        # ── Chat - Test modelli (scheda dedicata, a sinistra della Plancia) ──
        from GUI.chat_panel import ChatPanel
        self.chat_panel = ChatPanel()

        # ── Barra di ricerca globale (filtra le card per categoria) ───
        # Cerca per titolo, sottotitolo o badge; le card non matchanti
        # vengono nascoste e le categorie vuote collassate automaticamente.
        from PyQt6.QtWidgets import QLineEdit as _QLineEdit, QComboBox as _QComboBox
        self.global_search = _QLineEdit()
        self.global_search.setPlaceholderText(
            "🔍 Cerca tra le card…  (es. \"task\", \"git\", \"ci/cd\", \"sicurezza\")"
        )
        # Global search style now handled by global QSS
        self.global_search.textChanged.connect(self._on_global_search)
        self.global_search.returnPressed.connect(self._on_global_search_enter)

        # Filtro categorie accanto alla ricerca (evita il "▼ vuoto")
        self.search_category = _QComboBox()
        self.search_category.addItem("Tutte le categorie")
        self.search_category.setMinimumWidth(140)
        self.search_category.setToolTip("Filtra le card per categoria")
        # Category filter style now handled by global QSS

        self._build_analysis_panels()

    def _build_plancia_tabs(self, main_lay):
        # ── Plancia a schede: una scheda per categoria, righe compatte
        # dentro ogni scheda (niente griglie di tile da scorrere). ─────
        (self.plancia_tabs, self.cards,
         self.card_categories) = build_plancia_categories(self.open_panel)

        # Compatibilità con test/vecchi riferimenti: le card "strumenti"
        # sono ora distribuite nelle categorie.
        self.tools_cards = {}

        # Popola il filtro categorie con i titoli reali delle schede.
        self.search_category.blockSignals(True)
        for cat in PLANCIA_CATEGORIES:
            self.search_category.addItem(
                f"{cat['icon']} {cat['title']}", cat["key"])
        self.search_category.blockSignals(False)

        # ── Tab principale: Chat a sinistra, Plancia a destra ─────────
        from PyQt6.QtWidgets import QTabWidget as _QTabWidget
        self.main_tabs = _QTabWidget()
        self.main_tabs.setDocumentMode(True)

        # Tab Plancia di controllo (scheda a tutti gli effetti)
        plancia_page = QWidget()
        plancia_lay = QVBoxLayout(plancia_page)
        plancia_lay.setContentsMargins(0, 0, 0, 0)
        plancia_lay.setSpacing(8)
        search_row = QHBoxLayout()
        search_row.setContentsMargins(0, 0, 0, 0)
        search_row.setSpacing(8)
        search_row.addWidget(self.search_category, 0)
        search_row.addWidget(self.global_search, 1)
        plancia_lay.addLayout(search_row)
        plancia_lay.addWidget(self.plancia_tabs, 1)

        # Ordine: Chat a sinistra, Plancia di controllo a destra
        self.main_tabs.addTab(self.chat_panel, "💬 Chat - Test modelli")
        self.main_tabs.addTab(plancia_page, "✈️ Plancia di controllo")
        self.main_tabs.setCurrentIndex(1)  # default: Plancia

        # Alias compatibilità (nessuna CollapsibleSection)
        self.chat_section = None
        self.plancia_section = None
        self._recent_panels = self._load_recent_panels()

        main_lay.addWidget(self.main_tabs, 1)

    def _build_detail_stack(self):
        self.detail_stack = QStackedWidget()
        self.panel_pages = {}
        self._build_primary_panel_pages()
        self._build_analysis_tool_pages()
        self._build_extra_panel_pages()
        self._setup_direct_tabs()
        self._build_skills_plugins_pages()
        self.main_stack.addWidget(self.detail_stack)

    def _build_primary_panel_pages(self):
        # Pannello "coda" → TaskSchedulerPanel (Code Task con orari)
        scheduler_page = build_scheduler_page(self.main_win.get_current_project_path)
        self.panel_pages["coda"] = scheduler_page
        self.detail_stack.addWidget(scheduler_page)

        # Pannello "modelli" → ActorsPanel (3 attori: LLM + Decision + Timestral)
        actors_page = build_actors_page()
        self.panel_pages["modelli"] = actors_page
        self.detail_stack.addWidget(actors_page)

        # Pannello "config" → SettingsPanel interattivo (tema, lingua, Git)
        config_page = build_config_page(self._apply_theme_live, self._on_gui_debug_changed)
        self.panel_pages["config"] = config_page
        self.detail_stack.addWidget(config_page)

        # Pannello "cicd" → CICDPipelinePanel (pipeline build/test/deploy)
        cicd_page = build_cicd_page()
        self.panel_pages["cicd"] = cicd_page
        self.detail_stack.addWidget(cicd_page)

        # Pannello "clean_code" → CleanCodePanel (lint, complexity, architettura)
        clean_code_page = build_clean_code_page()
        self.panel_pages["clean_code"] = clean_code_page
        self.detail_stack.addWidget(clean_code_page)

    def _build_analysis_tool_pages(self):
        # ── 5 pannelli strumenti di analisi ────────────────────────────
        # Ognuno dei 5 widget istanziati sopra viene avvolto in una pagina
        # con header "← Indietro alla Plancia (Backspace)" + titolo, poi aggiunto al
        # detail_stack. La key deve combaciare con quella usata nelle
        # PlanciaCard delle categorie (vedi PLANCIA_CATEGORIES in panels.py).
        self.panel_pages["code_explorer"] = wrap_in_panel_page(
            "🎮 Navigatore di codice Interattivo", self.code_explorer, self.back_to_main
        )
        self.detail_stack.addWidget(self.panel_pages["code_explorer"])

        self.panel_pages["backup_logs"] = wrap_in_panel_page(
            "💾 Backup Code — Git Logs", self.backup_logs, self.back_to_main
        )
        self.detail_stack.addWidget(self.panel_pages["backup_logs"])

        self.panel_pages["logs"] = wrap_in_panel_page(
            "📜 Log — Diario di Bordo", self.log_viewer, self.back_to_main
        )
        self.detail_stack.addWidget(self.panel_pages["logs"])

        self.panel_pages["integrity"] = wrap_in_panel_page(
            "🧪 Test di integrità del software", self.integrity_panel, self.back_to_main
        )
        self.detail_stack.addWidget(self.panel_pages["integrity"])

        self.panel_pages["security"] = wrap_in_panel_page(
            "🛡️ Sicurezza del software & anti-manomissione", self.security_panel, self.back_to_main
        )
        self.detail_stack.addWidget(self.panel_pages["security"])

    def _build_extra_panel_pages(self):
        # Pannello "audit_project" → AuditProjectPanel (gate su progetto target)
        from GUI.audit_project_panel import AuditProjectPanel
        self.panel_pages["audit_project"] = AuditProjectPanel()
        self.detail_stack.addWidget(self.panel_pages["audit_project"])

        # Pannello "debt_ledger" → DebtLedgerPanel (coda rifattorizzazioni,
        # Cycle 70: regola di parità GUI — ogni funzione del ledger è qui)
        from GUI.debt_ledger_panel import DebtLedgerPanel
        self.panel_pages["debt_ledger"] = DebtLedgerPanel()
        self.detail_stack.addWidget(self.panel_pages["debt_ledger"])

        # Pannello "fan_control" → FanPanel (controllo ventole nbfc+pkexec,
        # Cycle 77: prerequisito dei run LLM — limite termico 60°C)
        from GUI.fan_panel import FanPanel
        self.panel_pages["fan_control"] = FanPanel()
        self.detail_stack.addWidget(self.panel_pages["fan_control"])

        # Pannello "hardware" → HardwarePanel (profilo GPU/memoria + strategia)
        from GUI.hardware_panel import HardwarePanel
        self.panel_pages["hardware"] = HardwarePanel()
        self.detail_stack.addWidget(self.panel_pages["hardware"])

        # Pannello "test" → TestSuitePanel (runner per-file con timeout)
        from GUI.test_suite_panel import TestSuitePanel
        self.panel_pages["test"] = TestSuitePanel()
        self.detail_stack.addWidget(self.panel_pages["test"])

        # Pannello "miglioramenti" → ImprovementsPanel (grafico dei
        # miglioramenti, Cycle 85e: RAG/DOCS/grafici/miglioramenti.svg)
        from GUI.improvements_panel import ImprovementsPanel
        self.panel_pages["miglioramenti"] = ImprovementsPanel()
        self.detail_stack.addWidget(self.panel_pages["miglioramenti"])

        # Pannello "circuit" → CircuitPanel (piccoli circuiti elettrici → SVG)
        from GUI.circuit_panel import CircuitPanel
        self.panel_pages["circuit"] = CircuitPanel()
        self.detail_stack.addWidget(self.panel_pages["circuit"])

        # Pannello "rag_docs" → RagDocsPanel (ingestione documenti RAG)
        from GUI.rag_panel import RagDocsPanel
        self.panel_pages["rag_docs"] = RagDocsPanel()
        self.detail_stack.addWidget(self.panel_pages["rag_docs"])

    def _setup_direct_tabs(self):
        # Schede dirette (meno click): pannelli frequenti come tab principali
        self._direct_tab_keys = ["rag_docs", "circuit", "miglioramenti", "config"]
        for key, label in [
            ("rag_docs", "📚 RAG Documenti"),
            ("circuit", "🔌 Circuiti SVG"),
            ("miglioramenti", "📈 Miglioramenti"),
            ("config", "⚙️ Sistema"),
        ]:
            w = self.panel_pages.get(key)
            if w is not None:
                # sposta dal detail_stack alla tab diretta
                self.detail_stack.removeWidget(w)
                self.main_tabs.addTab(w, label)

    def _build_skills_plugins_pages(self):
        # Pannello "skills" → SkillsPanel (elenco di tutte le skill
        # operative del repo, lette da file: zero LLM, deterministico)
        self.panel_pages["skills"] = build_skills_page()
        self.detail_stack.addWidget(self.panel_pages["skills"])

        # Pannello "plugins" → PluginsPanel (manifest PLUGINS/, toggle
        # persistente, dipendenze mancanti visibili: zero LLM)
        self.panel_pages["plugins"] = build_plugins_page()
        self.detail_stack.addWidget(self.panel_pages["plugins"])

    def _recent_state_path(self):
        return Path(__file__).resolve().parent.parent / "data" / "state" / "recent_panels.json"

    def _load_recent_panels(self):
        p = self._recent_state_path()
        try:
            if p.exists():
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    return [x for x in data if isinstance(x, str)][:6]
        except Exception:
            pass
        return []

    def _save_recent_panels(self):
        p = self._recent_state_path()
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(self._recent_panels[:6], ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _panel_label(self, key):
        labels = {
            "rag_docs": "📚 RAG Documenti", "circuit": "🔌 Circuiti SVG",
            "miglioramenti": "📈 Miglioramenti", "config": "⚙️ Impostazioni",
            "skills": "🧩 Skill", "test": "🧪 Test", "coda": "🗂️ Coda",
            "logs": "📜 Log", "hardware": "🖥️ Hardware",
        }
        return labels.get(key, key)

    def _refresh_recent_buttons(self):
        if not hasattr(self, "_recent_row"):
            return
        # remove old buttons (keep first label)
        while self._recent_row.count() > 1:
            item = self._recent_row.takeAt(1)
            w = item.widget()
            if w:
                w.deleteLater()
        if not self._recent_panels:
            pass
        else:
            for key in self._recent_panels[:6]:
                b = QtWidgets.QPushButton(self._panel_label(key))
                b.clicked.connect(lambda _=False, k=key: self.open_panel(k))
                self._recent_row.addWidget(b)
        self._recent_row.addStretch(1)


    def _build_analysis_panels(self):
        # ── Widget dei pannelli di analisi (istanziati una sola volta) ──
        UNIFORM_CONTENT_HEIGHT = 220  # altezza minima del content

        def _force_content_size(widget):
            """Altezza minima 220 + espansione verticale."""
            widget.setMinimumHeight(UNIFORM_CONTENT_HEIGHT)
            widget.setMaximumHeight(16777215)  # QWIDGETSIZE_MAX: no cap
            widget.setSizePolicy(QSizePolicy.Policy.Expanding,
                                QSizePolicy.Policy.Expanding)

        self.code_explorer = CodeExplorer()
        _force_content_size(self.code_explorer)
        self.backup_logs = BackupCodeLogs()
        _force_content_size(self.backup_logs)
        # log_viewer è già stato creato sopra, lo riusiamo
        _force_content_size(self.log_viewer)
        self.integrity_panel = IntegrityTestsPanel()
        _force_content_size(self.integrity_panel)
        self.security_panel = SoftwareSecurityPanel()
        _force_content_size(self.security_panel)
    def open_panel(self, key):
        if key in self.panel_pages:
            # schede dirette nel tab principale
            if key in getattr(self, "_direct_tab_keys", []):
                w = self.panel_pages[key]
                idx = self.main_tabs.indexOf(w)
                if idx >= 0:
                    self.main_stack.setCurrentIndex(0)
                    self.main_tabs.setCurrentIndex(idx)
                else:
                    self.main_stack.setCurrentIndex(1)
                    self.detail_stack.setCurrentWidget(w)
            else:
                self.main_stack.setCurrentIndex(1)
                self.detail_stack.setCurrentWidget(self.panel_pages[key])
            # Refresh della lista task quando si apre il pannello Coda,
            # così mostra sempre i task del progetto corrente
            if key == "coda":
                self.panel_pages["coda"].refresh()
            # recenti
            try:
                seen = set(); dedup=[]
                for k in [key] + [x for x in getattr(self, "_recent_panels", []) if x != key]:
                    if k not in seen:
                        seen.add(k); dedup.append(k)
                self._recent_panels = dedup[:6]
                self._save_recent_panels()
                if hasattr(self, "_refresh_recent_buttons"):
                    self._refresh_recent_buttons()
            except Exception:
                pass

    def _card_search_haystack(self, card) -> str:
        from PyQt6.QtWidgets import QLabel as _QLabel
        return " ".join(
            " ".join(child.text().split()).lower()
            for child in card.findChildren(_QLabel)
        )

    def _apply_card_search_filter(self, query, cat_key):
        visible_cards = set()
        for key, card in self.cards.items():
            card_cat = self.card_categories.get(key)
            in_category = not cat_key or card_cat == cat_key
            if not hasattr(card, "_search_orig_style"):
                card._search_orig_style = card.styleSheet()
            haystack = self._card_search_haystack(card)
            matches_query = not query or query in haystack
            visible = in_category and matches_query
            card.setVisible(visible)
            if visible:
                visible_cards.add(key)
            if query and visible:
                card.setStyleSheet(
                    "QFrame#card { border: 2px solid #2563eb; border-radius: 8px; "
                    "background: rgba(37,99,235,0.06); }"
                )
            else:
                card.setStyleSheet(card._search_orig_style or "")
        return visible_cards

    def _update_plancia_tabs_for_search(self, visible_cards, query, cat_key):
        # Schede della Plancia: mostra solo le categorie con risultati e
        # porta in primo piano la prima scheda utile.
        visible_category_keys = set()
        for key in visible_cards:
            cat_key_for_card = self.card_categories.get(key)
            if cat_key_for_card:
                visible_category_keys.add(cat_key_for_card)
        first_visible_tab = None
        for tab_index, cat in enumerate(PLANCIA_CATEGORIES):
            is_visible = cat["key"] in visible_category_keys
            self.plancia_tabs.setTabVisible(tab_index, is_visible)
            if is_visible and first_visible_tab is None:
                first_visible_tab = tab_index
        if first_visible_tab is not None and (
                query or cat_key
                or not self.plancia_tabs.isTabVisible(
                    self.plancia_tabs.currentIndex())):
            self.plancia_tabs.setCurrentIndex(first_visible_tab)

    def _on_global_search(self, text=None):
        """Filtra righe e schede in base a testo e categoria selezionata.

        - Testo vuoto + "Tutte le categorie": mostra tutte le schede.
        - Categoria selezionata: mostra solo quella scheda.
        - Testo: nasconde le righe non corrispondenti e le schede vuote;
          porta in primo piano la prima scheda con almeno un match.
        """
        if not hasattr(self, "cards"):
            return
        if not isinstance(text, str):
            text = self.global_search.text() if hasattr(self, "global_search") else ""
        query = text.strip().lower()
        cat_key = (self.search_category.currentData()
                   if hasattr(self, "search_category") else None)
        visible_cards = self._apply_card_search_filter(query, cat_key)
        self._update_plancia_tabs_for_search(visible_cards, query, cat_key)
        # Forza aggiornamento layout per far sparire le card nascoste
        try:
            from PyQt6.QtWidgets import QApplication
            QApplication.processEvents()
            self.updateGeometry()
        except Exception:
            pass

    def _on_global_search_enter(self):
        """Premi Invio nella ricerca globale: se c'è un solo match,
        apri direttamente quel pannello (menù specifico)."""
        query = self.global_search.text().strip().lower()
        if not query:
            return
        matches = []
        for key, card in self.cards.items():
            if query in self._card_search_haystack(card):
                matches.append(key)
        if len(matches) == 1:
            self.open_panel(matches[0])

    def back_to_main(self):
        self.main_stack.setCurrentIndex(0)
        # torna alla Plancia di controllo (non a una scheda diretta)
        try:
            if hasattr(self, "main_tabs"):
                for i in range(self.main_tabs.count()):
                    if "Plancia" in self.main_tabs.tabText(i):
                        self.main_tabs.setCurrentIndex(i)
                        break
        except Exception:
            pass

    def eventFilter(self, obj, event):
        # Scorciatoie globali (Backspace = Indietro alla Plancia,
        # "/" con campo vuoto = scrivi nel campo comando in basso).
        try:
            from PyQt6.QtWidgets import QApplication
            if event.type() != QEvent.Type.KeyPress:
                return False
            if QApplication.activeModalWidget() is not None:
                return False
            from PyQt6.QtWidgets import (
                QApplication, QLineEdit, QTextEdit, QPlainTextEdit, QComboBox,
                QSpinBox, QDoubleSpinBox, QDateTimeEdit,
            )
            focus = QApplication.focusWidget()
            is_editor = isinstance(focus, (QLineEdit, QTextEdit, QPlainTextEdit,
                                           QComboBox, QSpinBox, QDoubleSpinBox,
                                           QDateTimeEdit))
            key = event.key()
            # ESC → chiude l'overlay dei ringraziamenti (se aperto)
            main_esc = getattr(self, "main_win", None)
            if (key == Qt.Key.Key_Escape and main_esc is not None
                    and getattr(main_esc, "_credits_overlay", None) is not None):
                try:
                    main_esc._close_credits()
                except Exception:
                    pass
                return True
            # Backspace o Control+W → Indietro alla Plancia
            # (solo fuori dagli editor, oppure dentro un QLineEdit di ricerca vuoto).
            is_ctrl_w = key == Qt.Key.Key_W and bool(
                event.modifiers() & Qt.KeyboardModifier.ControlModifier
            )
            if key == Qt.Key.Key_Backspace or is_ctrl_w:
                if is_editor and isinstance(focus, QLineEdit) and focus.text():
                    return False  # lascia che QLineEdit cancelli il carattere
                ms = getattr(self, "main_stack", None)
                if ms is not None and ms.currentIndex() != 0:
                    self.back_to_main()
                    return True
                return False
            # "/" → scrivi nel campo comando in basso (se vuoto)
            if key == Qt.Key.Key_Slash and not is_editor:
                main_win = getattr(self, "main_win", None)
                inp = getattr(main_win, "cmd_input", None) if main_win is not None else getattr(self, "cmd_input", None)
                if inp is not None:
                    inp.setFocus()
                    if not inp.text():
                        inp.setText("/")
                    else:
                        # inserisci "/" alla posizione del cursore
                        pos = inp.cursorPosition()
                        txt = inp.text()
                        inp.setText(txt[:pos] + "/" + txt[pos:])
                        inp.setCursorPosition(pos + 1)
                    return True
            return False
        except Exception:
            return False



    def _on_accordion_toggled(self, expanded: bool):
        """[DEPRECATO] Comportamento accordion sulle vecchie sezioni collassabili.

        Mantenuto per backward compatibility: le 5 sezioni sono state
        sostituite da PlanciaCard cliccabili, ma se qualche riferimento
        esterno chiama ancora questo metodo non crasha (no-op).
        """
        return

    def _build_panel_page(self, title, content, key):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(20, 20, 20, 20)
        lay.setSpacing(14)

        # Header: pulsante Indietro + titolo
        lay.addLayout(panel_header(title, self.back_to_main))

        body = QTextEdit()
        body.setReadOnly(True)
        body.setPlainText(content)
        # Stile dal tema app-level (QTextEdit nei .qss) — segue il tema live.
        body.setStyleSheet(
            "QTextEdit { font-size:13px; padding:20px; "
            "font-family:'JetBrains Mono','Consolas',monospace; }"
        )
        lay.addWidget(body, stretch=1)
        return page











    def _apply_theme_live(self, theme: str):
        """Applica il tema scelto LIVE (nome completo, es. "nord").

        Il QSS del tema va alla finestra ControlCenter (self.main_win);
        il credits overlay usa solo il "kind" (light/dark) perché ha
        due varianti colore, non 10.
        """
        # self = CenterArea; self.main_win = ControlCenter (QMainWindow)
        from GUI.theme import theme as _theme_mod
        main = getattr(self, "main_win", None)
        if main is None:
            print("[tema] main_win non disponibile, salto applicazione live")
            return
        try:
            main.setStyleSheet(_theme_mod.load_stylesheet(theme)
                               + "\n" + main._window_chrome())
            # Palette a tema per i primitive nativi non coperti dal QSS
            # (indicatore checkbox item view, menu non coperti, ...):
            # senza questo restano bianchi nei temi scuri.
            from PyQt6.QtWidgets import QApplication as _QA
            _theme_mod.apply_palette(_QA.instance(), theme)
            # Icone file del drawer: ri-tintate nei temi scuri (la
            # "pagina bianca" di QFileIconProvider è un bagliore altrimenti).
            _drawer = getattr(main, "drawer", None)
            if _drawer is not None and hasattr(_drawer, "on_theme_changed"):
                _drawer.on_theme_changed(_theme_mod.theme_kind(theme))
        except Exception as e:
            print(f"[tema] applicazione '{theme}' fallita: {e}")
            return
        # Dopo il cambio tema, il QSS della finestra e' tornato a 100% base:
        # aggiorna la base dello zoom e ri-applica lo zoom corrente, altrimenti
        # i font-size del tema non scalati "resettano" lo zoom visivo.
        # La cache inline dello zoom e' per-widget e rileva da sola gli
        # stylesheet cambiati fuori dallo zoom (es. tema live): niente clear,
        # che a zoom != 100 ripartirebbe da stili gia' scalati riscalandoli
        # una seconda volta (zone bianche/overflow dopo piu' cambi tema).
        try:
            if hasattr(main, "gui_settings"):
                main._zoom_original_stylesheet = main.styleSheet()
                main._apply_zoom(main.gui_settings.zoom_level)
            else:
                main._zoom_original_stylesheet = main.styleSheet()
        except Exception as e:
            print(f"[tema] riapplica zoom dopo cambio tema fallito: {e}")
        # Applica il kind del tema anche al credits overlay se è aperto
        if hasattr(main, "_credits_overlay") and main._credits_overlay is not None:
            try:
                main._credits_overlay.apply_theme(_theme_mod.theme_kind(theme))
            except Exception as e:
                print(f"[tema] credits overlay apply_theme fallito: {e}")

    def attach_editor_column(self, editor_widget):
        if self._editor_column:
            self._editor_column.deleteLater()
        self._editor_column = editor_widget
        self._editor_column.setMinimumWidth(300)
        self._editor_column.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self.layout().addWidget(self._editor_column)

        # Bug di ingrandimento: su finestra NON massimizzata l'aggiunta dei
        # 500px dell'editor superava il minimo del layout e Qt "ingrandiva"
        # la finestra di colpo (dimensione imprevedibile, contenuto tagliato).
        # Comportamento prevedibile: se non ci sta, si passa a massimizzata.
        try:
            main = getattr(self, "main_win", None)
            if (main is not None and not main.isMaximized()
                    and not main.isFullScreen()
                    and main.width() < 280 + 470 + self._editor_column.width()):
                main.showMaximized()
        except Exception:
            pass

    def detach_editor_column(self):
        if self._editor_column:
            self.layout().removeWidget(self._editor_column)
            self._editor_column = None

    # ═════════════════════════════════════════════════════════════
    # DEBUG GUI — barra info-widget sotto il mouse
    # (implementazione in ControlCenter: la barra vive nella statusBar
    # del QMainWindow, qui — QWidget — non esiste statusBar())
    # ═════════════════════════════════════════════════════════════
    def _on_gui_debug_changed(self, enabled: bool):
        """Delega l'attivazione/disattivazione alla finestra principale."""
        self.main_win._on_gui_debug_changed(enabled)


if __name__ == "__main__":
    # ── Crash handler: salva traceback su logs/crash.log prima di terminare ──
    import sys  # noqa: E402  (richiesto dal __main__: launch diretto)
    import traceback as _traceback
    from datetime import datetime as _datetime
    from pathlib import Path as _Path

    _crash_log_dir = _Path("logs")
    _crash_log_dir.mkdir(parents=True, exist_ok=True)
    _crash_log_path = _crash_log_dir / "crash.log"
    _old_excepthook = sys.excepthook

    def _crash_excepthook(_exc_type, _exc_value, _exc_tb):
        _ts = _datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        _lines = [
            "═════════════════════════════════════════════════════════════════════════════════",
            f"CRASH RILEVATO alle {_ts}",
            f"Tipo eccezione: {_exc_type.__name__ if _exc_type else 'Sconosciuto'}",
            f"Messaggio: {_exc_value}",
            "",
            "Traceback:",
        ]
        _lines.extend(_traceback.format_exception(_exc_type, _exc_value, _exc_tb))
        _lines.append(
            "═════════════════════════════════════════════════════════════════════════════════"
        )
        _lines.append("")
        try:
            with open(_crash_log_path, "a", encoding="utf-8") as _f:
                _f.write("\n".join(_lines) + "\n")
        except Exception:
            pass
        try:
            _old_excepthook(_exc_type, _exc_value, _exc_tb)
        except Exception:
            pass

    sys.excepthook = _crash_excepthook

    from PyQt6.QtWidgets import QApplication  # noqa: E402
    from GUI.control_center import ControlCenter  # noqa: E402
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    w = ControlCenter()
    # Ponte remoto per simulare i pulsanti (tools/gui_remote.py).
    # Opt-out: env BYTE_SWARMY_REMOTE=0. Mai raise: fail-open.
    try:
        from GUI.remote_bridge import start_button_bridge
        start_button_bridge(w)
    except Exception as _e:      # la GUI parte comunque
        print(f"[remote-bridge] off: {_e}", file=sys.stderr)
    import os
    from PyQt6.QtGui import QIcon
    # Imposta icona finestra
    icon_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'IMG', 'icona.ico')
    if os.path.exists(icon_path):
        w.setWindowIcon(QIcon(icon_path))
        app.setWindowIcon(QIcon(icon_path))
        fixes_log = "Icona finestra impostata"
    else:
        fixes_log = "Icona non trovata"

    # ── Gestione graceful di Ctrl+C (SIGINT) ───────────────────────
    # Senza questo handler, Qt crasha con core dump quando riceve SIGINT
    # perché il signal arriva nel mezzo del ciclo eventi C++ di Qt e non
    # dà modo a Python/Qt di chiudere gracefully (file JSON potrebbero
    # restare aperti, SQLite lockato, PID file orfano). Con questo handler:
    #   - Primo SIGINT → QApplication.quit() → closeEvent su tutte le
    #     finestre → Qt salva stato, rilascia lock, chiude thread, exit 0
    #   - Secondo SIGINT → fallback a sys.exit(130) (default Unix)
    import signal as _signal
    _sigint_count = [0]

    def _sigint_handler(signum, frame):
        _sigint_count[0] += 1
        if _sigint_count[0] == 1:
            print("\n⚠️  Ctrl+C ricevuto — chiusura graceful della GUI...")
            print("   (premi di nuovo Ctrl+C per forzare l'uscita)")
            try:
                app.quit()
            except Exception:
                sys.exit(130)
        else:
            print("\n⚡ Uscita forzata")
            sys.exit(130)

    _signal.signal(_signal.SIGINT, _sigint_handler)

    # Timer necessario: Qt ha un ciclo eventi C++ che non torna mai al loop
    # Python se l'app è idle. Il timer forza Qt a tornare in Python ogni
    # 200ms, così il signal handler può essere eseguito immediatamente.
    from PyQt6.QtCore import QTimer as _QTimer
    _sigint_timer = _QTimer()
    _sigint_timer.start(200)
    _sigint_timer.timeout.connect(lambda: None)  # no-op

    w.show()
    sys.exit(app.exec())
