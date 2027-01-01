"""
GUI/chat_panel.py — Pannello Chat per testare i modelli (trasparente e veloce).

Sorgenti:
- **Ollama** (locale/cloud): stessi nomi decorati del pannello Modelli
  (📌 locale / 🌍 cloud / ⬇ scaricabile, tag 💻 coding, 🧠 ragionamento…).
- **Provider cloud gratuiti** (Groq / Google AI Studio / OpenRouter): API
  OpenAI-compatibile, solo per test manuali. La chiave si salva con 🔑 in
  ``state/cloud_api.json`` (0600, gitignored).
"""

import json
import re
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer, QThread, pyqtSignal, QPointF
from PyQt6.QtGui import QPainter, QColor, QTextCursor, QTextTable
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMenu, QPlainTextEdit, QPushButton,
    QTextBrowser, QVBoxLayout, QWidget, QSplitter, QFrame,
)

from CORE import auto_skill
from CORE import auto_tool
from CORE import chat_context as chat_ctx
from CORE import cloud_client as cc
from GUI.panel_kit import make_button
from GUI.stt_worker import TranscribeWorker as _TranscribeWorker

SOURCE_OLLAMA = "ollama"
COPY_FEEDBACK_MS = 5000


def _list_ollama_models() -> list[str]:
    """Restituisce i modelli installati via 'ollama list'."""
    try:
        r = subprocess.run(
            ["ollama", "list"], capture_output=True, text=True, timeout=5)
        if r.returncode != 0:
            return []
        models = []
        for line in r.stdout.splitlines()[1:]:
            parts = line.split()
            if parts:
                models.append(parts[0])
        return models
    except Exception:
        return []


def _model_tooltip(name: str) -> str:
    """Tooltip con collocazione, capacità, VRAM e uso del modello."""
    try:
        from CORE import model_knowledge as _mk
        entry = _mk.entry_for(name)
        if not entry:
            icon = "🌍" if _mk.is_cloud_name(name) else "📌"
            where = "cloud" if icon == "🌍" else "locale"
            return f"{icon} {where} · fuori catalogo"
        parts = [
            f"{_mk.place_icon(entry)} "
            f"{'cloud' if entry.get('vram_ok') == 'Cloud' else 'locale'}",
        ]
        tag = _mk.tag_for(entry)
        if tag:
            parts.append(tag)
        vram = entry.get("vram_ok")
        if vram == "Cloud":
            parts.append("☁ cloud (API)")
        elif vram is True:
            parts.append("✅ entro 4GB")
        if entry.get("utilizzo"):
            parts.append(f"uso: {entry['utilizzo']}")
        return " · ".join(parts)
    except Exception:
        return name


def _source_choices() -> list[tuple[str, str]]:
    out = [("🖥️ Ollama (locale/cloud)", SOURCE_OLLAMA)]
    for key, info in cc.PROVIDERS.items():
        out.append((f"{info['icon']} {info['label']} (gratis)", key))
    return out


class ChatBubbleBrowser(QTextBrowser):
    """QTextBrowser che disegna bolle arrotondate (Qt rich text non supporta border-radius)."""
    ROLE_USER = 1
    ROLE_AI = 2

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setOpenExternalLinks(False)
        self.setOpenLinks(False)
        self._bubble_roles = {}  # frame start position -> role
        # Le tabelle Qt con align="right" usano il bordo del documento:
        # senza margine documento le bolle restano simmetriche a 4px dal bordo.
        self.document().setDocumentMargin(0)

    def mark_blocks_from(self, start_pos: int, role: str):
        state = self.ROLE_USER if role == "user" else self.ROLE_AI
        doc = self.document()
        block = doc.findBlock(start_pos)
        if not block.isValid():
            block = doc.lastBlock()
        # registra ruolo per frame/table in questa zona
        self._bubble_roles[start_pos] = role
        while block.isValid():
            block.setUserState(state)
            block = block.next()
        self.viewport().update()

    def _role_for_frame(self, frame):
        # trova ruolo dal blocco interno o posizione più vicina
        b = frame.begin()
        while not b.atEnd():
            bl = b.currentBlock()
            if bl.isValid():
                st = bl.userState()
                if st == self.ROLE_USER:
                    return "user"
                if st == self.ROLE_AI:
                    return "ai"
            b += 1
        # fallback: nearest recorded start pos
        pos = frame.firstPosition()
        best = None
        for p, r in self._bubble_roles.items():
            if p <= pos + 2 and (best is None or p > best[0]):
                best = (p, r)
        return best[1] if best else "ai"

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        layout = self.document().documentLayout()
        offset = QPointF(0, -float(self.verticalScrollBar().value()))
        root = self.document().rootFrame()

        # disegna bordi/fill bolle sopra sfondo ma con alpha per non coprire testo
        child = root.begin()
        while not child.atEnd():
            frame = child.currentFrame()
            child += 1
            if frame is None or frame == root:
                continue
            rect = layout.frameBoundingRect(frame).translated(offset)
            if isinstance(frame, QTextTable):
                # Qt riporta frameBoundingRect con offset cellPadding (x/y)
                # mentre il rendering reale della tabella parte da (0,0).
                pad = float(frame.format().cellPadding())
                rect = rect.translated(-pad, -pad)
            if not rect.isValid() or rect.width() <= 0 or rect.height() <= 0:
                continue
            role = self._role_for_frame(frame)
            rect = rect.adjusted(4, 2, -4, -2)
            if role == "user":
                bg = QColor(59, 130, 246, 30)
                border = QColor(96, 150, 240, 180)
            else:
                bg = QColor(34, 197, 94, 28)
                border = QColor(94, 217, 144, 180)
            painter.setPen(border)
            painter.setBrush(bg)
            painter.drawRoundedRect(rect, 16, 16)

        painter.end()


class _ChatWorker(QThread):
    """Thread per la chiamata Ollama (non blocca la GUI)."""
    finished = pyqtSignal(str, float)
    error = pyqtSignal(str)

    def __init__(self, model: str, prompt: str, system: str = ""):
        super().__init__()
        self.model = model
        self.prompt = prompt
        self.system = system

    def run(self):
        t0 = time.time()
        try:
            messages = []
            if self.system:
                messages.append({"role": "system", "content": self.system})
            messages.append({"role": "user", "content": self.prompt})
            payload = {
                "model": self.model,
                "messages": messages,
                "stream": False,
            }
            data = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(
                "http://localhost:11434/api/chat",
                data=data,
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=120) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            content = body.get("message", {}).get("content", "").strip()
            self.finished.emit(content, time.time() - t0)
        except urllib.error.HTTPError as e:
            self.error.emit(_http_error_text(e))
        except Exception as e:
            self.error.emit(str(e))


class _CloudChatWorker(QThread):
    """Thread per la chiamata a un provider cloud gratuito."""
    finished = pyqtSignal(str, float)
    error = pyqtSignal(str)

    def __init__(self, provider: str, model: str, prompt: str,
                 system: str = ""):
        super().__init__()
        self.provider = provider
        self.model = model
        self.prompt = prompt
        self.system = system

    def run(self):
        try:
            messages = []
            if self.system:
                messages.append({"role": "system", "content": self.system})
            messages.append({"role": "user", "content": self.prompt})
            res = cc.chat(self.provider, self.model, messages)
            self.finished.emit(res["content"], res["elapsed"])
        except Exception as e:
            self.error.emit(str(e))


class _ModelsWorker(QThread):
    """Carica in background l'elenco modelli di un provider cloud."""
    done = pyqtSignal(str, list)
    failed = pyqtSignal(str, str)

    def __init__(self, provider: str):
        super().__init__()
        self.provider = provider

    def run(self):
        try:
            self.done.emit(self.provider, cc.list_models(self.provider))
        except Exception as e:
            self.failed.emit(self.provider, str(e))


def _http_error_text(e: urllib.error.HTTPError) -> str:
    """Estrae il messaggio 'error' dal body JSON di Ollama."""
    try:
        raw = e.read().decode("utf-8", "replace")
        detail = json.loads(raw).get("error", raw)
    except Exception:
        detail = str(e)
    return f"HTTP {e.code}: {detail}"


