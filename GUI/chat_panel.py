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

from PyQt6.QtCore import Qt, QThread, pyqtSignal, QRectF, QPointF
from PyQt6.QtGui import QPainter, QColor, QTextCursor
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QPushButton, QTextBrowser, QVBoxLayout,
    QWidget, QSplitter, QFrame,
)

from CORE import auto_skill
from CORE import auto_tool
from CORE import chat_context as chat_ctx
from CORE import cloud_client as cc
from GUI.panel_kit import make_button

SOURCE_OLLAMA = "ollama"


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

    def mark_blocks_from(self, start_pos: int, role: str):
        state = self.ROLE_USER if role == "user" else self.ROLE_AI
        doc = self.document()
        block = doc.findBlock(start_pos)
        if not block.isValid():
            block = doc.lastBlock()
        view_w = max(300, self.viewport().width())
        # bolle stile WhatsApp: non a tutta larghezza
        if role == "user":
            left_margin = view_w * 0.35
            right_margin = 10.0
        else:
            left_margin = 10.0
            right_margin = view_w * 0.35
        while block.isValid():
            block.setUserState(state)
            fmt = block.blockFormat()
            fmt.setLeftMargin(left_margin)
            fmt.setRightMargin(right_margin)
            fmt.setTopMargin(2)
            fmt.setBottomMargin(2)
            cursor = QTextCursor(block)
            cursor.setBlockFormat(fmt)
            block = block.next()
        self.viewport().update()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        layout = self.document().documentLayout()
        offset = QPointF(0, -float(self.verticalScrollBar().value()))
        doc = self.document()
        block = doc.begin()
        groups = []
        cur_role = None
        cur_rect = None
        while block.isValid():
            role = block.userState()
            if role in (self.ROLE_USER, self.ROLE_AI):
                br = layout.blockBoundingRect(block).translated(offset)
                if block.isVisible() and br.isValid() and br.width() > 0:
                    fr = QRectF(br)
                    if cur_role == role and cur_rect is not None:
                        cur_rect = cur_rect.united(fr)
                    else:
                        if cur_role is not None and cur_rect is not None:
                            groups.append((cur_role, cur_rect))
                        cur_role = role
                        cur_rect = QRectF(fr)
            else:
                if cur_role is not None and cur_rect is not None:
                    groups.append((cur_role, cur_rect))
                cur_role = None
                cur_rect = None
            block = block.next()
        if cur_role is not None and cur_rect is not None:
            groups.append((cur_role, cur_rect))

        view_w = float(self.viewport().width())
        for role, rect in groups:
            # usa il rettangolo reale del contenuto, con piccolo margine
            left = max(4.0, rect.left() - 4.0)
            right = min(view_w - 4.0, rect.right() + 4.0)
            top = rect.top() + 1.0
            bottom = rect.bottom() - 1.0
            draw_rect = QRectF(left, top, max(40.0, right - left), max(20.0, bottom - top))
            if role == self.ROLE_USER:
                bg = QColor(59, 130, 246, 22)
                border = QColor(59, 130, 246, 80)
            else:
                bg = QColor(148, 163, 184, 18)
                border = QColor(148, 163, 184, 75)
            painter.setPen(border)
            painter.setBrush(bg)
            painter.drawRoundedRect(draw_rect, 12, 12)
        painter.end()


