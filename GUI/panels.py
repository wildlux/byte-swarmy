"""
GUI/panels.py — Widget e helper per le aree della plancia di controllo.

Estrae da GUI/control_center.py i componenti della plancia per rendere il
codice più modulare e manutenibile (obiettivo CU6: spezzare control_center.py).
"""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QLabel, QScrollArea, QTabWidget, QVBoxLayout, QGridLayout, QWidget,
    QSizePolicy,
)

from GUI.panel_kit import panel_header


def wrap_in_panel_page(
    title: str,
    widget: QWidget,
    back_callback,
) -> QWidget:
    """Avvolge un widget in una pagina con header "← Indietro" + titolo.

    Pattern comune per tutti i pannelli del detail_stack: header con
    pulsante Indietro + titolo, poi il widget content che riempie lo
    spazio restante.

    Args:
        title: Titolo della pagina (es. "Configurazione").
        widget: Widget contenuto da avvolgere.
        back_callback: Callable chiamato quando si clicca "Indietro".

    Ritorna:
        QWidget con il layout completo della pagina.
    """
    page = QWidget()
    lay = QVBoxLayout(page)
    lay.setContentsMargins(20, 16, 20, 16)
    lay.setSpacing(14)

    # Header: pulsante Indietro + titolo
    lay.addLayout(panel_header(title, back_callback))

    # Content: il widget vero e proprio.
    widget.setMaximumHeight(16777215)  # QWIDGETSIZE_MAX
    lay.addWidget(widget, stretch=1)
    return page


# ══════════════════════════════════════════════════════════════════════
# Costruttori pagine (estratti da CenterArea._build_*_page)
# ══════════════════════════════════════════════════════════════════════

def build_actors_page():
    """Costruisce il pannello Modelli → Attori."""
    from GUI.actors_panel import ActorsPanel
    return ActorsPanel()


def build_cicd_page():
    """Costruisce il pannello CI/CD → CICDPipelinePanel."""
    from GUI.control_center import CICDPipelinePanel
    return CICDPipelinePanel()


def build_clean_code_page():
    """Costruisce il pannello Clean & Architecture Code → CleanCodePanel."""
    from GUI.control_center import CleanCodePanel
    return CleanCodePanel()


def build_skills_page():
    """Costruisce il pannello Skill → SkillsPanel (elenco skill operative)."""
    from GUI.skills_panel import SkillsPanel
    return SkillsPanel()


def build_plugins_page():
    """Costruisce il pannello Plugin → PluginsPanel (tool + skill + prompt)."""
    from GUI.plugins_panel import PluginsPanel
    return PluginsPanel()


def build_config_page(theme_changed_callback, gui_debug_changed_callback):
    """Costruisce il pannello Impostazioni interattivo."""
    from GUI.settings_panel import SettingsPanel
    page = SettingsPanel()
    page.theme_changed.connect(theme_changed_callback)
    page.gui_debug_changed.connect(gui_debug_changed_callback)
    return page


def build_scheduler_page(get_project_path_callback):
    """Costruisce il pannello 'Coda Task' → TaskSchedulerPanel."""
    from GUI.task_scheduler_panel import TaskSchedulerPanel
    return TaskSchedulerPanel(get_project_path=get_project_path_callback)


PLANCIA_CATEGORIES = [
    {
        "key": "operativita",
        "title": "Operatività & AI",
        "icon": "🚀",
        "subcategories": [
            ("Pianificazione", [
                ("coda", "📋 Code Task",
                 "Schedula compiti a orari previsti: one-shot, ricorrenti o giornalieri",
                 "Scheduler", "#f59e0b"),
            ]),
            ("Agenti", [
                ("modelli", "🤖 Modelli → Attori",
                 "Imposta i 3 attori: LLM, Decision Model e Timestral (soglie termiche)",
                 "3 attori", "#2563eb"),
            ]),
            ("Capacità", [
                ("skills", "🎓 Skill",
                 "Le skill operative del sistema: ricerca, report, calcoli, SQL, "
                 "diagrammi SVG — tutte mostrate nella Plancia",
                 "Skills", "#db2777"),
                ("plugins", "🧩 Plugin",
                 "Pacchetti di tool + skill + system prompt: abilita/disabilita "
                 "e vedi subito le dipendenze mancanti",
                 "Plugins", "#0ea5e9"),
            ]),
        ],
    },
    {
        "key": "sviluppo",
        "title": "Sviluppo & Qualità",
        "icon": "🛠️",
        "subcategories": [
            ("Pipeline & test", [
                ("cicd", "🔄 CI/CD",
                 "Pipeline di integrazione e delivery: build, test, deploy automatici",
                 "Pipeline", "#dc2626"),
                ("test", "🧪 Test Suite",
                 "Esegue la suite di test: runner per-file con timeout, esito salvato",
                 "Tests", "#ea580c"),
            ]),
            ("Qualità del codice", [
                ("clean_code", "✨ Clean & Architecture Code",
                 "Verifica qualità codice: lint, complexity, duplicazione, architettura",
                 "Quality", "#7c3aed"),
                ("audit_project", "🔍 Audit Progetto",
                 "Quality gate su un progetto target: porte esposte, tunnel, codice morto",
                 "Gate", "#9333ea"),
            ]),
            ("Debito tecnico", [
                ("debt_ledger", "🏛️ Registro del debito",
                 "Coda di rifattorizzazioni e ottimizzazioni: stato, priorità e "
                 "verifica anti-stantio (SQLite, pianificazione fredda)",
                 "Debt", "#b45309"),
            ]),
        ],
    },
    {
        "key": "analisi",
        "title": "Analisi & Report",
        "icon": "🔍",
        "subcategories": [
            ("Esplorazione", [
                ("code_explorer", "🎮 Navigatore di codice",
                 "Esplora classi, funzioni e variabili del progetto con grafo interattivo",
                 "Explorer", "#0891b2"),
            ]),
            ("Cronologia", [
                ("logs", "📜 Log — Diario di Bordo",
                 "Cronologia eventi del sistema: info, debug, success ed errori",
                 "Logs", "#ca8a04"),
                ("backup_logs", "💾 Backup Code — Git Logs",
                 "Log dei push su GitHub, GitLab e Git generici con stato pipeline CI",
                 "Backup", "#475569"),
            ]),
        ],
    },
    {
        "key": "sicurezza",
        "title": "Sicurezza & Integrità",
        "icon": "🛡️",
        "subcategories": [
            ("Hardening", [
                ("security", "🛡️ Sicurezza & anti-manomissione",
                 "Scansioni di sicurezza, rilevamento manomissioni e hardening",
                 "Security", "#b91c1c"),
            ]),
            ("Verifiche", [
                ("integrity", "🧪 Test di integrità",
                 "Verifica checksum e integrità dei file critici del software",
                 "Tests", "#0d9488"),
            ]),
        ],
    },
    {
        "key": "hardware",
        "title": "Hardware",
        "icon": "🖥️",
        "subcategories": [
            ("Hardware", [
                ("hardware", "🖥️ Hardware & Modelli",
                 "Rilevamento GPU/memoria: strategia auto-suggerita per Worker e modelli",
                 "Hardware", "#0891b2"),
                ("fan_control", "🌀 Ventole",
                 "Controllo ventole notebook HP via nbfc + pkexec (MAX/AUTO/OFF) — "
                 "prerequisito dei run LLM (limite termico 60°C)",
                 "Fan", "#0ea5e9"),
            ]),
        ],
    },
]