class ChatPanel(QWidget):
    """Pannello Chat: testa modelli Ollama o provider cloud gratuiti."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("chat_panel")
        self._worker = None
        self._models_worker = None
        self.setAcceptDrops(True)
        self._build_ui()

    def _build_ui(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(6)
        split = QSplitter()
        split.setChildrenCollapsible(False)

        left = QFrame()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(4, 4, 4, 4)
        left_layout.setSpacing(6)
        header = QHBoxLayout()
        title = QLabel("Cronologia chat")
        title.setStyleSheet("font-weight:700;")
        header.addWidget(title)
        header.addStretch()
        self.new_chat_btn = QPushButton("Nuova")
        self.new_chat_btn.setToolTip("Apri una nuova chat")
        self.new_chat_btn.clicked.connect(self._new_chat)
        header.addWidget(self.new_chat_btn)
        left_layout.addLayout(header)
        self.history_list = QListWidget()
        self.history_list.itemClicked.connect(self._load_selected_history)
        self.history_list.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu)
        self.history_list.customContextMenuRequested.connect(
            self._show_history_context_menu)
        self.history_list.setToolTip(
            "Clic destro su una chat per eliminarla")
        left_layout.addWidget(self.history_list, 1)

        right = QFrame()
        outer = QVBoxLayout(right)
        outer.setContentsMargins(4, 4, 4, 4)
        outer.setSpacing(8)
        self._build_source_row(outer)
        self._build_model_row(outer)
        self.model_info = QLabel("")
        self.model_info.setObjectName("chat_model_info")
        self.model_info.setWordWrap(True)
        self.model_info.setVisible(False)
        outer.addWidget(self.model_info)
        self._build_context_section(outer)
        self._build_chat_area(outer)

        split.addWidget(left)
        split.addWidget(right)
        split.setSizes([220, 900])
        root.addWidget(split)

        self._chat_session_id = ""
        self._bubble_actions_align = self._load_bubble_actions_align()
        self._send_indicator = self._load_send_indicator()
        self._send_anim_timer = QTimer(self)
        self._send_anim_timer.timeout.connect(self._tick_send_animation)
        self._send_anim_tick = 0
        self._reload_models()
        self._refresh_history_list()

    def _build_source_row(self, outer):
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(QLabel("Sorgente:"))
        self.source_combo = QComboBox()
        for label, key in _source_choices():
            self.source_combo.addItem(label, key)
        self.source_combo.currentIndexChanged.connect(self._on_source_changed)
        row.addWidget(self.source_combo, stretch=1)
        self.key_btn = QPushButton("🔑 API")
        self.key_btn.setToolTip("Serve solo per provider cloud (non per Ollama locale)")
        self.key_btn.clicked.connect(self._set_key)
        self.key_btn.setVisible(False)  # nascosto per Ollama (default)
        row.addWidget(self.key_btn)
        row.addWidget(QLabel("Modello:"))
        self.model_combo = QComboBox()
        self.model_combo.currentIndexChanged.connect(self._update_model_info)
        row.addWidget(self.model_combo, stretch=2)
        self.refresh_btn = make_button(
            "🔄 Ricarica",
            tooltip="Forza il rilevamento dei modelli (es. nuovi modelli Ollama) senza riavviare",
            callback=self._reload_models)
        row.addWidget(self.refresh_btn)
        outer.addLayout(row)

    def _build_model_row(self, outer):
        row = QHBoxLayout()
        row.setSpacing(8)
        self.context_toggle_btn = QPushButton("🧰")
        self.context_toggle_btn.setCheckable(True)
        self.context_toggle_btn.setChecked(False)
        self.context_toggle_btn.setToolTip("Mostra/nascondi Tools e Skill")
        row.addWidget(self.context_toggle_btn)
        self.clear_btn = QPushButton("🧹 Pulisci")
        self.clear_btn.clicked.connect(self._clear)
        row.addWidget(self.clear_btn)
        self.export_btn = QPushButton("💾 Export")
        self.export_btn.setToolTip("Esporta cronologia chat (MD/JSON)")
        self.export_btn.clicked.connect(self._export_history)
        row.addWidget(self.export_btn)
        self.rag_test_btn = QPushButton("🔎 RAG test")
        self.rag_test_btn.setToolTip("Testa ricerca RAG (query/score/chunk)")
        self.rag_test_btn.clicked.connect(self._rag_test)
        row.addWidget(self.rag_test_btn)
        self.system_prompt_toggle_btn = QPushButton("📝 System prompt")
        self.system_prompt_toggle_btn.setCheckable(True)
        self.system_prompt_toggle_btn.setChecked(False)
        self.system_prompt_toggle_btn.setToolTip(
            "Mostra/nascondi il system prompt effettivo del caso Chat")
        row.addWidget(self.system_prompt_toggle_btn)
        row.addStretch()
        outer.addLayout(row)

    def _build_context_section(self, outer):
        # pulsante unico compatto (apri solo quando serve)
        if not hasattr(self, "context_toggle_btn"):
            self.context_toggle_btn = QPushButton("🧰")
            self.context_toggle_btn.setCheckable(True)
            self.context_toggle_btn.setChecked(False)
            self.context_toggle_btn.setToolTip("Mostra/nascondi Tools e Skill")
        try:
            self.context_toggle_btn.toggled.disconnect()
        except Exception:
            pass
        self.context_toggle_btn.clicked.connect(self._toggle_context_section)

        self.context_section = QWidget()
        lay = QVBoxLayout(self.context_section)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        top = QHBoxLayout()
        self.auto_skill_cb = QCheckBox("🧠 Auto-skill")
        self.auto_skill_cb.setToolTip("Aggiunge skill pertinenti al prompt (max 4).")
        self.auto_skill_cb.setChecked(chat_ctx.load_auto_skill())
        self.auto_skill_cb.toggled.connect(self._on_auto_toggled)
        top.addWidget(self.auto_skill_cb)
        self.auto_tool_cb = QCheckBox("🛠️ Auto-tool")
        self.auto_tool_cb.setToolTip("Aggiunge tool pertinenti al prompt (max 4).")
        self.auto_tool_cb.setChecked(chat_ctx.load_auto_tool())
        self.auto_tool_cb.toggled.connect(self._on_auto_toggled)
        top.addWidget(self.auto_tool_cb)
        top.addStretch()
        top.addWidget(QLabel("Pulsanti bolla:"))
        self.bubble_actions_combo = QComboBox()
        self.bubble_actions_combo.addItem("Basso a destra", "right")
        self.bubble_actions_combo.addItem("Basso a sinistra", "left")
        ix = self.bubble_actions_combo.findData(getattr(self, "_bubble_actions_align", "right"))
        if ix >= 0:
            self.bubble_actions_combo.setCurrentIndex(ix)
        self.bubble_actions_combo.currentIndexChanged.connect(
            lambda _i: self._save_bubble_actions_align(str(self.bubble_actions_combo.currentData())))
        top.addWidget(self.bubble_actions_combo)
        top.addWidget(QLabel("Invio:"))
        self.send_indicator_combo = QComboBox()
        self.send_indicator_combo.addItem("⏳ Clessidra", "hourglass")
        self.send_indicator_combo.addItem("🤔 Pensa", "thinking")
        ix2 = self.send_indicator_combo.findData(getattr(self, "_send_indicator", "hourglass"))
        if ix2 >= 0:
            self.send_indicator_combo.setCurrentIndex(ix2)
        self.send_indicator_combo.currentIndexChanged.connect(
            lambda _i: self._save_send_indicator(str(self.send_indicator_combo.currentData())))
        top.addWidget(self.send_indicator_combo)
        lay.addLayout(top)

        self.auto_preview = QLabel("")
        self.auto_preview.setObjectName("chat_auto_preview")
        self.auto_preview.setWordWrap(True)
        lay.addWidget(self.auto_preview)
        self.tool_preview = QLabel("")
        self.tool_preview.setObjectName("chat_tool_preview")
        self.tool_preview.setWordWrap(True)
        lay.addWidget(self.tool_preview)

        cols = QHBoxLayout()
        cols.setSpacing(12)
        cols.addWidget(self._build_picker("Tools", "tools"))
        cols.addWidget(self._build_picker("Skill", "skills"))
        lay.addLayout(cols)

        self.context_section.setVisible(False)
        outer.addWidget(self.context_section)
        self._fill_context_lists()
        self._update_auto_previews()

    def _toggle_context_section(self, checked: bool):
        if hasattr(self, "context_section"):
            self.context_section.setVisible(bool(checked))

    def _build_picker(self, title, kind):
        wrap = QWidget()
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        head = QHBoxLayout()
        head.addWidget(QLabel(title))
        head.addStretch()
        for label, state in (("Tutti", True), ("Nessuno", False)):
            btn = QPushButton(label)
            btn.setFixedHeight(24)
            btn.clicked.connect(
                lambda _=False, k=kind, s=state: self._set_all(k, s))
            head.addWidget(btn)
        lay.addLayout(head)
        widget = QListWidget()
        widget.setMaximumHeight(150)
        widget.itemChanged.connect(self._on_context_changed)
        lay.addWidget(widget)
        setattr(self, f"_{kind}_list", widget)
        return wrap

    def _fill_context_lists(self):
        tools, skills = chat_ctx.load_selection()
        self._fill_list(self._tools_list, chat_ctx.list_tool_names(), tools)
        skill_entries = chat_ctx.list_skills()
        self._fill_list(self._skills_list,
                        [s["name"] for s in skill_entries], skills,
                        {s["name"]: s["description"] for s in skill_entries})
        self._refresh_context_title()

    def _fill_list(self, widget, names, checked, tooltips=None):
        widget.blockSignals(True)
        widget.clear()
        for name in names:
            item = QListWidgetItem(name)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            state = (Qt.CheckState.Checked if name in checked
                     else Qt.CheckState.Unchecked)
            item.setCheckState(state)
            if tooltips and tooltips.get(name):
                item.setToolTip(tooltips[name])
            widget.addItem(item)
        widget.blockSignals(False)

    def _checked(self, widget) -> list[str]:
        return [widget.item(i).text() for i in range(widget.count())
                if widget.item(i).checkState() == Qt.CheckState.Checked]

    def _selected_tools(self) -> list[str]:
        return self._checked(self._tools_list)

    def _selected_skills(self) -> list[str]:
        return self._checked(self._skills_list)

    def _set_all(self, kind: str, checked: bool) -> None:
        widget = self._tools_list if kind == "tools" else self._skills_list
        widget.blockSignals(True)
        state = (Qt.CheckState.Checked if checked
                 else Qt.CheckState.Unchecked)
        for i in range(widget.count()):
            widget.item(i).setCheckState(state)
        widget.blockSignals(False)
        self._on_context_changed()

    def _on_context_changed(self) -> None:
        chat_ctx.save_selection(
            self._selected_tools(), self._selected_skills(),
            auto_skill=self.auto_skill_cb.isChecked(),
            auto_tool=self.auto_tool_cb.isChecked())
        self._refresh_context_title()
        self._update_system_prompt_preview()

    def _on_auto_toggled(self, checked: bool) -> None:
        self._on_context_changed()
        self._update_auto_previews()

    def _update_auto_previews(self) -> None:
        """Anteprime live di skill/tool rilevati mentre si scrive il prompt."""
        if not hasattr(self, "tool_preview") or not hasattr(self, "input_field"):
            return
        text = self.input_field.text().strip()
        self._fill_auto_preview(
            self.auto_preview, self.auto_skill_cb.isChecked(),
            auto_skill.detect(text) if text else [],
            "skill", "🧠", bool(text))
        self._fill_auto_preview(
            self.tool_preview, self.auto_tool_cb.isChecked(),
            auto_tool.detect(text) if text else [],
            "tool", "🛠️", bool(text))
        self._update_system_prompt_preview()

    @staticmethod
    def _fill_auto_preview(label, enabled: bool, matches: list[dict],
                           kind: str, icon: str, typed: bool) -> None:
        if not enabled:
            label.setText("")
        elif not typed:
            label.setText(
                f"{icon} Auto-{kind} attivo: scrivi un prompt per vedere "
                f"i {kind} rilevati.")
        elif not matches:
            label.setText(
                f"{icon} Auto-{kind}: nessuna corrispondenza per questo "
                "prompt.")
        else:
            names = ", ".join(m["name"] for m in matches)
            words = sorted({w for m in matches for w in m["keywords"]})[:6]
            label.setText(
                f"{icon} Rilevati: {names}  ·  parole: {', '.join(words)}")

    def _refresh_context_title(self) -> None:
        nt, tt = len(self._selected_tools()), self._tools_list.count()
        ns, ts = len(self._selected_skills()), self._skills_list.count()
        txt = f"🧰 Tools/Skill ({nt}/{tt}·{ns}/{ts})"
        if hasattr(self, "context_toggle_btn"):
            self.context_toggle_btn.setText(txt)

    def _chat_context_lists(self, prompt_text: str):
        """Tool/skill selezionati + eventuali auto-rilevati per il prompt."""
        tools = list(self._selected_tools())
        skills = list(self._selected_skills())
        auto_tools = []
        auto_skills = []
        if self.auto_skill_cb.isChecked():
            auto_skills = [n for n in auto_skill.detect_names(prompt_text)
                           if n not in skills]
            skills.extend(auto_skills)
        if self.auto_tool_cb.isChecked():
            auto_tools = [n for n in auto_tool.detect_names(prompt_text)
                          if n not in tools]
            tools.extend(auto_tools)
        return tools, skills, auto_tools, auto_skills

    def _system_prompt_for(self, prompt_text: str = "") -> str:
        """System prompt effettivo del caso Chat (base + custom + contesto)."""
        tools, skills, _at, _as = self._chat_context_lists(prompt_text)
        custom = (self.system_input.text().strip()
                  if hasattr(self, "system_input") else "")
        provider = "ollama" if self.provider_combo.currentText() == SOURCE_OLLAMA else self.provider_combo.currentText().lower()
        model = self.model_combo.currentText().strip()
        return chat_ctx.compose_system_prompt(custom, tools, skills, provider=provider, model=model)

    def _update_system_prompt_preview(self) -> None:
        if not hasattr(self, "system_prompt_preview"):
            return
        text = ""
        if hasattr(self, "input_field"):
            text = self.input_field.text().strip()
        try:
            self.system_prompt_preview.setPlainText(
                self._system_prompt_for(text))
        except Exception:
            pass

    def _toggle_system_prompt_section(self, checked: bool) -> None:
        if hasattr(self, "system_prompt_section"):
            self.system_prompt_section.setVisible(bool(checked))
            if checked:
                self._update_system_prompt_preview()

    def _build_chat_area(self, outer):
        if not hasattr(self, "system_prompt_toggle_btn"):
            self.system_prompt_toggle_btn = QPushButton("📝 System prompt")
            self.system_prompt_toggle_btn.setCheckable(True)
            self.system_prompt_toggle_btn.setChecked(False)
            self.system_prompt_toggle_btn.setToolTip(
                "Mostra/nascondi il system prompt effettivo del caso Chat")
        self.system_prompt_toggle_btn.clicked.connect(
            self._toggle_system_prompt_section)

        self.system_prompt_section = QWidget()
        sp_lay = QVBoxLayout(self.system_prompt_section)
        sp_lay.setContentsMargins(0, 0, 0, 0)
        sp_lay.setSpacing(4)
        custom_row = QHBoxLayout()
        custom_row.addWidget(QLabel("Personalizzato:"))
        self.system_input = QLineEdit()
        self.system_input.setPlaceholderText(
            "Aggiunta al system prompt (opzionale)")
        self.system_input.textChanged.connect(
            lambda _t: self._update_system_prompt_preview())
        custom_row.addWidget(self.system_input, 1)
        sp_lay.addLayout(custom_row)
        sp_lay.addWidget(QLabel("System prompt effettivo (caso Chat):"))
        self.system_prompt_preview = QPlainTextEdit()
        self.system_prompt_preview.setObjectName("chat_system_prompt_preview")
        self.system_prompt_preview.setReadOnly(True)
        self.system_prompt_preview.setMaximumHeight(150)
        sp_lay.addWidget(self.system_prompt_preview)
        self.system_prompt_section.setVisible(False)
        outer.addWidget(self.system_prompt_section)

        self.output = ChatBubbleBrowser()
        self.output.setOpenExternalLinks(False)
        self.output.setOpenLinks(False)
        self.output.anchorClicked.connect(self._on_chat_anchor)
        self.output.setPlaceholderText("La conversazione apparirà qui...")
        self.output.setStyleSheet(
            "QTextBrowser{background:palette(base);color:palette(text);"
            "border:1px solid palette(mid);border-radius:12px;padding:8px;}"
        )
        outer.addWidget(self.output, stretch=1)
        self._attachments = []
        self._last_prompt = ""
        self._last_response = ""
        self._history = []
        self._chat_cards = {}
        self._chat_card_seq = 0
        self._copied_cards = set()
        self._copy_timers = {}
        self._tts_state = "idle"
        self._tts_card_id = ""
        self._tts_role = ""
        self._tts_backend = ""
        self._tts_text = ""
        self._tts_proc = None
        self._tts = None
        self._tts_qt_went_active = False
        self._tts_qt_pause_pending = False
        self._tts_qt_pause_sent = False
        self._tts_qt_resume_pending = False
        self._tts_monitor = QTimer(self)
        self._tts_monitor.setInterval(250)
        self._tts_monitor.timeout.connect(self._poll_tts)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.input_field = QLineEdit()
        self.input_field.setPlaceholderText("💬 Scrivi un messaggio alla chat...")
        self.input_field.setToolTip(
            "Scrivi un messaggio per la chat (Enter per inviare). "
            "Comandi rapidi zero-token: 2+2, /ts, /uuid, /hash, /json...")
        self.input_field.returnPressed.connect(self._send)
        self.input_field.textChanged.connect(self._update_auto_previews)
        row.addWidget(self.input_field, stretch=1)
        self.record_btn = QPushButton("🎙️ Registra")
        self.record_btn.setToolTip("Registra audio (dettatura/nota vocale)")
        self.record_btn.clicked.connect(self._toggle_record)
        row.addWidget(self.record_btn)
        self.attach_btn = QPushButton("📎 Allega file")
        self.attach_btn.setToolTip("Allega file e invialo al RAG (immagine/video/audio/documento/blob/txt...)")
        self.attach_btn.clicked.connect(self._attach_file)
        row.addWidget(self.attach_btn)
        self.send_btn = QPushButton("📤 Invia")
        self.send_btn.setObjectName("primary_btn")
        self.send_btn.clicked.connect(self._send)
        row.addWidget(self.send_btn)
        self.stop_btn = QPushButton("⏹ Stop")
        self.stop_btn.setToolTip("Ferma generazione in corso")
        self.stop_btn.clicked.connect(self._stop_generation)
        self.stop_btn.setEnabled(False)
        row.addWidget(self.stop_btn)
        outer.addLayout(row)
        self._attachments_label = QLabel("")
        self._attachments_label.setStyleSheet("color: #64748b; font-size: 11px;")
        self._attachments_label.setWordWrap(True)
        outer.addWidget(self._attachments_label)
        self._audio_file = None
        self._recorder = None
        self._recording = False
        self._update_auto_previews()
        self._update_system_prompt_preview()

    def _update_attachments_label(self):
        if not self._attachments:
            self._attachments_label.setText("")
            return
        names = [Path(p).name for p in self._attachments]
        self._attachments_label.setText("Allegati: " + ", ".join(names))

    def _attach_file(self):
        from PyQt6.QtWidgets import QFileDialog
        files, _ = QFileDialog.getOpenFileNames(
            self, "Allega file (invia al RAG)",
            "",
            "Tutti i file (*);;Immagini (*.png *.jpg *.jpeg *.gif *.webp *.bmp);;"
            "Video (*.mp4 *.mkv *.avi *.mov);;Audio (*.mp3 *.wav *.ogg *.m4a);;"
            "Documenti (*.pdf *.md *.txt *.docx *.odt *.csv *.json *.xml)")
        if not files:
            return
        self._attach_paths(files)

    def _attach_paths(self, files):
        ok = []
        errs = []
        for f in files:
            try:
                from CORE.rag_store import ingest
                meta = ingest(f)
                ok.append(meta.name)
                if f not in self._attachments:
                    self._attachments.append(f)
            except Exception as e:
                errs.append(f"{Path(f).name}: {e}")
        if ok:
            self.output.append("📚 Ingest RAG: " + ", ".join(ok))
        if errs:
            self.output.append("⚠️ RAG ingest errori: " + " | ".join(errs))
        self._update_attachments_label()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            files = []
            for u in event.mimeData().urls():
                p = u.toLocalFile()
                if p:
                    files.append(p)
            if files:
                self._attach_paths(files)
                event.acceptProposedAction()
                return
        super().dropEvent(event)

    def _toggle_record(self):
        if self._recording:
            self._stop_record()
            return
        self._start_record()

    def _start_record(self):
        try:
            from PyQt6.QtMultimedia import QAudioInput, QMediaCaptureSession, QMediaRecorder
            from PyQt6.QtCore import QUrl
        except Exception as e:
            self.output.append(f"\n⚠️ Registrazione non disponibile: {e}")
            return
        try:
            out = Path(__file__).resolve().parent.parent / "data" / "state" / "chat_recording.m4a"
            out.parent.mkdir(parents=True, exist_ok=True)
            self._audio_file = str(out)
            self._session = QMediaCaptureSession()
            self._audio_input = QAudioInput()
            self._session.setAudioInput(self._audio_input)
            self._recorder = QMediaRecorder()
            self._session.setRecorder(self._recorder)
            self._recorder.setOutputLocation(QUrl.fromLocalFile(self._audio_file))
            self._recorder.record()
            self._recording = True
            self.record_btn.setText("⏹️ Stop")
            self._attachments_label.setText((self._attachments_label.text() + " | " if self._attachments_label.text() else "") + "Registrazione in corso…")
        except Exception as e:
            self.output.append(f"\n⚠️ Errore registrazione: {e}")
            self._recording = False

    def _transcribe_audio(self, path: str):
        w = _TranscribeWorker(path)
        w.done.connect(self._on_transcribed)
        w.error.connect(self._on_transcribe_error)
        self._transcribe_worker = w
        w.start()

    def _on_transcribed(self, text: str):
        txt = (text or "").strip()
        if not txt:
            self._append_status("⚠️ Trascrizione vuota.")
            return
        if hasattr(self, "input_field"):
            self.input_field.setText(txt)
            self.input_field.setFocus()
        self._append_status("✅ Trascrizione pronta (inserita nel campo testo).")

    def _on_transcribe_error(self, err: str):
        self._append_status(f"⚠️ Trascrizione fallita: {err}")

    def _stop_record(self):
        try:
            if self._recorder is not None:
                self._recorder.stop()
            if self._audio_file and self._audio_file not in self._attachments:
                self._attachments.append(self._audio_file)
            if self._audio_file:
                try:
                    from CORE.rag_store import ingest
                    ingest(self._audio_file)
                except Exception:
                    pass
                self._append_status("🎙️ Registrazione salvata, trascrizione in corso...")
                self._transcribe_audio(self._audio_file)
        except Exception as e:
            self.output.append(f"\n⚠️ Stop registrazione: {e}")
        self._recording = False
        self.record_btn.setText("🎙️ Registra")
        self._update_attachments_label()

    def _attachments_prompt(self) -> str:
        if not self._attachments:
            return ""
        lines = ["\n\n[ALLEGATI]"]
        for p in self._attachments:
            path = Path(p)
            ext = path.suffix.lower()
            size = path.stat().st_size if path.exists() else 0
            lines.append(f"- {path.name} ({ext or 'blob'}, {size} bytes) path={path}")
            if ext in {".txt", ".md", ".json", ".csv", ".py", ".toml", ".yaml", ".yml", ".html", ".xml"}:
                try:
                    content = path.read_text(encoding="utf-8", errors="replace")[:4000]
                    lines.append("```")
                    lines.append(content)
                    lines.append("```")
                except Exception:
                    pass
        return "\n".join(lines)

    # ── sorgente / modelli ───────────────────────────────────────────

    def _provider(self) -> str:
        return self.source_combo.currentData() or SOURCE_OLLAMA

    def _on_source_changed(self, _index: int) -> None:
        is_ollama = self._provider() == SOURCE_OLLAMA
        self.key_btn.setVisible(not is_ollama)
        self.key_btn.setEnabled(not is_ollama)
        self._reload_models()

    def _reload_models(self) -> None:
        """Ricarica il combo modelli per la sorgente selezionata."""
        provider = self._provider()
        is_ollama = provider == SOURCE_OLLAMA
        self.key_btn.setVisible(not is_ollama)
        self.key_btn.setEnabled(not is_ollama)
        self.model_combo.blockSignals(True)
        self.model_combo.clear()
        self.model_combo.blockSignals(False)
        if provider == SOURCE_OLLAMA:
            self._fill_ollama_models()
        elif not cc.has_api_key(provider):
            info = cc.provider_info(provider)
            self.model_combo.addItem(
                f"(serve chiave — premi 🔑 Incolla chiave API · {info['signup']})", "")
        else:
            self.model_combo.addItem("⏳ carico modelli...", "")
            worker = _ModelsWorker(provider)
            worker.done.connect(self._on_models_loaded)
            worker.failed.connect(self._on_models_failed)
            self._models_worker = worker
            worker.start()
        self._update_model_info()

    def _fill_ollama_models(self) -> None:
        try:
            from GUI.actors_panel import OLLAMA_MODELS, sorted_model_choices
        except Exception:
            models = _list_ollama_models()
            for name in models:
                self.model_combo.addItem(name, name)
            if models:
                self.model_info.setText("")
            return
        models = _list_ollama_models() or OLLAMA_MODELS
        for label, name in sorted_model_choices(models):
            self.model_combo.addItem(label, name)
            idx = self.model_combo.count() - 1
            self.model_combo.setItemData(
                idx, _model_tooltip(name), Qt.ItemDataRole.ToolTipRole)
        if hasattr(self, "model_info") and self.model_info:
            self.model_info.setText("")

    def _on_models_loaded(self, provider: str, models: list) -> None:
        if provider != self._provider():
            return  # risposta di una sorgente precedente
        self.model_combo.clear()
        for name in models:
            self.model_combo.addItem(name, name)
            idx = self.model_combo.count() - 1
            self.model_combo.setItemData(
                idx, f"{name}\ntier gratuito", Qt.ItemDataRole.ToolTipRole)
        default = cc.pick_default_model(provider, models)
        if default:
            pos = self.model_combo.findData(default)
            if pos >= 0:
                self.model_combo.setCurrentIndex(pos)
        self._update_model_info()

    def _on_models_failed(self, provider: str, err: str) -> None:
        if provider != self._provider():
            return
        self.model_combo.clear()
        self.model_combo.addItem("(errore — vedi sotto)", "")
        self.model_info.setText(f"❌ {err}")

    def _update_model_info(self) -> None:
        provider = self._provider()
        name = self.model_combo.currentData()
        if not name:
            self.model_info.setText("")
            self.model_info.setVisible(False)
            return
        if provider == SOURCE_OLLAMA:
            self.model_info.setText("")
            self.model_info.setVisible(False)
            return
        info = cc.provider_info(provider)
        key_state = "chiave ok" if cc.has_api_key(provider) else "no chiave"
        self.model_info.setText(
            f"{info['icon']} {info['label']} · tier gratuito · "
            f"{key_state} · modello: {name}")

    def _set_key(self) -> None:
        provider = self._provider()
        if provider == SOURCE_OLLAMA:
            return
        info = cc.provider_info(provider)
        key, ok = QInputDialog.getText(
            self, f"Chiave API — {info['label']}",
            f"Incolla la chiave API (gratis da {info['signup']}):",
            QLineEdit.EchoMode.Password)
        if ok and key.strip():
            cc.save_api_key(provider, key.strip())
            self.output.append(
                f"🔑 Chiave salvata per {info['label']} "
                f"(state/cloud_api.json, 0600).")
            self._reload_models()

    # ── invio ────────────────────────────────────────────────────────

    def _tick_send_animation(self):
        self._send_anim_tick += 1
        if getattr(self, "_send_indicator", "hourglass") == "thinking":
            frames = ["🤔", "🧠", "💭", "🤔"]
            txt = frames[self._send_anim_tick % len(frames)] + " Sto pensando..."
        else:
            frames = ["⏳", "⌛"]
            txt = frames[self._send_anim_tick % len(frames)] + " Attendi..."
        self.send_btn.setText(txt)

    def _start_send_animation(self):
        self._send_anim_tick = 0
        self.send_btn.setEnabled(False)
        if hasattr(self, "stop_btn"):
            self.stop_btn.setEnabled(True)
        self._tick_send_animation()
        self._send_anim_timer.start(450)

    def _stop_send_animation(self):
        if hasattr(self, "_send_anim_timer"):
            self._send_anim_timer.stop()
        self.send_btn.setText("📤 Invia")
        self.send_btn.setEnabled(True)
        if hasattr(self, "stop_btn"):
            self.stop_btn.setEnabled(False)

    def _append_pending_bubble(self, model: str):
        meta = f"🤖 {model} · in corso..."
        start = self.output.document().characterCount()
        self._append_card("ai", "⏳ Generazione in corso...", meta=meta)
        end = self.output.document().characterCount()
        self._pending_bubble_range = (max(0, start - 1), end)

    def _remove_pending_bubble(self):
        rng = getattr(self, "_pending_bubble_range", None)
        if not rng:
            return
        try:
            c = QTextCursor(self.output.document())
            c.setPosition(max(0, rng[0]))
            c.setPosition(min(self.output.document().characterCount(), rng[1]), QTextCursor.MoveMode.KeepAnchor)
            c.removeSelectedText()
        except Exception:
            pass
        self._pending_bubble_range = None

    def _send(self):
        prompt = self.input_field.text().strip()
        if not prompt and not self._attachments:
            return
        if not prompt:
            prompt = "Analizza gli allegati." 
        prompt = prompt + self._attachments_prompt()
        provider = self._provider()
        model = self.model_combo.currentData()
        if not model:
            self.output.append("⚠️ Nessun modello disponibile.")
            return
        self.input_field.clear()
        self._last_prompt = prompt
        self._last_response = ""
        self._append_card("user", prompt, meta=f"Tu · {time.strftime('%H:%M')}")
        self._history.append({"role":"user","text":prompt,"ts":time.time(),"model":str(model)})

        direct = self._try_direct_answer(prompt)
        if direct is not None:
            self._last_response = direct
            self._append_card("ai", direct, meta="🧮 Diretto · 0 token · 0.00s")
            self._history.append({"role":"assistant","text":direct,"ts":time.time(),"model":"direct","elapsed_s":0})
            self._save_current_session()
            return

        chart = self._try_direct_chart(prompt)
        if chart is not None:
            self._last_response = chart["text"]
            img_html = self._chart_block_html(chart["block"])
            content = self._esc_html(chart["text"]) + ("<br><br>" + img_html if img_html else "")
            self._append_card_html("ai", content, meta="📈 Grafico diretto · 0 token · 0.00s",
                                   plain_text=chart["text"])
            self._history.append({"role":"assistant","text":chart["text"] + "\n" + chart["block"],"ts":time.time(),"model":"direct-chart","elapsed_s":0})
            self._save_current_session()
            return

        chart3d = self._try_direct_chart3d(prompt)
        if chart3d is not None:
            self._last_response = chart3d["text"]
            meta = "🧊 Grafico 3D · 0 token · 0.00s"
            extra = f"\n[3D interattivo: {chart3d.get('path','')}]" if chart3d.get('path') else ""
            self._append_card("ai", chart3d["text"] + extra, meta=meta)
            if chart3d.get("path"):
                self._open_chart3d(chart3d["path"])
            self._history.append({"role":"assistant","text":chart3d["text"],"ts":time.time(),"model":"direct-chart3d","elapsed_s":0})
            self._save_current_session()
            return

        self._start_send_animation()
        self._pending_model = str(model)
        self._append_pending_bubble(str(model))
        tools, skills, auto_tools, auto_skills = self._chat_context_lists(
            prompt)
        if auto_skills:
            self.output.append("🧠 Auto-skill: " + ", ".join(auto_skills))
        if auto_tools:
            self.output.append("🛠️ Auto-tool: " + ", ".join(auto_tools))
        context = chat_ctx.build_context(tools, skills)
        if context:
            self.output.append(
                f"🧰 Contesto: {len(tools)} tool · {len(skills)} skill")
        provider_name = "ollama" if provider == SOURCE_OLLAMA else str(provider).lower()
        system = chat_ctx.compose_system_prompt(
            self.system_input.text().strip(), tools, skills,
            provider=provider_name, model=model)
        if provider == SOURCE_OLLAMA:
            worker = _ChatWorker(model, prompt, system)
        else:
            worker = _CloudChatWorker(provider, model, prompt, system)
        worker.finished.connect(self._on_finished)
        self._attachments = []
        self._update_attachments_label()
        worker.error.connect(self._on_error)
        self._worker = worker
        worker.start()

    def _on_finished(self, response: str, elapsed: float):
        self._stop_send_animation()
        self._worker = None
        self._last_response = response
        model = str(self.model_combo.currentText() or self.model_combo.currentData() or getattr(self, "_pending_model", "") or "")
        meta = f"🤖 {model} · {elapsed:.2f}s"
        self._remove_pending_bubble()
        chart_html = self._chart_block_html(response)
        if chart_html:
            inner = self._esc_html(response).replace("\n", "<br>") + "<br>" + chart_html
            self._append_card_html("ai", inner, meta=meta, plain_text=response)
        else:
            self._append_card("ai", response, meta=meta)
        self._history.append({"role":"assistant","text":response,"ts":time.time(),"model":model,"elapsed_s":round(elapsed,3)})
        self._save_current_session()

    def _append_status(self, text: str, role: str = ""):
        safe = self._esc_html(text)
        # replace: rimuovi ultimo status inserito
        try:
            rng = getattr(self, "_last_status_range", None)
            if rng:
                c = QTextCursor(self.output.document())
                c.setPosition(rng[0])
                c.setPosition(rng[1], QTextCursor.MoveMode.KeepAnchor)
                c.removeSelectedText()
                self._last_status_range = None
        except Exception:
            self._last_status_range = None
        # prova a inserirlo dentro l'ultima bolla (o ultima bolla del ruolo cliccato)
        try:
            want = 1 if role == "user" else (2 if role == "ai" else None)
            doc = self.output.document()
            block = doc.lastBlock()
            target = None
            while block.isValid():
                st = block.userState()
                if st in (1, 2) and (want is None or st == want):
                    target = block
                    break
                block = block.previous()
            if target is not None:
                cursor = QTextCursor(target)
                cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock)
                start = cursor.position()
                cursor.insertHtml(f"<br><span style='color:#64748b;font-size:11px;'>{safe}</span>")
                end = cursor.position()
                self._last_status_range = (start, end)
                return
        except Exception:
            pass
        self.output.append(f'<div style="color:#64748b;margin:6px 0;">{safe}</div>')

    def _actions_html(self, role: str, card_id: str) -> str:
        base = (
            f'<a href="act:up:{role}:{card_id}">👍</a> · '
            f'<a href="act:down:{role}:{card_id}">👎</a> · '
        )
        active = (
            card_id
            and card_id == getattr(self, "_tts_card_id", "")
            and getattr(self, "_tts_state", "idle") in ("playing", "paused")
        )
        if active:
            toggle = "Riprendi" if self._tts_state == "paused" else "Pausa"
            read = (
                f'<a href="act:pause:{role}:{card_id}">{toggle}</a> · '
                f'<a href="act:stop:{role}:{card_id}">Stop</a>'
            )
        else:
            read = f'<a href="act:read:{role}:{card_id}">Leggi</a>'
        copied = card_id in getattr(self, "_copied_cards", set())
        copy_label = "Copiato" if copied else "Copia"
        return base + read + f' · <a href="act:copy:{role}:{card_id}">{copy_label}</a>'

    def _render_card_actions(self, card_id: str) -> None:
        card = getattr(self, "_chat_cards", {}).get(card_id)
        if not card:
            return
        block = card.get("block")
        if block is None or not block.isValid():
            return
        role = card.get("role", "ai")
        actions = self._actions_html(role, card_id)
        cursor = QTextCursor(block)
        cursor.movePosition(QTextCursor.MoveOperation.StartOfBlock)
        cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock,
                            QTextCursor.MoveMode.KeepAnchor)
        cursor.insertHtml(
            f'<span style="font-size:11px;color:#94a3b8;">{actions}</span>')
        align_btns = getattr(self, "_bubble_actions_align", "right")
        fmt = block.blockFormat()
        fmt.setAlignment(Qt.AlignmentFlag.AlignRight if align_btns == "right"
                         else Qt.AlignmentFlag.AlignLeft)
        QTextCursor(block).setBlockFormat(fmt)
        self.output.viewport().update()

    def _find_action_block(self, card_id: str):
        doc = self.output.document()
        block = doc.lastBlock()
        while block.isValid():
            it = block.begin()
            while not it.atEnd():
                href = it.fragment().charFormat().anchorHref()
                if (href.startswith("act:copy:")
                        and href.endswith(f":{card_id}")):
                    return block
                it += 1
            block = block.previous()
        return None

    def _append_card(self, role: str, text: str, meta: str = ""):
        safe = self._esc_html(text).replace("\n", "<br>")
        self._append_card_html(role, safe, meta=meta, plain_text=text)

    def _append_card_html(self, role: str, inner_html: str, meta: str = "",
                          plain_text: str | None = None):
        meta_html = self._esc_html(meta)
        align_btns = getattr(self, "_bubble_actions_align", "right")
        ta = "right" if align_btns == "right" else "left"
        card_id = str(getattr(self, "_chat_card_seq", 0))
        self._chat_card_seq = int(card_id) + 1
        actions = self._actions_html(role, card_id)
        if role == "user":
            who = "#2563eb"
            left_h = "Tu"
            right_h = ""
            if "·" in meta_html:
                parts = meta_html.split("·", 1)
                left_h = parts[0].strip() or "Tu"
                right_h = parts[1].strip()
            elif meta_html:
                left_h = meta_html
        else:
            who = "#16a34a"
            left_h = meta_html
            right_h = ""
            if "·" in meta_html:
                parts = meta_html.split("·", 1)
                left_h = parts[0].strip()
                right_h = "·".join(p.strip() for p in parts[1:]).strip()
        act_align = "right" if ta == "right" else "left"
        tbl_align = "right" if role == "user" else "left"
        tbl_width = "58%"
        html = f"""