class _TranscribeWorker(QThread):
    done = pyqtSignal(str)
    error = pyqtSignal(str)

    def __init__(self, path: str):
        super().__init__()
        self.path = path

    def run(self):
        # 1) faster_whisper
        try:
            from faster_whisper import WhisperModel
            model = WhisperModel("tiny", device="cpu", compute_type="int8")
            segments, _info = model.transcribe(self.path, beam_size=1)
            text = " ".join((seg.text or "").strip() for seg in segments).strip()
            if text:
                self.done.emit(text)
                return
        except Exception:
            pass
        # 2) vosk (richiede modello locale)
        try:
            import json as _json, wave
            from vosk import Model, KaldiRecognizer
            model_path = Path.home() / ".cache" / "vosk" / "model"
            if not model_path.exists():
                raise RuntimeError("modello Vosk non trovato in ~/.cache/vosk/model")
            wf = wave.open(self.path, "rb")
            rec = KaldiRecognizer(Model(str(model_path)), wf.getframerate())
            parts = []
            while True:
                data = wf.readframes(4000)
                if len(data) == 0:
                    break
                if rec.AcceptWaveform(data):
                    parts.append(_json.loads(rec.Result()).get("text", ""))
            parts.append(_json.loads(rec.FinalResult()).get("text", ""))
            text = " ".join(p for p in parts if p).strip()
            if text:
                self.done.emit(text)
                return
        except Exception:
            pass
        self.error.emit("Nessun backend STT disponibile (installa faster_whisper nel venv della GUI o configura Vosk).")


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
        title = QLabel("Cronologia chat")
        title.setStyleSheet("font-weight:700;")
        left_layout.addWidget(title)
        self.history_list = QListWidget()
        self.history_list.itemClicked.connect(self._load_selected_history)
        left_layout.addWidget(self.history_list, 1)
        hrow = QHBoxLayout()
        self.new_chat_btn = QPushButton("Nuova")
        self.new_chat_btn.clicked.connect(self._new_chat)
        hrow.addWidget(self.new_chat_btn)
        self.del_chat_btn = QPushButton("Elimina")
        self.del_chat_btn.clicked.connect(self._delete_selected_history)
        hrow.addWidget(self.del_chat_btn)
        left_layout.addLayout(hrow)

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
        outer.addLayout(row)

    def _build_model_row(self, outer):
        row = QHBoxLayout()
        row.setSpacing(8)
        self.refresh_btn = make_button(
            "🔄 Ricarica", tooltip="Ricarica l'elenco modelli", callback=self._reload_models)
        row.addWidget(self.refresh_btn)
        self.context_toggle_btn = QPushButton("🧰")
        self.context_toggle_btn.setCheckable(True)
        self.context_toggle_btn.setChecked(False)
        self.context_toggle_btn.setToolTip("Mostra/nascondi Tools e Skill")
        row.addWidget(self.context_toggle_btn)
        self.clear_btn = QPushButton("🧹 Pulisci")
        self.clear_btn.clicked.connect(self._clear)
        row.addWidget(self.clear_btn)
        self.plan_btn = QPushButton("📋 Piano")
        self.plan_btn.setToolTip("Mostra il piano/todo agente (state/agent_plan.json)")
        self.plan_btn.clicked.connect(self._show_plan)
        row.addWidget(self.plan_btn)
        self.export_btn = QPushButton("💾 Export")
        self.export_btn.setToolTip("Esporta cronologia chat (MD/JSON)")
        self.export_btn.clicked.connect(self._export_history)
        row.addWidget(self.export_btn)
        self.rag_test_btn = QPushButton("🔎 RAG test")
        self.rag_test_btn.setToolTip("Testa ricerca RAG (query/score/chunk)")
        self.rag_test_btn.clicked.connect(self._rag_test)
        row.addWidget(self.rag_test_btn)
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
        self.context_toggle_btn.toggled.connect(self._toggle_context_section)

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

    def _build_chat_area(self, outer):
        self.system_input = QLineEdit()
        self.system_input.setPlaceholderText("System prompt (opzionale)")
        outer.addWidget(self.system_input)
        self.output = ChatBubbleBrowser()
        self.output.setOpenExternalLinks(False)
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
        row = QHBoxLayout()
        row.setSpacing(8)
        self.input_field = QLineEdit()
        self.input_field.setPlaceholderText(
            "Prompt (Enter). Zero-token: 2+2, /ts, /uuid, /hash, /b64e, /b64d, /json, /len, /upper, /lower, /slug, /lorem, /regex, /unit")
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
        self.thumb_up_btn = QPushButton("👍")
        self.thumb_up_btn.setToolTip("Segna risposta come corretta/utile")
        self.thumb_up_btn.clicked.connect(lambda: self._rate_last("up"))
        row.addWidget(self.thumb_up_btn)
        self.thumb_down_btn = QPushButton("👎")
        self.thumb_down_btn.setToolTip("Segna risposta come sbagliata")
        self.thumb_down_btn.clicked.connect(lambda: self._rate_last("down"))
        row.addWidget(self.thumb_down_btn)
        outer.addLayout(row)
        self._attachments_label = QLabel("")
        self._attachments_label.setStyleSheet("color: #64748b; font-size: 11px;")
        self._attachments_label.setWordWrap(True)
        outer.addWidget(self._attachments_label)
        self._audio_file = None
        self._recorder = None
        self._recording = False
        self._update_auto_previews()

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
            self._append_card_html("ai", content, meta="📈 Grafico diretto · 0 token · 0.00s")
            self._history.append({"role":"assistant","text":chart["text"] + "\n" + chart["block"],"ts":time.time(),"model":"direct-chart","elapsed_s":0})
            self._save_current_session()
            return

        self.send_btn.setEnabled(False)
        if hasattr(self, "stop_btn"):
            self.stop_btn.setEnabled(True)
        self._append_status("⏳ Generazione in corso...")
        system = self.system_input.text().strip()
        tools = list(self._selected_tools())
        skills = list(self._selected_skills())
        if self.auto_skill_cb.isChecked():
            auto_names = [n for n in auto_skill.detect_names(prompt)
                          if n not in skills]
            if auto_names:
                skills.extend(auto_names)
                self.output.append(
                    "🧠 Auto-skill: " + ", ".join(auto_names))
        if self.auto_tool_cb.isChecked():
            auto_names = [n for n in auto_tool.detect_names(prompt)
                          if n not in tools]
            if auto_names:
                tools.extend(auto_names)
                self.output.append(
                    "🛠️ Auto-tool: " + ", ".join(auto_names))
        context = chat_ctx.build_context(tools, skills)
        if context:
            system = f"{system}\n\n{context}".strip() if system else context
            self.output.append(
                f"🧰 Contesto: {len(tools)} tool · {len(skills)} skill")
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
        self.send_btn.setEnabled(True)
        if hasattr(self, "stop_btn"):
            self.stop_btn.setEnabled(False)
        self._worker = None
        self._last_response = response
        model = str(self.model_combo.currentText() or self.model_combo.currentData() or "")
        meta = f"🤖 {model} · {elapsed:.2f}s"
        chart_html = self._chart_block_html(response)
        if chart_html:
            inner = self._esc_html(response).replace("\n", "<br>") + "<br>" + chart_html
            self._append_card_html("ai", inner, meta=meta)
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

    def _append_card(self, role: str, text: str, meta: str = ""):
        safe = self._esc_html(text).replace("\n", "<br>")
        self._append_card_html(role, safe, meta=meta)

    def _append_card_html(self, role: str, inner_html: str, meta: str = ""):
        meta_html = self._esc_html(meta)
        align_btns = getattr(self, "_bubble_actions_align", "right")
        ta = "right" if align_btns == "right" else "left"
        actions = (
            f'<a href="act:read:{role}">Leggi/Ferma</a> · '
            f'<a href="act:copy:{role}">Copia</a> · '
            f'<a href="act:up:{role}">👍</a> · '
            f'<a href="act:down:{role}">👎</a>'
        )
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
        html = f"""
<table width="100%" cellspacing="0" cellpadding="10">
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
</table>"""
        start_pos = self.output.document().characterCount()
        self.output.append(html)
        if hasattr(self.output, "mark_blocks_from"):
            self.output.mark_blocks_from(max(0, start_pos - 1), role)
        self.output.append("")

    def _esc_html(self, s: str) -> str:
        return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))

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
                "/json {\"a\":1} | /len testo\n"
                "/upper testo | /lower testo | /slug testo\n"
                "/lorem 30 | /regex pattern ::: testo\n"
                "/unit 10 km to mi"
            )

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
            allowed = {k: getattr(math, k) for k in dir(math) if not k.startswith("_")}
            allowed.update({"pi": math.pi, "e": math.e, "abs": abs, "round": round, "min": min, "max": max})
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
            val = eval(compile(node, "<chat-calc>", "eval"), {"__builtins__": {}}, allowed)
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
                    node = ast.parse(expr.replace("^","**"), mode="eval")
                    ok = True
                    for n in ast.walk(node):
                        if isinstance(n, ast.Call) and (not isinstance(n.func, ast.Name) or n.func.id not in allowed):
                            ok=False; break
                        if isinstance(n, ast.Name) and n.id not in allowed:
                            ok=False; break
                    if not ok: raise ValueError("formula non consentita")
                    y = eval(compile(node,"<chart>","eval"),{"__builtins__":{}},allowed)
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
        self.send_btn.setEnabled(True)
        if hasattr(self, "stop_btn"):
            self.stop_btn.setEnabled(False)
        self._worker = None
        self._append_card("ai", f"Errore: {err}", meta="❌ Errore")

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
        p = self._bubble_ui_path()
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            data = {}
            if p.exists():
                data = json.loads(p.read_text(encoding="utf-8"))
            data["bubble_actions_align"] = self._bubble_actions_align
            p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _history_dir(self) -> Path:
        d = Path(__file__).resolve().parent.parent / "state" / "chat_history"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _new_chat(self):
        self._save_current_session()
        self._chat_session_id = ""
        self._history = []
        self._last_prompt = ""
        self._last_response = ""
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
                    self._append_card_html("ai", inner, meta=meta)
                else:
                    self._append_card("ai", text, meta=meta)
        self._refresh_history_list()

    def _delete_selected_history(self):
        item = self.history_list.currentItem() if hasattr(self, "history_list") else None
        if not item:
            return
        p = Path(str(item.data(Qt.ItemDataRole.UserRole) or ""))
        try:
            if p.exists():
                p.unlink()
        except Exception:
            return
        if p.stem == getattr(self, "_chat_session_id", ""):
            self._new_chat()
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
        self.send_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self._append_status("⏹ Generazione fermata.")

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

    def _on_chat_anchor(self, url):
        try:
            u = url.toString()
        except Exception:
            u = str(url)
        if u.startswith("act:read:"):
            role = u.split(":")[-1]
            # toggle: se sta leggendo, ferma
            if getattr(self, "_tts_playing", False):
                self._stop_tts(role=getattr(self, "_tts_role", role))
                return
            txt = (self._last_prompt if role == "user" else self._last_response) or ""
            txt = txt.strip()
            if not txt:
                self._append_status("⚠️ Nessun testo da leggere.", role=role)
                return
            self._append_status("🔊 Lettura in corso... (clicca Leggi/Ferma per fermare)", role=role)
            self._tts_playing = True
            self._tts_role = role
            try:
                import shutil, subprocess
                if shutil.which("spd-say"):
                    self._tts_proc = subprocess.Popen(["spd-say", txt[:4000]])
                    return
                if shutil.which("espeak-ng"):
                    self._tts_proc = subprocess.Popen(["espeak-ng", txt[:4000]])
                    return
            except Exception:
                pass
            try:
                from PyQt6.QtTextToSpeech import QTextToSpeech
                if not hasattr(self, "_tts") or self._tts is None:
                    self._tts = QTextToSpeech(self)
                self._tts.say(txt[:4000])
            except Exception:
                self._tts_playing = False
                self._append_status("⚠️ Sintesi vocale non disponibile.", role=role)
            return
        if u.startswith("act:copy:"):
            role = u.split(":")[-1]
            txt = (self._last_prompt if role == "user" else self._last_response) or ""
            txt = txt.strip()
            if not txt:
                self._append_status("⚠️ Nessun testo da copiare.", role=role)
                return
            self._append_status("📋 Copia in corso...", role=role)
            ok = False
            try:
                from PyQt6.QtWidgets import QApplication
                cb = QApplication.clipboard()
                cb.setText(txt)
                try:
                    from PyQt6.QtGui import QClipboard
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
                        subprocess.run(["wl-copy"], input=txt.encode("utf-8"), check=False)
                        ok = True
                    elif shutil.which("xclip"):
                        subprocess.run(["xclip", "-selection", "clipboard"], input=txt.encode("utf-8"), check=False)
                        ok = True
                except Exception:
                    pass
            self._append_status("📋 Testo copiato negli appunti." if ok else "⚠️ Copia fallita.", role=role)
            return
        if u.startswith("act:up:"):
            self._rate_last("up")
            return
        if u.startswith("act:down:"):
            self._rate_last("down")
            return
        # link esterni/file (es. SVG)
        try:
            from PyQt6.QtGui import QDesktopServices
            QDesktopServices.openUrl(url)
        except Exception:
            pass

    def _stop_tts(self, role: str = ""):
        self._tts_playing = False
        try:
            p = getattr(self, "_tts_proc", None)
            if p is not None:
                p.terminate()
                self._tts_proc = None
        except Exception:
            pass
        try:
            tts = getattr(self, "_tts", None)
            if tts is not None:
                tts.stop()
        except Exception:
            pass
        try:
            import subprocess, shutil
            if shutil.which("spd-say"):
                subprocess.run(["spd-say", "-S"], check=False)
        except Exception:
            pass
        self._append_status("🔇 Lettura vocale fermata.", role=role)

    def _clear(self):
        self.output.clear()
        self._history = []
        self._last_prompt = ""
        self._last_response = ""

    def _show_plan(self):
        try:
            from pathlib import Path as _Path
            import json as _json
            plan_path = _Path(__file__).resolve().parent.parent / "state" / "agent_plan.json"
            if not plan_path.exists():
                self.output.append("\n📋 Piano agente: (vuoto)")
                return
            data = _json.loads(plan_path.read_text(encoding="utf-8"))
            items = data.get("items", []) if isinstance(data, dict) else []
            if not items:
                self.output.append("\n📋 Piano agente: (vuoto)")
                return
            lines = ["\n📋 Piano agente:"]
            for i, it in enumerate(items, 1):
                if isinstance(it, dict):
                    status = it.get("status", "todo")
                    text = it.get("text", "")
                else:
                    status, text = "todo", str(it)
                lines.append(f"{i}. [{status}] {text}")
            self.output.append("\n".join(lines))
        except Exception as e:
            self.output.append(f"\n⚠️ Piano non leggibile: {e}")

    def refresh_models(self) -> None:
        """Ricarica l'elenco modelli (utile dopo un 'ollama pull')."""
        self._reload_models()