def build_plancia_categories(open_panel_callback):
    """Costruisce la Plancia di controllo a schede.

    Una scheda per categoria (Operatività, Sviluppo, ...). Dentro ogni
    scheda i pannelli sono righe compatte raggruppate per sottocategoria:
    niente griglie di tile e niente scrolling verticale per raggiungere i
    pannelli in basso. Le righe restano ``PlanciaCard`` cliccabili.

    Ritorna:
        (tabs, cards, card_categories)
        - tabs: QTabWidget con una scheda per categoria
        - cards: dict panel_key -> PlanciaCard (riga)
        - card_categories: dict panel_key -> category_key
    """
    from GUI.control_center import PlanciaCard

    tabs = QTabWidget()
    tabs.setObjectName("plancia_tabs")
    tabs.setDocumentMode(True)
    tabs.setUsesScrollButtons(True)
    tabs.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    cards = {}
    card_categories = {}
    card_tab_indices = {}

    for tab_index, cat in enumerate(PLANCIA_CATEGORIES):
        page = QWidget()
        page_lay = QVBoxLayout(page)
        page_lay.setContentsMargins(12, 10, 12, 10)
        page_lay.setSpacing(6)

        for sub_title, items in cat["subcategories"]:
            sub_lbl = QLabel(sub_title.upper())
            sub_lbl.setStyleSheet(
                "font-size:10px; font-weight:bold; letter-spacing:1px; "
                "padding:6px 2px 0 2px; color:#64748b;"
            )
            page_lay.addWidget(sub_lbl)

            grid = QGridLayout()
            grid.setSpacing(6)
            for i, (key, title, subtitle, badge, color) in enumerate(items):
                row = PlanciaCard(
                    title, subtitle, badge=badge, badge_color=color, row=True,
                )
                row.clicked.connect(lambda k=key: open_panel_callback(k))
                cards[key] = row
                card_categories[key] = cat["key"]
                card_tab_indices[key] = tab_index
                # Allineamento esplicito: con la card a sizePolicy
                # Maximum (al contenuto) la cella resta larga e senza
                # allineamento Qt la centrava invece di affibbiarla a
                # sinistra.
                grid.addWidget(row, i // 2, i % 2,
                               Qt.AlignmentFlag.AlignLeft
                               | Qt.AlignmentFlag.AlignTop)
            page_lay.addLayout(grid)

        page_lay.addStretch(1)

        # Mai sforo dell'area di disegno: ogni scheda vive in una
        # QScrollArea (widgetResizable) con scrollbar AsNeeded — se le
        # card superano la finestra, la scroll compara invece di tagliare
        # il contenuto in modo irrecuperabile.
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(page)

        short_title = cat["title"].split(" & ")[0]
        tabs.addTab(scroll, f"{cat['icon']} {short_title}")
        tabs.setTabToolTip(tab_index, cat["title"])

    # Metadati usati dal filtro globale per nascondere le schede vuote.
    tabs._category_keys = [cat["key"] for cat in PLANCIA_CATEGORIES]
    tabs._card_tab_indices = card_tab_indices
    return tabs, cards, card_categories

__all__ = [
    "wrap_in_panel_page",
    "build_actors_page",
    "build_cicd_page",
    "build_clean_code_page",
    "build_config_page",
    "build_skills_page",
    "build_plugins_page",
    "build_scheduler_page",
    "build_plancia_categories",
    "PLANCIA_CATEGORIES",
]