<table width="{tbl_width}" align="{tbl_align}" cellspacing="0" cellpadding="12">
  <tr><td>
    <table width="100%" cellspacing="0" cellpadding="0">
      <tr>
        <td align="left"><span style="color:{who};font-size:13px;font-weight:700;">{left_h}</span></td>
        <td align="right"><span style="color:#6b7280;font-size:11px;">{right_h}</span></td>
      </tr>
    </table>
    <div style="margin-top:8px;font-size:15px;line-height:1.5;">{inner_html}</div>
    <div style="margin-top:8px;font-size:11px;color:#94a3b8;text-align:{act_align};">{actions}</div>
  </td></tr>
</table>
<div style="font-size:4px;margin:0;">&nbsp;</div>"""
        start_pos = self.output.document().characterCount()
        self.output.append(html)
        if hasattr(self.output, "mark_blocks_from"):
            self.output.mark_blocks_from(max(0, start_pos - 1), role)
        self._chat_cards[card_id] = {
            "role": role,
            "block": self._find_action_block(card_id),
            "text": plain_text if plain_text is not None else "",
        }

    def _esc_html(self, s: str) -> str:
        return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))

    def _open_chart3d(self, path: str):
        try:
            from PyQt6.QtWebEngineWidgets import QWebEngineView
            from PyQt6.QtCore import QUrl
            view = QWebEngineView()
            view.setUrl(QUrl.fromLocalFile(path))
            win = self.window()
            if hasattr(win, "_show_tool_widget"):
                win._show_tool_widget("Grafico 3D interattivo", view)
            else:
                # fallback: mostra path
                self._append_status(f"3D salvato: {path}")
        except Exception as e:
            self._append_status(f"⚠️ Viewer 3D non disponibile: {e} (file: {path})")

    def _try_direct_chart3d(self, prompt: str):
        t = (prompt or "").strip()
        low = t.lower()
        if not any(k in low for k in ["3d", "tridimensionale"]):
            return None
        if not any(k in low for k in ["grafico", "chart", "plot", "superficie", "surface", "scatter"]):
            # allow explicit chart3d block
            if "```chart3d" not in low:
                return None
        import math, json as _json
        spec = None
        m = re.search(r"```chart3d\s*(\{.*?\})\s*```", t, re.S)
        if m:
            try: spec = _json.loads(m.group(1))
            except Exception: spec = None
        # simple surface z = f(x,y)
        m2 = re.search(r"z\s*=\s*([0-9xyXY\+\-\*\/\^\(\)\.\,\s a-zA-Z_]+)$", t)
        if spec is None and m2:
            expr = m2.group(1).strip()
            spec = {"type":"surface","expr":expr, "title":f"z = {expr}"}
        # simple 3d scatter points: points: (1,2,3),(2,3,4)
        if spec is None:
            pts = re.findall(r"\(([+-]?\d+(?:[\.,]\d+)?),\s*([+-]?\d+(?:[\.,]\d+)?),\s*([+-]?\d+(?:[\.,]\d+)?)\)", t)
            if len(pts) >= 2:
                xs=[float(a.replace(',','.')) for a,b,c in pts]
                ys=[float(b.replace(',','.')) for a,b,c in pts]
                zs=[float(c.replace(',','.')) for a,b,c in pts]
                spec = {"type":"scatter3d","x":xs,"y":ys,"z":zs,"title":"Scatter 3D"}
        if spec is None:
            return None
        try:
            import plotly.graph_objects as go
            kind = str(spec.get("type","surface")).lower()
            title = str(spec.get("title","Grafico 3D"))
            fig = None
            if kind in {"surface","mesh3d-surface"}:
                expr = str(spec.get("expr","x**2+y**2"))[:120]
                expr_py = expr.replace("^","**")
                xs = [i/5 for i in range(-25,26)]
                ys = [i/5 for i in range(-25,26)]
                import ast as _ast
                allowed = {k:getattr(math,k) for k in dir(math) if not k.startswith('_')}
                allowed.update({"x":0,"y":0,"abs":abs})
                def _eval_node(n, names):
                    if isinstance(n, _ast.Expression): return _eval_node(n.body, names)
                    if isinstance(n, _ast.Constant) and isinstance(n.value, (int, float)): return n.value
                    if isinstance(n, _ast.Name) and n.id in names: return names[n.id]
                    if isinstance(n, _ast.UnaryOp):
                        v=_eval_node(n.operand,names)
                        return +v if isinstance(n.op, _ast.UAdd) else -v
                    if isinstance(n, _ast.BinOp):
                        a=_eval_node(n.left,names); b=_eval_node(n.right,names)
                        ops={_ast.Add:lambda x,y:x+y,_ast.Sub:lambda x,y:x-y,_ast.Mult:lambda x,y:x*y,_ast.Div:lambda x,y:x/y,_ast.Mod:lambda x,y:x%y,_ast.Pow:lambda x,y:x**y,_ast.FloorDiv:lambda x,y:x//y}
                        fn=ops.get(type(n.op));
                        if fn is None: raise ValueError("expr non sicura")
                        return fn(a,b)
                    if isinstance(n, _ast.Compare) and len(n.ops)==1 and len(n.comparators)==1:
                        a=_eval_node(n.left,names); b=_eval_node(n.comparators[0],names)
                        op=n.ops[0]
                        if isinstance(op,_ast.Gt): return a>b
                        if isinstance(op,_ast.Lt): return a<b
                        if isinstance(op,_ast.GtE): return a>=b
                        if isinstance(op,_ast.LtE): return a<=b
                        if isinstance(op,_ast.Eq): return a==b
                    if isinstance(n, _ast.Call) and isinstance(n.func, _ast.Name) and n.func.id in names:
                        return names[n.func.id](*[_eval_node(a,names) for a in n.args])
                    raise ValueError("expr non sicura")
                def fxy(xv,yv):
                    local=dict(allowed); local["x"]=xv; local["y"]=yv
                    node=_ast.parse(expr_py, mode='eval')
                    for n in _ast.walk(node):
                        if not isinstance(n, (_ast.Expression,_ast.BinOp,_ast.UnaryOp,_ast.Constant,_ast.Add,_ast.Sub,_ast.Mult,_ast.Div,_ast.Mod,_ast.Pow,_ast.USub,_ast.UAdd,_ast.FloorDiv,_ast.Call,_ast.Name,_ast.Load,_ast.Compare,_ast.Gt,_ast.Lt,_ast.GtE,_ast.LtE,_ast.Eq)):
                            raise ValueError("expr non sicura")
                    return float(_eval_node(node, local))
                Z=[[fxy(xv,yv) for xv in xs] for yv in ys]
                fig = go.Figure(data=[go.Surface(x=xs,y=ys,z=Z, colorscale='Viridis')])
            elif kind == "scatter3d":
                fig = go.Figure(data=[go.Scatter3d(x=spec.get("x",[]),y=spec.get("y",[]),z=spec.get("z",[]),mode='markers+lines',marker=dict(size=4,color=spec.get("z",[]),colorscale='Viridis'))])
            elif kind == "bar3d":
                # approx as 3d scatter with markers
                fig = go.Figure(data=[go.Scatter3d(x=spec.get("x",[]),y=spec.get("y",[]),z=spec.get("z",[]),mode='markers',marker=dict(size=6,color=spec.get("z",[]),colorscale='Plasma'))])
            else:
                return None
            fig.update_layout(title=title, template='plotly_dark', margin=dict(l=0,r=0,b=0,t=40))
            out = Path("/tmp/opencode/byteswarmy_chart3d.html")
            out.parent.mkdir(parents=True, exist_ok=True)
            fig.write_html(str(out), include_plotlyjs="cdn", full_html=True)
            return {"text": f"Grafico 3D interattivo: {title}", "path": str(out)}
        except Exception as e:
            return {"text": f"Errore grafico 3D: {e}", "path": ""}

    def _try_direct_chart(self, prompt: str):
        t = (prompt or "").strip().lower()
        if not t:
            return None
        if not any(k in t for k in ["grafico", "chart", "plot"]):
            return None
        # Fibonacci
        if "fibonacci" in t:
            n = 12
            m = re.search(r"(\d+)", t)
            if m:
                try:
                    n = max(3, min(30, int(m.group(1))))
                except Exception:
                    n = 12
            fib = [0, 1]
            while len(fib) < n:
                fib.append(fib[-1] + fib[-2])
            fib = fib[:n]
            labels = [str(i) for i in range(n)]
            spec = {"type":"line","title":"Fibonacci","labels":labels,"values":[float(x) for x in fib]}
            block = "```chart\n" + json.dumps(spec, ensure_ascii=False) + "\n```"
            return {"text": f"Grafico cartesiano Fibonacci (n={n}).", "block": block}
        # formula y=...
        m = re.search(r"y\s*=\s*([0-9xX\+\-\*\/\^\(\)\.\s,a-zA-Z]+)", (prompt or ""))
        if m:
            expr = m.group(1).strip()
            spec = {"type":"line","title":f"y={expr}","labels":[],"values":[]}
            # render via y= block supported by _render_chart_blocks
            block = "```chart\ny=" + expr + "\n```"
            return {"text": f"Grafico cartesiano di y={expr}.", "block": block}
        return None

    def _try_direct_answer(self, prompt: str):
        """Risposte deterministiche locali (0 token)."""
        t = (prompt or "").strip()
        if not t:
            return None
        low = t.lower()

        # Utility zero-token
        if low == "/uuid":
            import uuid
            return f"UUID: {uuid.uuid4()}"
        if low in {"/ts", "/now"}:
            import datetime
            now = datetime.datetime.now().astimezone()
            return f"Timestamp: {int(now.timestamp())}\nISO: {now.isoformat()}\nLocal: {now.strftime('%Y-%m-%d %H:%M:%S %Z')}"
        if low.startswith("/ts "):
            import datetime
            raw = t[4:].strip()
            try:
                ts = int(float(raw))
                dt = datetime.datetime.fromtimestamp(ts).astimezone()
                return f"Timestamp: {ts}\nISO: {dt.isoformat()}\nLocal: {dt.strftime('%Y-%m-%d %H:%M:%S %Z')}"
            except Exception as e:
                return f"Timestamp non valido: {e}"
        if low.startswith("/hash "):
            import hashlib
            payload = t[6:].encode("utf-8", "ignore")
            return "SHA256: " + hashlib.sha256(payload).hexdigest() + "\nMD5: " + hashlib.md5(payload).hexdigest()
        if low.startswith("/b64e "):
            import base64
            return "Base64: " + base64.b64encode(t[6:].encode("utf-8", "ignore")).decode("ascii")
        if low.startswith("/b64d "):
            import base64
            try:
                return "Decoded: " + base64.b64decode(t[6:].strip().encode("ascii"), validate=False).decode("utf-8", "replace")
            except Exception as e:
                return f"Errore base64 decode: {e}"
        if low.startswith("/json "):
            payload = t[6:].strip()
            try:
                obj = json.loads(payload)
                return json.dumps(obj, indent=2, ensure_ascii=False)
            except Exception as e:
                return f"JSON non valido: {e}"
        if low.startswith("/len "):
            s = t[5:]
            return f"Chars: {len(s)}\nWords: {len(s.split())}\nLines: {len(s.splitlines()) or 1}"
        if low.startswith("/upper "):
            return t[7:].upper()
        if low.startswith("/lower "):
            return t[7:].lower()
        if low.startswith("/slug "):
            import re as _re
            s = t[6:].strip().lower()
            s = _re.sub(r"[^a-z0-9]+", "-", s).strip("-")
            return s or "(empty)"
        if low.startswith("/lorem"):
            n = 30
            parts = t.split()
            if len(parts) > 1:
                try: n = max(1, min(200, int(parts[1])))
                except Exception: n = 30
            words = ("lorem ipsum dolor sit amet consectetur adipiscing elit sed do eiusmod tempor incididunt ut labore et dolore magna aliqua").split()
            out = []
            while len(out) < n:
                out.extend(words)
            return " ".join(out[:n])
        if low.startswith("/regex "):
            # formato: /regex <pattern> ::: <testo>
            payload = t[7:]
            if ":::" not in payload:
                return "Uso: /regex <pattern> ::: <testo>"
            pat, text = payload.split(":::", 1)
            pat = pat.strip()
            text = text.lstrip()
            try:
                matches = re.findall(pat, text)
                return f"Matches ({len(matches)}):\n" + "\n".join(str(m) for m in matches[:50])
            except Exception as e:
                return f"Regex errore: {e}"
        if low.startswith("/unit "):
            # /unit 10 km to mi
            m = re.match(r"^/unit\s+([+-]?\d+(?:\.\d+)?)\s*([a-zA-Z]+)\s+(?:to|in)\s+([a-zA-Z]+)\s*$", t)
            if not m:
                return "Uso: /unit 10 km to mi (supporta: km,mi,m,cm,mm,kg,lb,g,ms,s,min,h,c,f,k)"
            val = float(m.group(1)); src = m.group(2).lower(); dst = m.group(3).lower()
            units = {
                "mm":0.001,"cm":0.01,"m":1.0,"km":1000.0,"mi":1609.344,
                "g":0.001,"kg":1.0,"lb":0.45359237,
                "ms":0.001,"s":1.0,"min":60.0,"h":3600.0,
            }
            def conv_temp(v,a,b):
                if a==b: return v
                if a=="c": c=v
                elif a=="f": c=(v-32)*5/9
                elif a=="k": c=v-273.15
                else: return None
                if b=="c": return c
                if b=="f": return c*9/5+32
                if b=="k": return c+273.15
                return None
            if src in {"c","f","k"} or dst in {"c","f","k"}:
                out = conv_temp(val, src, dst)
                if out is None: return "Conversione temperatura non supportata."
                return f"{val:g} {src} = {out:g} {dst}"
            if src not in units or dst not in units:
                return "Unità non supportata."
            len_u={"mm","cm","m","km","mi"}; mass_u={"g","kg","lb"}; time_u={"ms","s","min","h"}
            dim = [len_u,mass_u,time_u]
            if not any(src in d and dst in d for d in dim):
                return "Unità incompatibili."
            out = val * units[src] / units[dst]
            return f"{val:g} {src} = {out:g} {dst}"
        if low.startswith("/hashfile "):
            import hashlib
            pth = Path(t[10:].strip().strip('"').strip("'"))
            if not pth.exists() or not pth.is_file():
                return f"File non trovato: {pth}"
            h = hashlib.sha256()
            with pth.open('rb') as f:
                for chunk in iter(lambda: f.read(1024*1024), b''):
                    h.update(chunk)
            return f"SHA256 ({pth.name}): {h.hexdigest()}"
        if low == "/help":
            return (
                "Zero-token commands:\n"
                "2+2 | calc 2*(3+4) | =sqrt(9)\n"
                "/uuid | /now | /ts 1710000000\n"
                "/hash testo | /hashfile /path/file\n"
                "/b64e testo | /b64d base64\n"
                '/json {"a":1} | /len testo\n'
                "/upper testo | /lower testo | /slug testo\n"
                "/lorem 30 | /regex pattern ::: testo\n"
                "/unit 10 km to mi\n"
                "Conversioni: 100 km/h in m/s, 25 C in F, 1 atm in pa\n"
                "Formule: ph 0.001, bmi 70 1.75, forza 10 2"
            )

        # Conversioni/formule semplici (0 token) - ispirate a Prismalux guardiaMath
        def _num(s):
            try: return float(str(s).replace(",", ".").strip())
            except Exception: return None
        def _fmt(n):
            if n is None: return "?"
            if abs(n - round(n)) < 1e-9 and abs(n) < 1e12: return str(int(round(n)))
            return f"{n:.6g}"

        m = re.search(r"([+-]?\d+(?:[\.,]\d+)?)\s*(?:°\s*)?(km/h|m/s|mph|kmh|kph)\s+(?:in|to|a)\s+(km/h|m/s|mph|kmh|kph)\b", low)
        if m:
            v = _num(m.group(1)); a,b = m.group(2), m.group(3)
            a = "km/h" if a in {"kmh","kph"} else ("mph" if a=="mph" else ("m/s" if a=="m/s" else "km/h"))
            b = "km/h" if b in {"kmh","kph"} else ("mph" if b=="mph" else ("m/s" if b=="m/s" else "km/h"))
            ms = v/3.6 if a=="km/h" else (v*0.44704 if a=="mph" else v)
            out = ms*3.6 if b=="km/h" else (ms/0.44704 if b=="mph" else ms)
            return f"{_fmt(v)} {a} = {_fmt(out)} {b}"

        m = re.search(r"([+-]?\d+(?:[\.,]\d+)?)\s*(?:°\s*)?(c|celsius|f|fahrenheit|k|kelvin)\s+(?:in|to|a)\s+(?:°\s*)?(c|celsius|f|fahrenheit|k|kelvin)\b", low)
        if m:
            v = _num(m.group(1)); a=m.group(2)[0]; b=m.group(3)[0]
            c = v if a=="c" else (v-273.15 if a=="k" else (v-32)*5/9)
            out = c if b=="c" else (c+273.15 if b=="k" else c*9/5+32)
            unit = {"c":"°C","f":"°F","k":"K"}
            return f"{_fmt(v)} {unit[a]} = {_fmt(out)} {unit[b]}"

        m = re.search(r"([+-]?\d+(?:[\.,]\d+)?)\s*(kw|hp|cv|watt|w)\s+(?:in|to|a)\s+(kw|hp|cv|watt|w)\b", low)
        if m:
            v=_num(m.group(1)); a,b=m.group(2),m.group(3)
            kw = v if a=="kw" else (v/1000 if a in {"w","watt"} else v*0.73549875 if a=="cv" else v*0.745699872)
            out = kw if b=="kw" else (kw*1000 if b in {"w","watt"} else kw/0.73549875 if b=="cv" else kw/0.745699872)
            return f"{_fmt(v)} {a} = {_fmt(out)} {b}"

        m = re.search(r"([+-]?\d+(?:[\.,]\d+)?)\s*(bar|pa|psi|atm|kpa|mpa)\s+(?:in|to|a)\s+(bar|pa|psi|atm|kpa|mpa)\b", low)
        if m:
            v=_num(m.group(1)); a,b=m.group(2),m.group(3)
            pa = v*100000 if a=="bar" else v*6894.757293168 if a=="psi" else v*101325 if a=="atm" else v*1000 if a=="kpa" else v*1000000 if a=="mpa" else v
            out = pa/100000 if b=="bar" else pa/6894.757293168 if b=="psi" else pa/101325 if b=="atm" else pa/1000 if b=="kpa" else pa/1000000 if b=="mpa" else pa
            return f"{_fmt(v)} {a} = {_fmt(out)} {b}"

        m = re.search(r"\bph\s+(?:di\s+)?([+-]?\d+(?:[\.,]\d+)?(?:e[+-]?\d+)?)\b", low)
        if m and ("ph" in low):
            import math
            c=_num(m.group(1))
            if c and c>0:
                ph=-math.log10(c)
                return f"pH = -log10([H+]) = {_fmt(ph)}  (per [H+]={_fmt(c)} mol/L)"

        m = re.search(r"\bbmi\s+([+-]?\d+(?:[\.,]\d+)?)\s+([+-]?\d+(?:[\.,]\d+)?)\b", low)
        if m:
            peso=_num(m.group(1)); h=_num(m.group(2))
            if peso and h:
                if h>3: h=h/100.0
                bmi=peso/(h*h)
                cat = "sottopeso" if bmi<18.5 else "normopeso" if bmi<25 else "sovrappeso" if bmi<30 else "obesità"
                return f"BMI = peso/altezza² = {_fmt(bmi)} ({cat})"

        m = re.search(r"\b(?:forza|f=ma)\s+([+-]?\d+(?:[\.,]\d+)?)\s+([+-]?\d+(?:[\.,]\d+)?)\b", low)
        if m and ("forza" in low or "f=ma" in low):
            mass=_num(m.group(1)); acc=_num(m.group(2))
            if mass is not None and acc is not None:
                return f"F = m·a = {_fmt(mass*acc)} N (m={_fmt(mass)} kg, a={_fmt(acc)} m/s²)"

        m = re.search(r"\b(?:ohm|legge di ohm)\s+([+-]?\d+(?:[\.,]\d+)?)\s*v\s+([+-]?\d+(?:[\.,]\d+)?)\s*(?:ohm|Ω)\b", low)
        if m:
            v=_num(m.group(1)); r=_num(m.group(2))
            if v is not None and r:
                return f"I = V/R = {_fmt(v/r)} A (V={_fmt(v)} V, R={_fmt(r)} Ω)"

        # --- extra 0-token: romano/base/data/phys/chem/finanza/cucina ---
        import math
        # Romano <-> arabo
        def _roman_to_int(rs):
            vals={'I':1,'V':5,'X':10,'L':50,'C':100,'D':500,'M':1000}
            rs=rs.upper().strip()
            if not rs or any(c not in vals for c in rs): return None
            total=0
            for i,c in enumerate(rs):
                v=vals[c]
                if i+1<len(rs) and v<vals[rs[i+1]]: total-=v
                else: total+=v
            return total
        def _int_to_roman(n):
            if not (0<n<4000): return None
            nums=[(1000,'M'),(900,'CM'),(500,'D'),(400,'CD'),(100,'C'),(90,'XC'),(50,'L'),(40,'XL'),(10,'X'),(9,'IX'),(5,'V'),(4,'IV'),(1,'I')]
            out=[]
            for v,s in nums:
                while n>=v: out.append(s); n-=v
            return ''.join(out)
        m = re.search(r"\b(?:romano|roman[oa]?|converti)\s+([ivxlcdm]+)\b", low)
        if m:
            n=_roman_to_int(m.group(1))
            if n is not None: return f"{m.group(1).upper()} = {n}"
        m = re.search(r"\b([ivxlcdm]+)\s+(?:in\s+)?(?:numero|arabo|decimale)\b", low)
        if m:
            n=_roman_to_int(m.group(1))
            if n is not None: return f"{m.group(1).upper()} = {n}"
        m = re.search(r"\b(?:converti\s+)?(\d{1,4})\s+(?:in\s+)?(?:romano|roman)\b", low)
        if m:
            n=int(m.group(1)); r=_int_to_roman(n)
            if r: return f"{n} = {r}"

        # Basi numeriche
        m = re.search(r"\b(?:converti\s+)?([0-9a-fA-F]+)\s+(?:da\s+base\s+(\d{1,2})\s+)?(?:in|to|a)\s+base\s+(\d{1,2})\b", t)
        if m:
            src=m.group(1); b1=int(m.group(2) or "10"); b2=int(m.group(3))
            try:
                n=int(src, b1)
                if b2 == 10: out=str(n)
                elif b2 == 2: out=bin(n)[2:]
                elif b2 == 16: out=hex(n)[2:].upper()
                elif b2 == 8: out=oct(n)[2:]
                else:
                    digits="0123456789abcdefghijklmnopqrstuvwxyz"
                    if not (2<=b2<=36): raise ValueError("base 2-36")
                    x=abs(n); out=""
                    while x: out=digits[x%b2]+out; x//=b2
                    out=out or "0"
                    if n<0: out="-"+out
                return f"{src} (base {b1}) = {out} (base {b2})"
            except Exception as e:
                return f"Conversione base non valida: {e}"

        # Data/ora naturale semplice
        import datetime as _dt
        now = _dt.datetime.now().astimezone()
        lowq = re.sub(r"[\s?!.,;:]+$", "", low).strip()
        if lowq in {"che ore sono", "che ora è", "che ora e", "ora attuale", "ora"}:
            return f"Ora attuale: {now.strftime('%H:%M:%S %Z')}\nData: {now.strftime('%Y-%m-%d')}"
        if lowq in {"che giorno è", "che giorno e", "che data è", "che data e", "data di oggi", "oggi"}:
            return f"Oggi: {now.strftime('%Y-%m-%d')} ({now.strftime('%A')})"
        if lowq in {"ieri"}:
            d=now-_dt.timedelta(days=1); return f"Ieri: {d.strftime('%Y-%m-%d')} ({d.strftime('%A')})"
        if lowq in {"domani"}:
            d=now+_dt.timedelta(days=1); return f"Domani: {d.strftime('%Y-%m-%d')} ({d.strftime('%A')})"
        m = re.search(r"\btra\s+(\d+)\s+(giorni|ore|minuti|settimane)\b", low)
        if m:
            n=int(m.group(1)); u=m.group(2)
            delta = _dt.timedelta(days=n) if u=="giorni" else (_dt.timedelta(hours=n) if u=="ore" else (_dt.timedelta(minutes=n) if u=="minuti" else _dt.timedelta(weeks=n)))
            d=now+delta; return f"Tra {n} {u}: {d.strftime('%Y-%m-%d %H:%M:%S %Z')}"
        m = re.search(r"\b(\d+)\s+(giorni|ore|minuti|settimane)\s+fa\b", low)
        if m:
            n=int(m.group(1)); u=m.group(2)
            delta = _dt.timedelta(days=n) if u=="giorni" else (_dt.timedelta(hours=n) if u=="ore" else (_dt.timedelta(minutes=n) if u=="minuti" else _dt.timedelta(weeks=n)))
            d=now-delta; return f"{n} {u} fa: {d.strftime('%Y-%m-%d %H:%M:%S %Z')}"

        # Fisica
        m = re.search(r"\b(?:energia cinetica|ec)\s+([+-]?\d+(?:[\.,]\d+)?)\s*(?:kg)?\s+([+-]?\d+(?:[\.,]\d+)?)\s*(?:m/s)?\b", low)
        if m and ("cinetica" in low or low.startswith("ec ")):
            mass=_num(m.group(1)); v=_num(m.group(2))
            if mass is not None and v is not None: return f"Ec = 1/2·m·v² = {_fmt(0.5*mass*v*v)} J"
        m = re.search(r"\b(?:energia potenziale|ep)\s+([+-]?\d+(?:[\.,]\d+)?)\s*(?:kg)?\s+([+-]?\d+(?:[\.,]\d+)?)\s*(?:m)?\b", low)
        if m and ("potenziale" in low or low.startswith("ep ")):
            mass=_num(m.group(1)); h=_num(m.group(2))
            if mass is not None and h is not None: return f"Ep = m·g·h = {_fmt(mass*9.80665*h)} J (g=9.80665)"
        m = re.search(r"\bpressione\s+([+-]?\d+(?:[\.,]\d+)?)\s*n\s+([+-]?\d+(?:[\.,]\d+)?)\s*(?:m2|m\^2)\b", low)
        if m:
            f=_num(m.group(1)); a=_num(m.group(2))
            if f is not None and a: return f"P = F/S = {_fmt(f/a)} Pa"
        m = re.search(r"\b(?:area cerchio|cerchio area)\s+([+-]?\d+(?:[\.,]\d+)?)\b", low)
        if m:
            r=_num(m.group(1)); 
            if r is not None and r>=0: return f"A = π·r² = {_fmt(math.pi*r*r)}"
        m = re.search(r"\b(?:volume sfera|sfera volume)\s+([+-]?\d+(?:[\.,]\d+)?)\b", low)
        if m:
            r=_num(m.group(1)); 
            if r is not None and r>=0: return f"V = 4/3·π·r³ = {_fmt((4/3)*math.pi*r*r*r)}"

        # Elettronica / chimica
        m = re.search(r"([+-]?\d+(?:[\.,]\d+)?)\s*dbm\s+(?:in|to|a)\s*mw\b", low)
        if m:
            dbm=_num(m.group(1)); 
            if dbm is not None: return f"{_fmt(dbm)} dBm = {_fmt(10**(dbm/10))} mW"
        m = re.search(r"([+-]?\d+(?:[\.,]\d+)?)\s*mw\s+(?:in|to|a)\s*dbm\b", low)
        if m:
            mw=_num(m.group(1)); 
            if mw is not None and mw>0: return f"{_fmt(mw)} mW = {_fmt(10*math.log10(mw))} dBm"
        m = re.search(r"\b(?:moli|mol)\s+([+-]?\d+(?:[\.,]\d+)?)\s+([+-]?\d+(?:[\.,]\d+)?)\s*g/?mol\b", low)
        if m:
            n=_num(m.group(1)); mm=_num(m.group(2))
            if n is not None and mm is not None: return f"m = n·M = {_fmt(n*mm)} g"
        m = re.search(r"\b(?:pv=nrt|gas ideale)\s+([+-]?\d+(?:[\.,]\d+)?)\s*mol\s+([+-]?\d+(?:[\.,]\d+)?)\s*k\s+([+-]?\d+(?:[\.,]\d+)?)\s*atm\b", low)
        if m:
            n=_num(m.group(1)); T=_num(m.group(2)); P=_num(m.group(3))
            if n is not None and T is not None and P: return f"V = nRT/P = {_fmt(n*0.082057*T/P)} L"
        m = re.search(r"\bavogadro\s+([+-]?\d+(?:[\.,]\d+)?)\s*mol\b", low)
        if m:
            n=_num(m.group(1))
            if n is not None: return f"N = n·Na = {_fmt(n*6.02214076e23)} particelle"
        m = re.search(r"\b(?:concentrazione|molarita|molarità)\s+([+-]?\d+(?:[\.,]\d+)?)\s*g\s+([+-]?\d+(?:[\.,]\d+)?)\s*g/?mol\s+([+-]?\d+(?:[\.,]\d+)?)\s*(l|ml)\b", low)
        if m:
            mass=_num(m.group(1)); mm=_num(m.group(2)); vol=_num(m.group(3)); unit=m.group(4)
            if mass is not None and mm and vol:
                if unit=="ml": vol/=1000.0
                return f"c = m/(M·V) = {_fmt((mass/mm)/vol)} mol/L"
        m = re.search(r"\bph\s+da\s+([+-]?\d+(?:[\.,]\d+)?)\b", low)
        if m:
            ph=_num(m.group(1))
            if ph is not None:
                return f"[H+] = 10^-pH = {_fmt(10**(-ph))} mol/L"

        # Elettronica (solo calcolo; per schemi/circuiti usa sezione Design 3D)
        note_circ = " (per schemi/circuiti: sezione Design 3D)"
        m = re.search(r"\bresistori\s+serie\s+(.+)$", low)
        if m:
            nums=[_num(x) for x in re.findall(r"[+-]?\d+(?:[\.,]\d+)?", m.group(1))]
            nums=[x for x in nums if x is not None]
            if len(nums)>=2: return f"R_serie = {_fmt(sum(nums))} Ω{note_circ}"
        m = re.search(r"\bresistori\s+parallelo\s+(.+)$", low)
        if m:
            nums=[_num(x) for x in re.findall(r"[+-]?\d+(?:[\.,]\d+)?", m.group(1))]
            nums=[x for x in nums if x]
            if len(nums)>=2: return f"R_parallelo = {_fmt(1/sum(1/x for x in nums))} Ω{note_circ}"
        m = re.search(r"\brc\s+([+-]?\d+(?:[\.,]\d+)?)\s*ohm\s+([+-]?\d+(?:[\.,]\d+)?)\s*(u?f|mf)\b", low)
        if m:
            r=_num(m.group(1)); c=_num(m.group(2)); u=m.group(3)
            if r is not None and c is not None:
                cfar = c*1e-6 if u=="uf" else c*1e-3 if u=="mf" else c
                return f"τ = R·C = {_fmt(r*cfar)} s{note_circ}"
        m = re.search(r"\brl\s+([+-]?\d+(?:[\.,]\d+)?)\s*ohm\s+([+-]?\d+(?:[\.,]\d+)?)\s*(mh|h)\b", low)
        if m:
            r=_num(m.group(1)); l=_num(m.group(2)); u=m.group(3)
            if r and l is not None:
                lhen = l*1e-3 if u=="mh" else l
                return f"τ = L/R = {_fmt(lhen/r)} s{note_circ}"
        m = re.search(r"\breattanza\s+induttiva\s+([+-]?\d+(?:[\.,]\d+)?)\s*hz\s+([+-]?\d+(?:[\.,]\d+)?)\s*(mh|h)\b", low)
        if m:
            f=_num(m.group(1)); l=_num(m.group(2)); u=m.group(3)
            if f is not None and l is not None:
                lhen=l*1e-3 if u=="mh" else l
                return f"XL = 2πfL = {_fmt(2*math.pi*f*lhen)} Ω{note_circ}"
        m = re.search(r"\breattanza\s+capacitiva\s+([+-]?\d+(?:[\.,]\d+)?)\s*hz\s+([+-]?\d+(?:[\.,]\d+)?)\s*(uf|nf|f)\b", low)
        if m:
            f=_num(m.group(1)); c=_num(m.group(2)); u=m.group(3)
            if f and c:
                cfar=c*1e-6 if u=="uf" else c*1e-9 if u=="nf" else c
                return f"XC = 1/(2πfC) = {_fmt(1/(2*math.pi*f*cfar))} Ω{note_circ}"
        m = re.search(r"\btrasformatore\s+([+-]?\d+(?:[\.,]\d+)?)\s*v\s+([+-]?\d+(?:[\.,]\d+)?)\s+([+-]?\d+(?:[\.,]\d+)?)\b", low)
        if m:
            vp=_num(m.group(1)); np=_num(m.group(2)); ns=_num(m.group(3))
            if vp is not None and np and ns is not None:
                return f"Vs = Vp·Ns/Np = {_fmt(vp*ns/np)} V{note_circ}"

        # Fisica extra (semplici)
        m = re.search(r"\bdensit[aà]\s+([+-]?\d+(?:[\.,]\d+)?)\s*(?:kg)?\s+([+-]?\d+(?:[\.,]\d+)?)\s*(?:m3|m\^3|l|litri)\b", low)
        if m:
            mass=_num(m.group(1)); vol=_num(m.group(2))
            if mass is not None and vol:
                if "l" in m.group(0).split()[-1] or m.group(0).endswith("litri"): vol=vol/1000.0
                return f"ρ = m/V = {_fmt(mass/vol)} kg/m³"
        m = re.search(r"\b(?:velocita onda|velocità onda|v=f lambda)\s+([+-]?\d+(?:[\.,]\d+)?)\s*hz\s+([+-]?\d+(?:[\.,]\d+)?)\s*m\b", low)
        if m:
            f=_num(m.group(1)); lam=_num(m.group(2))
            if f is not None and lam is not None: return f"v = f·λ = {_fmt(f*lam)} m/s"
        m = re.search(r"\b(?:potenza elettrica|potenza)\s+([+-]?\d+(?:[\.,]\d+)?)\s*v\s+([+-]?\d+(?:[\.,]\d+)?)\s*a\b", low)
        if m:
            v=_num(m.group(1)); i=_num(m.group(2))
            if v is not None and i is not None: return f"P = V·I = {_fmt(v*i)} W"
        m = re.search(r"\b(?:energia)\s+([+-]?\d+(?:[\.,]\d+)?)\s*w\s+([+-]?\d+(?:[\.,]\d+)?)\s*(s|h)\b", low)
        if m and "cinetica" not in low and "potenziale" not in low:
            p=_num(m.group(1)); t=_num(m.group(2)); u=m.group(3)
            if p is not None and t is not None:
                sec = t*3600 if u=="h" else t
                return f"E = P·t = {_fmt(p*sec)} J ({_fmt(p*sec/3600000)} kWh)"
        m = re.search(r"\b([+-]?\d+(?:[\.,]\d+)?)\s*(ua|au)\s+(?:in|to|a)\s+km\b", low)
        if m:
            n=_num(m.group(1))
            if n is not None: return f"{_fmt(n)} AU = {_fmt(n*149597870.7)} km"
        m = re.search(r"\b([+-]?\d+(?:[\.,]\d+)?)\s*(anni luce|ly)\s+(?:in|to|a)\s+km\b", low)
        if m:
            n=_num(m.group(1))
            if n is not None: return f"{_fmt(n)} ly = {_fmt(n*9.4607304725808e12)} km"

        # Finanza
        m = re.search(r"\b(?:interesse semplice)\s+([+-]?\d+(?:[\.,]\d+)?)\s+([+-]?\d+(?:[\.,]\d+)?)%?\s+([+-]?\d+(?:[\.,]\d+)?)\b", low)
        if m:
            cap=_num(m.group(1)); rate=_num(m.group(2)); years=_num(m.group(3))
            if cap is not None and rate is not None and years is not None:
                i=cap*(rate/100.0)*years; return f"Interesse semplice = {_fmt(i)} | Totale = {_fmt(cap+i)}"
        m = re.search(r"\b(?:interesse composto)\s+([+-]?\d+(?:[\.,]\d+)?)\s+([+-]?\d+(?:[\.,]\d+)?)%?\s+([+-]?\d+(?:[\.,]\d+)?)\b", low)
        if m:
            cap=_num(m.group(1)); rate=_num(m.group(2)); years=_num(m.group(3))
            if cap is not None and rate is not None and years is not None:
                tot=cap*((1+rate/100.0)**years); return f"Montante composto = {_fmt(tot)} | Interesse = {_fmt(tot-cap)}"

        # Cucina
        m = re.search(r"\bforno\s+([+-]?\d+(?:[\.,]\d+)?)\s*(?:c|°c)?\s+(?:in\s+)?gas\s*mark\b", low)
        if m:
            c=_num(m.group(1))
            if c is not None:
                marks=[(135,"1"),(149,"2"),(163,"3"),(177,"4"),(190,"5"),(204,"6"),(218,"7"),(232,"8"),(246,"9")]
                gm="1/2"
                for tmark,lab in marks:
                    if c >= tmark: gm=lab
                return f"{_fmt(c)} °C ≈ Gas Mark {gm}"

        expr = t
        if low.startswith("calc "):
            expr = t[5:].strip()
        elif low.startswith("="):
            expr = t[1:].strip()
        else:
            # accetta "1+1?" / "quanto fa 1+1" / espressioni semplici
            cleaned = re.sub(r"[=?！!。\s]+$", "", t).strip()
            cleaned_low = cleaned.lower()
            for prefix in ("quanto fa ", "quanto e ", "quanto è ", "calcola ", "risultato di "):
                if cleaned_low.startswith(prefix):
                    cleaned = cleaned[len(prefix):].strip()
                    cleaned_low = cleaned.lower()
                    break
            if re.fullmatch(r"[0-9\s\+\-\*\/\%\(\)\.\,\^eEpiPIa-zA-Z_]+", cleaned) and any(c.isdigit() for c in cleaned):
                if not any(k in cleaned_low for k in ["perche", "perché", "spiega", "scrivi", "codice", "come", "what", "why", "how"]):
                    expr = cleaned
                else:
                    return None
            else:
                return None
        try:
            import ast, math
            expr = str(expr)[:200]
            allowed = {k: getattr(math, k) for k in dir(math) if not k.startswith("_")}
            allowed.update({"pi": math.pi, "e": math.e, "abs": abs, "round": round, "min": min, "max": max})
            def _eval_node(n, names):
                if isinstance(n, ast.Expression): return _eval_node(n.body, names)
                if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)): return n.value
                if isinstance(n, ast.Name) and n.id in names: return names[n.id]
                if isinstance(n, ast.UnaryOp):
                    v=_eval_node(n.operand,names)
                    return +v if isinstance(n.op, ast.UAdd) else -v
                if isinstance(n, ast.BinOp):
                    a=_eval_node(n.left,names); b=_eval_node(n.right,names)
                    ops={ast.Add:lambda x,y:x+y,ast.Sub:lambda x,y:x-y,ast.Mult:lambda x,y:x*y,ast.Div:lambda x,y:x/y,ast.Mod:lambda x,y:x%y,ast.Pow:lambda x,y:x**y,ast.FloorDiv:lambda x,y:x//y}
                    fn=ops.get(type(n.op));
                    if fn is None: raise ValueError("bad op")
                    return fn(a,b)
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in names:
                    return names[n.func.id](*[_eval_node(a,names) for a in n.args])
                if isinstance(n, (ast.Tuple, ast.List)):
                    return tuple(_eval_node(e,names) for e in n.elts) if isinstance(n, ast.Tuple) else [_eval_node(e,names) for e in n.elts]
                raise ValueError("bad node")
            node = ast.parse(expr.replace("^", "**"), mode="eval")
            allowed_nodes = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant,
                             ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod, ast.Pow,
                             ast.USub, ast.UAdd, ast.FloorDiv, ast.Call, ast.Name, ast.Load,
                             ast.Tuple, ast.List)
            for n in ast.walk(node):
                if not isinstance(n, allowed_nodes):
                    return None
                if isinstance(n, ast.Call):
                    if not isinstance(n.func, ast.Name) or n.func.id not in allowed:
                        return None
                if isinstance(n, ast.Name) and n.id not in allowed:
                    return None
            val = _eval_node(node, allowed)
            return f"{expr} = {val}"
        except Exception:
            return None

    def _chart_block_html(self, text: str) -> str:
        """Genera HTML (inline) per blocchi chart trovati nel testo."""
        import re, json, time, math, ast
        try:
            from tools.svg_chart import render_chart_svg
        except Exception:
            return ""
        src = text or ""
        specs = []
        for raw in re.findall(r"```chart\s*(\{.*?\})\s*```", src, flags=re.DOTALL):
            try:
                specs.append(json.loads(raw))
            except Exception:
                pass
        for raw in re.findall(r"```chart\s*([\s\S]*?)```", src, flags=re.DOTALL):
            raw = raw.strip()
            if raw.startswith("{"):
                continue
            labels, values = [], []
            for line in raw.splitlines():
                line = line.strip()
                if not line or line.lower().startswith("x,y"):
                    continue
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 2:
                    try:
                        labels.append(parts[0])
                        values.append(float(parts[1]))
                    except Exception:
                        continue
            if values:
                specs.append({"type":"line","title":"Chart","labels":labels,"values":values})
        m = re.search(r"```chart\s*y\s*=\s*([^\n`]+)```", src, flags=re.IGNORECASE)
        if m:
            expr = m.group(1).strip()
            try:
                labels, values = [], []
                for i in range(-10, 11):
                    x = float(i)
                    allowed = {k:getattr(math,k) for k in dir(math) if not k.startswith("_")}
                    allowed.update({"x":x,"pi":math.pi,"e":math.e})
                    expr2 = str(expr)[:120]
                    def _eval_node(n, names):
                        if isinstance(n, ast.Expression): return _eval_node(n.body, names)
                        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)): return n.value
                        if isinstance(n, ast.Name) and n.id in names: return names[n.id]
                        if isinstance(n, ast.UnaryOp):
                            v=_eval_node(n.operand,names)
                            return +v if isinstance(n.op, ast.UAdd) else -v
                        if isinstance(n, ast.BinOp):
                            a=_eval_node(n.left,names); b=_eval_node(n.right,names)
                            ops={ast.Add:lambda x,y:x+y,ast.Sub:lambda x,y:x-y,ast.Mult:lambda x,y:x*y,ast.Div:lambda x,y:x/y,ast.Mod:lambda x,y:x%y,ast.Pow:lambda x,y:x**y,ast.FloorDiv:lambda x,y:x//y}
                            fn=ops.get(type(n.op));
                            if fn is None: raise ValueError("bad op")
                            return fn(a,b)
                        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in names:
                            return names[n.func.id](*[_eval_node(a,names) for a in n.args])
                        raise ValueError("bad node")
                    node = ast.parse(expr2.replace("^","**"), mode="eval")
                    ok = True
                    for n in ast.walk(node):
                        if isinstance(n, ast.Call) and (not isinstance(n.func, ast.Name) or n.func.id not in allowed):
                            ok=False; break
                        if isinstance(n, ast.Name) and n.id not in allowed:
                            ok=False; break
                    if not ok: raise ValueError("formula non consentita")
                    y = _eval_node(node, allowed)
                    labels.append(str(i)); values.append(float(y))
                specs.append({"type":"line","title":f"y={expr}","labels":labels,"values":values})
            except Exception:
                pass
        if not specs:
            return ""
        out_dir = Path(__file__).resolve().parent.parent / "state" / "charts"
        out_dir.mkdir(parents=True, exist_ok=True)
        parts = []
        for i, spec in enumerate(specs, 1):
            try:
                svg = render_chart_svg(spec)
                out = out_dir / f"chat_chart_{int(time.time())}_{i}.svg"
                out.write_text(svg, encoding="utf-8")
                uri = out.as_uri()
                parts.append(
                    f'<div style="margin-top:8px;text-align:center;">'
                    f'<img src="{uri}" width="420" />'
                    f'<div style="font-size:11px;text-align:center;"><a href="{uri}">Apri SVG</a></div>'
                    f'</div>'
                )
            except Exception as e:
                parts.append(f"<div>⚠️ Errore grafico: {self._esc_html(str(e))}</div>")
        return "".join(parts)

    def _render_chart_blocks(self, text: str):
        """Compat: renderizza chart fuori card (fallback)."""
        html = self._chart_block_html(text)
        if html:
            self.output.append(html)

    def _on_error(self, err: str):
        self._stop_send_animation()
        self._worker = None
        model = str(getattr(self, "_pending_model", "") or self.model_combo.currentText() or self.model_combo.currentData() or "")
        meta = f"❌ {model} · errore" if model else "❌ Errore"
        self._remove_pending_bubble()
        self._append_card("ai", f"Errore: {err}", meta=meta)

    def _rate_last(self, vote: str):
        """Salva feedback utente (👍/👎) sull'ultima risposta per migliorare memoria."""
        prompt = (getattr(self, "_last_prompt", "") or "").strip()
        response = (getattr(self, "_last_response", "") or "").strip()
        if not response:
            self.output.append("⚠️ Nessuna risposta da valutare.")
            return
        rec = {
            "ts": time.time(),
            "vote": vote,
            "prompt": prompt[:2000],
            "response": response[:4000],
            "model": str(self.model_combo.currentData() or ""),
            "provider": self._provider(),
        }
        try:
            fb = Path(__file__).resolve().parent.parent / "state" / "chat_feedback.jsonl"
            fb.parent.mkdir(parents=True, exist_ok=True)
            with fb.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        except Exception as e:
            self.output.append(f"⚠️ Salvataggio feedback fallito: {e}")
            return
        # Best-effort: salva anche nelle preferenze/memoria del progetto
        try:
            from CORE.persistent_memory import record_preference
            key = f"chat_feedback_{vote}"
            val = prompt[:120]
            record_preference(key, val)
        except Exception:
            pass
        icon = "👍" if vote == "up" else "👎"
        self.output.append(f"{icon} Feedback salvato.")

    def _bubble_ui_path(self) -> Path:
        return Path(__file__).resolve().parent.parent / "state" / "chat_ui.json"

    def _load_bubble_actions_align(self) -> str:
        try:
            data = json.loads(self._bubble_ui_path().read_text(encoding="utf-8"))
            v = str(data.get("bubble_actions_align", "right"))
            return "left" if v == "left" else "right"
        except Exception:
            return "right"

    def _save_bubble_actions_align(self, value: str):
        self._bubble_actions_align = "left" if value == "left" else "right"
        self._save_chat_ui({"bubble_actions_align": self._bubble_actions_align})

    def _load_send_indicator(self) -> str:
        try:
            data = json.loads(self._bubble_ui_path().read_text(encoding="utf-8"))
            v = str(data.get("send_indicator", "hourglass"))
            return "thinking" if v == "thinking" else "hourglass"
        except Exception:
            return "hourglass"

    def _save_send_indicator(self, value: str):
        self._send_indicator = "thinking" if value == "thinking" else "hourglass"
        self._save_chat_ui({"send_indicator": self._send_indicator})

    def _save_chat_ui(self, patch: dict):
        p = self._bubble_ui_path()
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            data = {}
            if p.exists():
                data = json.loads(p.read_text(encoding="utf-8"))
            data.update(patch or {})
            p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _history_dir(self) -> Path:
        d = Path(__file__).resolve().parent.parent / "state" / "chat_history"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _new_chat(self):
        self._save_current_session()
        self._clear_chat_state()

    def _clear_chat_state(self):
        self._chat_session_id = ""
        self._history = []
        self._last_prompt = ""
        self._last_response = ""
        self._reset_chat_cards()
        self.output.clear()
        self._refresh_history_list()

    def _refresh_history_list(self):
        if not hasattr(self, "history_list"):
            return
        self.history_list.clear()
        files = sorted(self._history_dir().glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        for p in files:
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                continue
            title = str(data.get("title") or p.stem)
            ts = time.strftime("%m-%d %H:%M", time.localtime(data.get("updated_at", p.stat().st_mtime)))
            item = QListWidgetItem(f"{ts}  {title[:28]}")
            item.setData(Qt.ItemDataRole.UserRole, str(p))
            self.history_list.addItem(item)

    def _save_current_session(self):
        hist = getattr(self, "_history", None) or []
        if not hist:
            return
        if not getattr(self, "_chat_session_id", ""):
            self._chat_session_id = time.strftime("%Y%m%d_%H%M%S")
        title = ""
        for m in hist:
            if m.get("role") == "user":
                title = str(m.get("text", "")).strip().splitlines()[0][:40]
                break
        data = {"id": self._chat_session_id, "title": title or "Chat", "updated_at": time.time(), "messages": hist}
        p = self._history_dir() / f"{self._chat_session_id}.json"
        try:
            p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
        self._refresh_history_list()

    def _load_selected_history(self, item):
        p = Path(str(item.data(Qt.ItemDataRole.UserRole) or ""))
        if not p.exists():
            return
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return
        self._save_current_session()
        self._chat_session_id = str(data.get("id") or p.stem)
        self._history = list(data.get("messages") or [])
        self._reset_chat_cards()
        self.output.clear()
        self._last_prompt = ""
        self._last_response = ""
        for m in self._history:
            role = m.get("role")
            text = str(m.get("text", ""))
            if role == "user":
                self._last_prompt = text
                self._append_card("user", text, meta="Tu")
            else:
                self._last_response = text
                model = str(m.get("model") or "assistant")
                elapsed = m.get("elapsed_s")
                meta = f"🤖 {model}" + (f" · {elapsed:.2f}s" if isinstance(elapsed, (int,float)) and elapsed else "")
                chart_html = self._chart_block_html(text)
                if chart_html:
                    inner = self._esc_html(text).replace("\n", "<br>") + "<br>" + chart_html
                    self._append_card_html("ai", inner, meta=meta, plain_text=text)
                else:
                    self._append_card("ai", text, meta=meta)
        self._refresh_history_list()

    def _show_history_context_menu(self, pos):
        item = self.history_list.itemAt(pos) if hasattr(self, "history_list") else None
        if item is None:
            return
        menu = QMenu(self)
        delete_action = menu.addAction("🗑️ Elimina chat")
        delete_action.triggered.connect(
            lambda _checked=False, it=item: self._delete_history_item(it))
        menu.exec(self.history_list.viewport().mapToGlobal(pos))

    def _delete_history_item(self, item):
        if item is None:
            return
        p = Path(str(item.data(Qt.ItemDataRole.UserRole) or ""))
        try:
            if p.exists():
                p.unlink()
        except Exception:
            return
        if p.stem == getattr(self, "_chat_session_id", ""):
            self._clear_chat_state()
        else:
            self._refresh_history_list()

    def _rag_test(self):
        from PyQt6.QtWidgets import QInputDialog, QMessageBox
        q, ok = QInputDialog.getText(self, "RAG test", "Query da cercare nei documenti indicizzati:")
        q = (q or "").strip()
        if not ok or not q:
            return
        try:
            from CORE.rag_store import search
            hits = search(q, k=5)
        except Exception as e:
            QMessageBox.warning(self, "RAG test", f"Errore ricerca: {e}")
            return
        if not hits:
            self.output.append(f"🔎 RAG test: nessun risultato per '{q}'")
            return
        lines = [f"🔎 RAG test: '{q}' (top {len(hits)})"]
        for i, h in enumerate(hits, 1):
            name = str(h.get("doc_name") or h.get("name") or "?")
            score = h.get("score")
            chunk = str(h.get("chunk") or h.get("text") or "")[:220].replace("\n"," ")
            lines.append(f"{i}. {name} | score={score}\n   {chunk}")
        self.output.append("\n".join(lines))

    def _stop_generation(self):
        w = getattr(self, "_worker", None)
        if w is None:
            self.stop_btn.setEnabled(False)
            return
        try:
            w.requestInterruption()
        except Exception:
            pass
        try:
            w.terminate()
        except Exception:
            pass
        self._worker = None
        self._stop_send_animation()
        self._remove_pending_bubble()
        model = str(getattr(self, "_pending_model", "") or "")
        meta = f"⏹ {model} · fermato" if model else "⏹ Fermato"
        self._append_card("ai", "Generazione fermata.", meta=meta)

    def _export_history(self):
        from PyQt6.QtWidgets import QMessageBox, QFileDialog
        if not getattr(self, "_history", None):
            QMessageBox.information(self, "Export chat", "Nessuna cronologia da esportare.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Esporta cronologia chat", "chat_export.md", "Markdown (*.md);;JSON (*.json)")
        if not path:
            return
        try:
            p = Path(path)
            if p.suffix.lower() == ".json":
                p.write_text(json.dumps(self._history, indent=2, ensure_ascii=False), encoding="utf-8")
            else:
                lines = ["# Chat export", ""]
                for m in self._history:
                    role = "User" if m.get("role") == "user" else "Assistant"
                    ts = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(m.get("ts", time.time())))
                    model = m.get("model", "")
                    lines.append(f"## {role} ({ts}) {model}")
                    lines.append("")
                    lines.append(str(m.get("text", "")))
                    lines.append("")
                p.write_text("\n".join(lines), encoding="utf-8")
            self.output.append(f"💾 Cronologia esportata: {p}")
        except Exception as e:
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.warning(self, "Export chat", f"Errore export: {e}")

    def _resolve_card(self, role: str, card_id: str = ""):
        cards = getattr(self, "_chat_cards", {})
        if card_id and card_id in cards:
            return cards[card_id], card_id
        for cid in reversed(list(cards)):
            if cards[cid].get("role") == role:
                return cards[cid], cid
        return None, card_id

    def _card_text(self, role: str, card_id: str) -> str:
        card = getattr(self, "_chat_cards", {}).get(card_id) if card_id else None
        if card is not None:
            return str(card.get("text", ""))
        return (self._last_prompt if role == "user" else self._last_response) or ""

    def _copy_to_clipboard(self, txt: str) -> bool:
        ok = False
        try:
            from PyQt6.QtWidgets import QApplication
            cb = QApplication.clipboard()
            cb.setText(txt)
            try:
                from PyQt6.QtGui import QClipboard
                if cb.supportsSelection():
                    cb.setText(txt, QClipboard.Mode.Selection)
            except Exception:
                pass
            ok = True
        except Exception:
            pass
        if not ok:
            try:
                import subprocess, shutil
                if shutil.which("wl-copy"):
                    subprocess.run(["wl-copy"], input=txt.encode("utf-8"), check=False, timeout=5)
                    ok = True
                elif shutil.which("xclip"):
                    subprocess.run(["xclip", "-selection", "clipboard"], input=txt.encode("utf-8"), check=False, timeout=5)
                    ok = True
            except Exception:
                pass
        return ok

    def _show_copied_state(self, card_id: str) -> None:
        self._copied_cards.add(card_id)
        self._render_card_actions(card_id)
        old = self._copy_timers.pop(card_id, None)
        if old is not None:
            old.stop()
            old.deleteLater()
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.setInterval(COPY_FEEDBACK_MS)
        timer.timeout.connect(lambda cid=card_id: self._reset_copied_label(cid))
        self._copy_timers[card_id] = timer
        timer.start()

    def _reset_copied_label(self, card_id: str) -> None:
        self._copied_cards.discard(card_id)
        timer = self._copy_timers.pop(card_id, None)
        if timer is not None:
            timer.stop()
            timer.deleteLater()
        self._render_card_actions(card_id)

    def _on_chat_anchor(self, url):
        try:
            u = url.toString()
        except Exception:
            u = str(url)
        if u.startswith("act:"):
            parts = u.split(":")
            action = parts[1] if len(parts) > 1 else ""
            role = parts[2] if len(parts) > 2 else ""
            card_id = parts[3] if len(parts) > 3 else ""
            if action == "read":
                _card, resolved_id = self._resolve_card(role, card_id)
                card_id = resolved_id or card_id
                txt = self._card_text(role, card_id).strip()
                if not txt:
                    self._append_status("⚠️ Nessun testo da leggere.", role=role)
                    return
                self._start_tts(card_id, role, txt)
                return
            if action == "pause":
                self._toggle_tts_pause(card_id)
                return
            if action == "stop":
                self._stop_tts()
                return
            if action == "copy":
                _card, resolved_id = self._resolve_card(role, card_id)
                card_id = resolved_id or card_id
                txt = self._card_text(role, card_id).strip()
                if not txt:
                    self._append_status("⚠️ Nessun testo da copiare.", role=role)
                    return
                if not self._copy_to_clipboard(txt):
                    self._append_status("⚠️ Copia fallita.", role=role)
                    return
                if card_id:
                    self._show_copied_state(card_id)
                return
            if action == "up":
                self._rate_last("up")
                return
            if action == "down":
                self._rate_last("down")
                return
            return
        # link esterni/file (es. SVG)
        try:
            from PyQt6.QtGui import QDesktopServices
            QDesktopServices.openUrl(url)
        except Exception:
            pass

    def _get_qt_tts(self):
        tts = getattr(self, "_tts", None)
        if tts is not None:
            return tts
        try:
            from PyQt6.QtTextToSpeech import QTextToSpeech
            engines = QTextToSpeech.availableEngines()
            if not engines:
                return None
            if "speechd" in engines:
                tts = QTextToSpeech("speechd", self)
            else:
                real = [e for e in engines if e.lower() != "mock"]
                if not real:
                    return None
                tts = QTextToSpeech(real[0], self)
            tts.stateChanged.connect(self._on_qt_tts_state_changed)
            self._tts = tts
            return tts
        except Exception:
            return None

    def _start_cli_tts(self, text: str) -> bool:
        try:
            import shutil, subprocess
            if shutil.which("espeak-ng"):
                self._tts_proc = subprocess.Popen(["espeak-ng", text[:4000]])
                self._tts_backend = "proc"
                return True
            if shutil.which("spd-say"):
                self._tts_proc = subprocess.Popen(["spd-say", "-w", text[:4000]])
                self._tts_backend = "spd"
                return True
        except Exception:
            self._tts_proc = None
            self._tts_backend = ""
        return False

    def _start_tts(self, card_id: str, role: str, text: str):
        if getattr(self, "_tts_card_id", ""):
            self._stop_tts()
        self._tts_card_id = card_id
        self._tts_role = role
        self._tts_text = text
        self._tts_state = "playing"
        self._tts_backend = ""
        self._tts_qt_went_active = False
        self._tts_qt_pause_pending = False
        self._tts_qt_pause_sent = False
        self._tts_qt_resume_pending = False
        started = False
        tts = self._get_qt_tts()
        if tts is not None:
            self._tts = tts
            try:
                from PyQt6.QtTextToSpeech import QTextToSpeech
                self._tts_backend = "qt"
                tts.say(text[:4000])
                if tts.state() == QTextToSpeech.State.Error:
                    raise RuntimeError("tts error")
                if tts.state() in (QTextToSpeech.State.Speaking,
                                   QTextToSpeech.State.Synthesizing,
                                   QTextToSpeech.State.Paused):
                    self._tts_qt_went_active = True
                started = True
            except Exception:
                self._tts_backend = ""
                started = False
        if not started:
            self._tts_card_id = card_id
            self._tts_role = role
            self._tts_text = text
            self._tts_state = "playing"
            self._tts_qt_went_active = False
            started = self._start_cli_tts(text)
        if not started:
            self._tts_card_id = ""
            self._tts_role = ""
            self._tts_text = ""
            self._tts_state = "idle"
            self._append_status("⚠️ Sintesi vocale non disponibile.", role=role)
            return
        self._tts_monitor.start()
        if card_id:
            self._render_card_actions(card_id)

    def _poll_tts(self):
        if (getattr(self, "_tts_state", "idle") == "idle"
                or not getattr(self, "_tts_card_id", "")):
            timer = getattr(self, "_tts_monitor", None)
            if timer is not None:
                timer.stop()
            return
        if getattr(self, "_tts_state", "") == "paused":
            return
        if getattr(self, "_tts_backend", "") in ("proc", "spd"):
            proc = getattr(self, "_tts_proc", None)
            if proc is None or proc.poll() is not None:
                self._finish_tts_session()

    def _on_qt_tts_state_changed(self, state):
        try:
            from PyQt6.QtTextToSpeech import QTextToSpeech
        except Exception:
            return
        if (getattr(self, "_tts_backend", "") != "qt"
                or not getattr(self, "_tts_card_id", "")):
            return
        if state == QTextToSpeech.State.Error:
            role = getattr(self, "_tts_role", "")
            self._finish_tts_session()
            self._append_status("⚠️ Sintesi vocale non disponibile.", role=role)
            return
        if state in (QTextToSpeech.State.Speaking,
                     QTextToSpeech.State.Synthesizing):
            self._tts_qt_went_active = True
            if (self._tts_state == "paused"
                    and self._tts_qt_pause_pending):
                self._tts_qt_pause_pending = False
                self._tts_qt_pause_sent = True
                try:
                    self._tts.pause()
                except Exception:
                    pass
            elif (self._tts_state == "playing"
                    and not self._tts_qt_pause_sent):
                self._tts_qt_resume_pending = False
            return
        if state == QTextToSpeech.State.Paused:
            self._tts_qt_went_active = True
            self._tts_qt_pause_sent = False
            if (self._tts_state == "playing"
                    and self._tts_qt_resume_pending):
                self._tts_qt_resume_pending = False
                try:
                    self._tts.resume()
                except Exception:
                    pass
            return
        if (state == QTextToSpeech.State.Ready
                and self._tts_qt_went_active):
            self._finish_tts_session()

    def _toggle_tts_pause(self, card_id: str = ""):
        if not getattr(self, "_tts_card_id", ""):
            return
        if card_id and card_id != self._tts_card_id:
            return
        state = getattr(self, "_tts_state", "idle")
        backend = getattr(self, "_tts_backend", "")
        if state == "playing":
            self._tts_state = "paused"
            self._tts_qt_pause_pending = False
            self._tts_qt_pause_sent = False
            self._tts_qt_resume_pending = False
            if backend == "qt":
                tts = getattr(self, "_tts", None)
                try:
                    from PyQt6.QtTextToSpeech import QTextToSpeech
                    if tts is not None and tts.state() in (
                            QTextToSpeech.State.Speaking,
                            QTextToSpeech.State.Synthesizing):
                        tts.pause()
                        self._tts_qt_pause_sent = True
                    elif (tts is not None
                          and tts.state() != QTextToSpeech.State.Paused):
                        self._tts_qt_pause_pending = True
                except Exception:
                    pass
            elif backend == "proc":
                proc = getattr(self, "_tts_proc", None)
                try:
                    import os, signal
                    if proc is not None and proc.poll() is None:
                        os.kill(proc.pid, signal.SIGSTOP)
                except Exception:
                    pass
            elif backend == "spd":
                self._stop_spd_say()
        elif state == "paused":
            self._tts_state = "playing"
            self._tts_qt_pause_pending = False
            self._tts_qt_resume_pending = False
            if backend == "qt":
                tts = getattr(self, "_tts", None)
                try:
                    from PyQt6.QtTextToSpeech import QTextToSpeech
                    if (tts is not None
                            and tts.state() == QTextToSpeech.State.Paused):
                        tts.resume()
                        self._tts_qt_pause_sent = False
                    elif (tts is not None and (
                            tts.state() not in (
                                QTextToSpeech.State.Speaking,
                                QTextToSpeech.State.Synthesizing)
                            or self._tts_qt_pause_sent)):
                        self._tts_qt_resume_pending = True
                except Exception:
                    pass
            elif backend == "proc":
                proc = getattr(self, "_tts_proc", None)
                try:
                    import os, signal
                    if proc is not None and proc.poll() is None:
                        os.kill(proc.pid, signal.SIGCONT)
                except Exception:
                    pass
            elif backend == "spd":
                self._resume_spd_say()
        else:
            return
        if self._tts_card_id:
            self._render_card_actions(self._tts_card_id)

    def _finish_tts_session(self):
        card_id = getattr(self, "_tts_card_id", "")
        timer = getattr(self, "_tts_monitor", None)
        if timer is not None:
            timer.stop()
        self._tts_state = "idle"
        self._tts_card_id = ""
        self._tts_role = ""
        self._tts_backend = ""
        self._tts_text = ""
        self._tts_proc = None
        self._tts_qt_went_active = False
        self._tts_qt_pause_pending = False
        self._tts_qt_pause_sent = False
        self._tts_qt_resume_pending = False
        if card_id:
            self._render_card_actions(card_id)

    def _stop_spd_say(self):
        p = getattr(self, "_tts_proc", None)
        if p is not None:
            try:
                p.terminate()
            except Exception:
                pass
            self._tts_proc = None
        try:
            import shutil, subprocess
            if shutil.which("spd-say"):
                subprocess.run(["spd-say", "-S"], check=False, timeout=3)
        except Exception:
            pass

    def _resume_spd_say(self):
        text = getattr(self, "_tts_text", "")
        try:
            import shutil, subprocess
            if not text or not shutil.which("spd-say"):
                self._finish_tts_session()
                return
            self._tts_proc = subprocess.Popen(["spd-say", "-w", text[:4000]])
        except Exception:
            self._finish_tts_session()

    def _stop_tts(self, role: str = ""):
        active_card = getattr(self, "_tts_card_id", "")
        backend = getattr(self, "_tts_backend", "")
        timer = getattr(self, "_tts_monitor", None)
        if timer is not None:
            timer.stop()
        paused = getattr(self, "_tts_state", "") == "paused"
        self._tts_state = "idle"
        self._tts_card_id = ""
        self._tts_role = ""
        self._tts_backend = ""
        self._tts_text = ""
        self._tts_qt_went_active = False
        self._tts_qt_pause_pending = False
        self._tts_qt_pause_sent = False
        self._tts_qt_resume_pending = False
        try:
            p = getattr(self, "_tts_proc", None)
            if p is not None:
                if paused:
                    try:
                        import os, signal
                        os.kill(p.pid, signal.SIGCONT)
                    except Exception:
                        pass
                try:
                    p.terminate()
                    try:
                        p.wait(timeout=0.2)
                    except Exception:
                        pass
                except Exception:
                    pass
                self._tts_proc = None
        except Exception:
            self._tts_proc = None
        if backend == "qt":
            try:
                tts = getattr(self, "_tts", None)
                if tts is not None:
                    tts.stop()
            except Exception:
                pass
        try:
            import shutil, subprocess
            if shutil.which("spd-say"):
                subprocess.run(["spd-say", "-S"], check=False, timeout=3)
        except Exception:
            pass
        if active_card:
            self._render_card_actions(active_card)

    def _reset_chat_cards(self):
        self._stop_tts()
        for timer in list(getattr(self, "_copy_timers", {}).values()):
            timer.stop()
            timer.deleteLater()
        self._copy_timers = {}
        self._copied_cards = set()
        self._chat_cards = {}
        self._chat_card_seq = 0

    def _clear(self):
        self._reset_chat_cards()
        self.output.clear()
        self._history = []
        self._last_prompt = ""
        self._last_response = ""

    def refresh_models(self) -> None:
        """Ricarica l'elenco modelli (utile dopo un 'ollama pull')."""
        self._reload_models()
