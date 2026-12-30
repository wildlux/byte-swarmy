"""GUI/cc_shell.py — Shell della finestra: toolbar, command bar, menu, overlay.

Estratto da GUI/control_center.py (R3): metodi della classe ControlCenter
che costruiscono e gestiscono la "cornice" della finestra (menu ☰, credits,
barra comandi, tab progetti, chrome dei tab). Mixin: nessun cambiamento di
comportamento, i metodi restano sullo stesso oggetto ControlCenter.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from PyQt6 import QtWidgets
from PyQt6.QtCore import Qt, QModelIndex
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu, QProgressBar,
    QPushButton, QWidget, QWidgetAction, QComboBox,
)

from GUI.credits_overlay import CreditsOverlay
from GUI.device_panel import DevicePanel
from GUI.project_tab_bar import ProjectTabBar

BASE_DIR = Path(__file__).parent.parent.resolve()


class ShellMixin:
    def _attach_cmd_file(self):
        from PyQt6.QtWidgets import QFileDialog
        files, _ = QFileDialog.getOpenFileNames(
            self, "Allega file (invia al RAG)",
            "",
            "Tutti i file (*);;Immagini (*.png *.jpg *.jpeg *.gif *.webp *.bmp);;"
            "Video (*.mp4 *.mkv *.avi *.mov);;Audio (*.mp3 *.wav *.ogg *.m4a);;"
            "Documenti (*.pdf *.md *.txt *.docx *.odt *.csv *.json *.xml)")
        if not files:
            return
        ok, errs = [], []
        for f in files:
            try:
                from CORE.rag_store import ingest
                meta = ingest(f)
                ok.append(meta.name)
            except Exception as e:
                errs.append(f"{Path(f).name}: {e}")
        msg = ""
        if ok:
            msg += "📚 Ingest RAG: " + ", ".join(ok)
        if errs:
            msg += (" | " if msg else "") + "⚠️ " + " | ".join(errs)
        if hasattr(self, "log_viewer"):
            try:
                self.log_viewer.append(msg)
            except Exception:
                pass
        if hasattr(self, "cmd_input"):
            self.cmd_input.setPlaceholderText(msg[:120] if msg else self.cmd_input.placeholderText())

    def _toggle_cmd_record(self):
        if getattr(self, "_cmd_recording", False):
            self._stop_cmd_record()
        else:
            self._start_cmd_record()

    def _start_cmd_record(self):
        try:
            from PyQt6.QtMultimedia import QAudioInput, QMediaCaptureSession, QMediaRecorder
            from PyQt6.QtCore import QUrl
        except Exception as e:
            if hasattr(self, "log_viewer"):
                self.log_viewer.append(f"⚠️ Registrazione non disponibile: {e}")
            return
        try:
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
            self.record_cmd_btn.setText("⏹️ Stop")
        except Exception as e:
            self._cmd_recording = False
            if hasattr(self, "log_viewer"):
                self.log_viewer.append(f"⚠️ Errore registrazione: {e}")

    def _stop_cmd_record(self):
        audio = None
        try:
            if getattr(self, "_cmd_recorder", None) is not None:
                self._cmd_recorder.stop()
            audio = getattr(self, "_cmd_audio_file", None)
            if audio:
                try:
                    from CORE.rag_store import ingest
                    meta = ingest(audio)
                    if hasattr(self, "log_viewer"):
                        self.log_viewer.append(f"📚 Registrazione inviata al RAG: {meta.name}")
                except Exception as e:
                    if hasattr(self, "log_viewer"):
                        self.log_viewer.append(f"⚠️ Ingest RAG registrazione: {e}")
        except Exception as e:
            if hasattr(self, "log_viewer"):
                self.log_viewer.append(f"⚠️ Stop registrazione: {e}")
        self._cmd_recording = False
        if hasattr(self, "record_cmd_btn"):
            self.record_cmd_btn.setText("🎙️")
        if audio:
            self._start_cmd_transcription(audio)

    def _start_cmd_transcription(self, path: str):
        try:
            from GUI.stt_worker import TranscribeWorker
        except Exception as e:
            if hasattr(self, "log_viewer"):
                self.log_viewer.append(f"⚠️ Trascrizione non disponibile: {e}")
            return
        worker = TranscribeWorker(path)
        worker.done.connect(self._on_cmd_transcribed)
        worker.error.connect(self._on_cmd_transcribe_error)
        worker.finished.connect(worker.deleteLater)
        if hasattr(self, "record_cmd_btn"):
            self.record_cmd_btn.setEnabled(False)
        if hasattr(self, "log_viewer"):
            self.log_viewer.append("🎙️ Trascrizione in corso...")
        self._cmd_transcribe_worker = worker
        worker.start()

    def _on_cmd_transcribed(self, text: str):
        if hasattr(self, "record_cmd_btn"):
            self.record_cmd_btn.setEnabled(True)
        txt = (text or "").strip()
        if not txt:
            if hasattr(self, "log_viewer"):
                self.log_viewer.append("⚠️ Trascrizione vuota.")
            return
        if hasattr(self, "cmd_input"):
            self.cmd_input.setText(txt)
            self.cmd_input.setFocus()
        msg = "✅ Trascrizione inserita nel comando sciame."
        if hasattr(self, "log_viewer"):
            self.log_viewer.append(msg)
        if hasattr(self, "statusBar"):
            try:
                self.statusBar().showMessage(msg, 5000)
            except Exception:
                pass

    def _on_cmd_transcribe_error(self, err: str):
        if hasattr(self, "record_cmd_btn"):
            self.record_cmd_btn.setEnabled(True)
        msg = f"⚠️ Trascrizione fallita: {err}"
        if hasattr(self, "log_viewer"):
            self.log_viewer.append(msg)
        if hasattr(self, "statusBar"):
            try:
                self.statusBar().showMessage(msg, 5000)
            except Exception:
                pass

    def _save_splitter_state(self):
        """Salva le larghezze attuali dello splitter (sidebar <-> centro)
        in state/splitter_state.json per ripristinarle all'avvio."""
        try:
            base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            state_file = os.path.join(base, "state", "splitter_state.json")
            os.makedirs(os.path.dirname(state_file), exist_ok=True)
            sizes = self.splitter.sizes()
            with open(state_file, "w", encoding="utf-8") as f:
                json.dump(sizes, f)
        except Exception as e:
            print(f"Errore salvataggio splitter: {e}")

    def _add_toolbar_brand_controls(self, lay):
        """Menu, logo ape, nome brand e primo separatore."""
        menu_btn = QPushButton("☰")
        menu_btn.setFixedSize(32, 32)
        menu_btn.setObjectName("icon_btn")
        menu_btn.clicked.connect(self._show_context_menu)
        lay.addWidget(menu_btn)

        # 🐝 Ape → apre i credits (NON più il drawer)
        # Più grande (40x40) e con font-size adeguato per evitare che
        # l'emoji venga schiacciata/compressa verticalmente (bug segnalato).
        bee_btn = QPushButton("🐝")
        bee_btn.setFixedSize(40, 40)
        bee_btn.setObjectName("icon_btn")
        # Emoji rendering: usiamo un font grande e centrato, niente padding
        bee_btn.setStyleSheet(
            "QPushButton#icon_btn {"
            "  font-size: 22px;"
            "  padding: 0;"
            "  border: 2px solid #16a34a;"
            "  border-radius: 8px;"
            "}"
        )
        bee_btn.setToolTip("Credits & Ringraziamenti")
        bee_btn.clicked.connect(self._show_credits)
        lay.addWidget(bee_btn)

        # Nome del progetto accanto al logo ape (richiesto dall'utente)
        brand_lbl = QLabel("<b>Byte SwarmY</b>")
        brand_lbl.setObjectName("brand_label")
        brand_lbl.setStyleSheet(  # nolint: brand verde accanto al logo ape
            "QLabel#brand_label {"
            "  color:#16a34a; font-size:14px; font-weight:bold;"
            "  padding:0 6px 0 4px;"
            "}"
        )
        lay.addWidget(brand_lbl)

        # NOTA: il pulsante cartella gialla 📁 qui è stato rimosso su
        # richiesta dell'utente — era ridondante (la sidebar con "Archivio
        # progetto" e i tab in alto coprono già la navigazione file).
        # Per aprire/chiudere il drawer resta il menu ☰ in alto a sinistra.

        sep1 = QFrame()
        sep1.setFixedWidth(1)
        lay.addWidget(sep1)

    def _add_toolbar_project_tabs(self, lay):
        """Tab dei progetti + inizializzazione cartella del drawer."""
        self.project_tabs = ProjectTabBar()
        self.project_tabs.setCurrentIndex(0)
        # Quando si cambia tab, la sidebar 'Archivio progetto' si aggiorna
        # alla cartella del progetto appena selezionato.
        self.project_tabs.current_project_changed.connect(
            self._on_current_project_changed
        )
        # Forza emissione iniziale per il tab corrente (all'avvio il
        # currentChanged non scatta se setCurrentIndex(0) non cambia indice)
        initial_path = self.project_tabs._path_for_tab(0) if self.project_tabs.count() > 0 else None
        if initial_path:
            self.drawer.set_current_folder(initial_path)
        else:
            # Nessun progetto PR_ selezionato: mostra la root project/ nel
            # file manager così le cartelle senza prefisso PR_ sono visibili
            # e navigabili lì (non nelle schede in alto).
            self.drawer.set_current_folder(str(BASE_DIR / "project"))
        lay.addWidget(self.project_tabs, stretch=1)

        sep2 = QFrame()
        sep2.setFixedWidth(1)
        lay.addWidget(sep2)

    def _add_toolbar_device_and_badge(self, lay):
        """Pannello dispositivi, badge approvazioni e stato iniziale."""
        self.device_panel = DevicePanel(control_center=self)
        lay.addWidget(self.device_panel)

        # 🆕 Cycle 61: badge notifica approvazioni in sospeso (risk gate)
        self._approval_badge = QLabel("🔒 0")
        self._approval_badge.setObjectName("approval_badge")
        self._approval_badge.setFixedWidth(44)
        self._approval_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._approval_badge.setStyleSheet(
            "QLabel#approval_badge {"
            "  color:#dc2626; font-weight:bold; font-size:11px;"
            "  border:1px solid #dc2626; border-radius:8px;"
            "  padding:0 4px;"
            "}"
        )
        self._approval_badge.setToolTip(
            "Task in attesa di approvazione umana (risk gate deterministico)"
        )
        self._approval_badge.hide()
        lay.addWidget(self._approval_badge)

        # Il pulsante ▶/⏸ è già dentro DevicePanel (pause_btn) e si collega
        # internamente a control_center._toggle_orchestrator; non serve
        # ricollegarlo da qui (eviterebbe un doppio toggle).
        self._sync_toggle_icon()
        # Stato iniziale in status bar
        try:
            self.statusBar().showMessage(
                f"Orchestratore: {'▶ attivo' if self._is_orchestrator_running() else '⛔ fermo'}  |  "
                f"Progetto: {os.path.basename((self.get_current_project_path() or '').rstrip('/')) or '(nessuno)'}",
                6000,
            )
        except Exception:
            pass

    def _build_toolbar(self):
        bar = QFrame()
        bar.setObjectName("toolbar")
        bar.setMinimumHeight(64)
        bar.setStyleSheet("QFrame#toolbar { background: #ffffff; border-bottom: 1px solid #e2e8f0; }")
        lay = QtWidgets.QHBoxLayout(bar)
        lay.setContentsMargins(12, 6, 12, 6)
        lay.setSpacing(8)

        self._add_toolbar_brand_controls(lay)
        self._add_toolbar_project_tabs(lay)
        self._add_toolbar_device_and_badge(lay)

        self._build_toolbar_status_controls()
        return bar

    def _build_toolbar_status_controls(self):
        # Barra di avanzamento completamento task (in basso a destra)
        try:
            self._completion_bar = QProgressBar()
            self._completion_bar.setRange(0, 100)
            self._completion_bar.setValue(0)
            self._completion_bar.setFixedWidth(220)
            self._completion_bar.setFixedHeight(18)
            # Barra trasparente/bianca a riposo: nessun verde fisso.
            # Il colore del chunk (progresso) appare solo durante l'esecuzione.
            self._completion_bar.setStyleSheet(
                "QProgressBar { border: none; background: #f1f5f9; "
                "text-align: center; color: #64748b; font-size: 10px; }"
                "QProgressBar::chunk { background: #cbd5e1; width: 1px; }"
            )
            self._completion_bar.setFormat("Pronto")
            self._completion_bar.setToolTip("Percentuale di task completati nella coda globale")
            self.statusBar().addPermanentWidget(self._completion_bar)
            # 🆕 Cycle 63: nessun timer dedicato — l'aggiornamento periodico
            # gira nel heartbeat unico di control_center (_energy_heartbeat).
            # Resta la prima lettura immediata.
            self._update_completion_bar()

            # Pulsanti fisici zoom (in basso a destra, dopo la completion bar)
            # Ordine richiesto: [−] [%] [+] [↻]
            # (QLabel/QHBoxLayout/QSizePolicy già importati a livello modulo)
            _zoom_container = QHBoxLayout()
            _zoom_container.setContentsMargins(0, 0, 0, 0)
            _zoom_container.setSpacing(4)

            self._zoom_out_btn = QPushButton("−")
            self._zoom_out_btn.setFixedSize(24, 24)
            self._zoom_out_btn.setToolTip("Zoom riduci (Ctrl + −)")
            self._zoom_out_btn.setStyleSheet(
                "QPushButton { background:#6b7280; color:white; border:none; "
                "border-radius:12px; font-weight:bold; padding:0; }"
                "QPushButton:hover { background:#4b5563; }"
            )
            self._zoom_out_btn.clicked.connect(lambda: (print("DEBUG zoom out click"), self._zoom_out()))
            _zoom_container.addWidget(self._zoom_out_btn)

            # Etichetta percentuale zoom (es. "100%")
            self._zoom_level_lbl = QLabel(f"{getattr(self.gui_settings, 'zoom_level', 100)}%")
            self._zoom_level_lbl.setToolTip("Livello zoom corrente (Ctrl++ / Ctrl+− / Ctrl+0)")
            self._zoom_level_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._zoom_level_lbl.setFixedWidth(40)
            self._zoom_level_lbl.setStyleSheet(
                "QLabel { color:#9ca3af; font-size:10px; font-weight:bold; padding:0; }"
            )
            _zoom_container.addWidget(self._zoom_level_lbl)

            self._zoom_in_btn = QPushButton("+")
            self._zoom_in_btn.setFixedSize(24, 24)
            self._zoom_in_btn.setToolTip("Zoom aumenta (Ctrl + +)")
            self._zoom_in_btn.setStyleSheet(
                "QPushButton { background:#6b7280; color:white; border:none; "
                "border-radius:12px; font-weight:bold; padding:0; }"
                "QPushButton:hover { background:#4b5563; }"
            )
            self._zoom_in_btn.clicked.connect(lambda: (print("DEBUG zoom in click"), self._zoom_in()))
            _zoom_container.addWidget(self._zoom_in_btn)

            self._zoom_reset_btn = QPushButton("↻")
            self._zoom_reset_btn.setFixedSize(24, 24)
            self._zoom_reset_btn.setToolTip("Reset vista (Ctrl + 0)")
            self._zoom_reset_btn.setStyleSheet(
                "QPushButton { background:#6b7280; color:white; border:none; "
                "border-radius:12px; font-weight:bold; padding:0; }"
                "QPushButton:hover { background:#4b5563; }"
            )
            self._zoom_reset_btn.clicked.connect(lambda: (print("DEBUG zoom reset click"), self._zoom_reset()))
            _zoom_container.addWidget(self._zoom_reset_btn)

            _zoom_widget = QWidget()
            _zoom_widget.setLayout(_zoom_container)
            self.statusBar().addPermanentWidget(_zoom_widget)

            # Motore AI (selettore UI, stile prototipo)
            try:
                from GUI import settings_store as _ss
                _engines = ["🟦 Ollama", "🟪 Strata", "🟩 llama.cpp", "🟦 ik_llama.cpp", "🟥 vLLM",
                            "🔷 LM Studio", "🟧 KoboldCpp", "🟫 ExLlamaV3"]
                self.engine_combo = QComboBox()
                self.engine_combo.addItems(_engines)
                saved = _ss.get("ai_engine_ui", "🟦 Ollama")
                idx = self.engine_combo.findText(saved)
                if idx >= 0:
                    self.engine_combo.setCurrentIndex(idx)
                self.engine_combo.setToolTip("Motore AI (selezione UI)")
                self.engine_combo.setMaximumWidth(170)
                self.engine_combo.currentTextChanged.connect(lambda t: _ss.set("ai_engine_ui", t))
                self.statusBar().addPermanentWidget(self.engine_combo)
            except Exception:
                pass

            # Indicatore salvataggio automatico
            try:
                self._autosave_lbl = QLabel("💾")
                self._autosave_lbl.setToolTip("Salvataggio automatico")
                self._autosave_lbl.setStyleSheet("color:#6b7280; font-size:12px; padding:0 6px;")
                self.statusBar().addPermanentWidget(self._autosave_lbl)
            except Exception:
                pass

            # I shortcut da tastiera sono gestiti da _ZoomEventFilter (globale)
            # e da keyPressEvent (sulla finestra principale).
        except Exception as e:
            print(f"completion bar init fallito: {e}")

    def _setup_command_completers(self):
        """Collega i completer '@' (skill) e '#' (etichette) al campo comando."""
        # Autocompletamento skill con trigger "@": mostra tutte le skill
        # operative con stato abilitato/disabilitato.
        try:
            from GUI.skill_completion import SkillMentionCompleter
            self.skill_completer = SkillMentionCompleter(self.cmd_input)
            self.cmd_input.setCompleter(self.skill_completer)
            self.cmd_input.textChanged.connect(self._on_cmd_text_changed)
            self.skill_completer.activated[QModelIndex].connect(
                self._on_skill_mention_activated)
        except Exception as e:
            print(f"skill completion init fallito: {e}")

        # Autocompletamento etichette con trigger "#": mostra tutte le
        # etichette registrate con il loro colore.
        try:
            from GUI.label_completion import LabelMentionCompleter
            self.label_completer = LabelMentionCompleter(self.cmd_input)
            self.label_completer.activated[QModelIndex].connect(
                self._on_label_mention_activated)
        except Exception as e:
            print(f"label completion init fallito: {e}")

    def _add_command_bar_buttons(self, lay):
        """Pulsanti registra/allega/invia e invio da tastiera."""
        self._cmd_attachments = []
        self.record_cmd_btn = QPushButton("🎙️")
        self.record_cmd_btn.setToolTip("Registra audio")
        self.record_cmd_btn.setFixedSize(36, 36)
        self.record_cmd_btn.setStyleSheet(
            "QPushButton { background: transparent; border: none; font-size: 16px; border-radius: 18px; }"
            "QPushButton:hover { background: #f7f0dc; }"
        )
        self.record_cmd_btn.clicked.connect(self._toggle_cmd_record)
        lay.addWidget(self.record_cmd_btn)

        self.attach_cmd_btn = QPushButton("📎")
        self.attach_cmd_btn.setToolTip("Allega file")
        self.attach_cmd_btn.setFixedSize(36, 36)
        self.attach_cmd_btn.setStyleSheet(
            "QPushButton { background: transparent; border: none; font-size: 16px; border-radius: 18px; }"
            "QPushButton:hover { background: #f7f0dc; }"
        )
        self.attach_cmd_btn.clicked.connect(self._attach_cmd_file)
        lay.addWidget(self.attach_cmd_btn)

        send = QPushButton("Invia")
        send.setObjectName("primary_btn")
        send.setMinimumHeight(34)
        send.setStyleSheet(
            "QPushButton#primary_btn { background: #1f3354; color: white; font-weight: bold; border-radius: 17px; padding: 6px 16px; }"
            "QPushButton#primary_btn:hover { background: #1e2f44; }"
        )
        # COLLEGA IL BOTTONE
        send.clicked.connect(self._send_command)
        # PERMETTI DI PREMERE INVIO
        self.cmd_input.returnPressed.connect(self._send_command)
        lay.addWidget(send)

    def _build_command_bar(self):
        bar = QFrame()
        bar.setObjectName("command_bar")
        bar.setMinimumHeight(52)
        bar.setStyleSheet("QFrame#command_bar { background: #ffffff; border-top: 1px solid #e2e8f0; }")
        lay = QtWidgets.QHBoxLayout(bar)
        lay.setContentsMargins(12, 6, 12, 6)
        lay.setSpacing(8)

        self.cmd_input = QLineEdit()
        self.cmd_input.setPlaceholderText("Cosa deve fare lo Sciame di Agenti 🐝?")
        lay.addWidget(self.cmd_input)

        self._setup_command_completers()
        self._add_command_bar_buttons(lay)
        return bar

    def _on_cmd_text_changed(self, text: str) -> None:
        """Mostra il completer skill ('@') o etichette ('#')."""
        cursor = self.cmd_input.cursorPosition()
        at_idx = text.rfind("@", 0, cursor)
        hash_idx = text.rfind("#", 0, cursor)
        trigger_idx = max(at_idx, hash_idx)
        trigger_char = "@" if at_idx >= hash_idx else "#"
        if trigger_idx == -1:
            if hasattr(self, "skill_completer"):
                self.skill_completer.popup().hide()
            if hasattr(self, "label_completer"):
                self.label_completer.popup().hide()
            return
        after = text[trigger_idx + 1:cursor]
        if " " in after or "\n" in after:
            if hasattr(self, "skill_completer"):
                self.skill_completer.popup().hide()
            if hasattr(self, "label_completer"):
                self.label_completer.popup().hide()
            return
        if trigger_char == "@" and hasattr(self, "skill_completer"):
            self.cmd_input.setCompleter(self.skill_completer)
            self.skill_completer.setCompletionPrefix(after)
            cr = self.cmd_input.cursorRect()
            self.skill_completer.complete(cr)
        elif trigger_char == "#" and hasattr(self, "label_completer"):
            self.cmd_input.setCompleter(self.label_completer)
            self.label_completer.setCompletionPrefix(after)
            cr = self.cmd_input.cursorRect()
            self.label_completer.complete(cr)

    def _on_skill_mention_activated(self, index) -> None:
        """Aggiunge uno spazio dopo il nome della skill inserito."""
        if not hasattr(self, "skill_completer"):
            return
        text = self.cmd_input.text()
        if not text.endswith(" "):
            self.cmd_input.setText(text + " ")
        self.cmd_input.setCursorPosition(len(self.cmd_input.text()))

    def _on_label_mention_activated(self, index) -> None:
        """Aggiunge uno spazio dopo il nome dell'etichetta inserito."""
        if not hasattr(self, "label_completer"):
            return
        text = self.cmd_input.text()
        if not text.endswith(" "):
            self.cmd_input.setText(text + " ")
        self.cmd_input.setCursorPosition(len(self.cmd_input.text()))

    def _show_credits(self):
        """Mostra l'overlay dei ringraziamenti."""
        if self._credits_overlay:
            self._credits_overlay.deleteLater()

        self._credits_overlay = CreditsOverlay(self.centralWidget())
        self._credits_overlay.closed.connect(self._close_credits)

        # Centra l'overlay, clamped alla finestra: se non siamo a tutto
        # schermo e la finestra è più piccola dell'overlay (1180x600),
        # l'overlay si ridimensiona invece di venire tagliato.
        cw = self.centralWidget().size()
        self._credits_overlay.scale_to(cw.width() - 24, cw.height() - 24)
        self._credits_overlay.move(
            max(12, (cw.width() - self._credits_overlay.width()) // 2),
            max(12, (cw.height() - self._credits_overlay.height()) // 2),
        )
        self._credits_overlay.show()
        self._credits_overlay.raise_()

    def _close_credits(self):
        if self._credits_overlay:
            self._credits_overlay.deleteLater()
            self._credits_overlay = None

    def _add_panels_menu(self, menu):
        """Sottomenu Pannelli (unico punto di ingresso alle sezioni)."""
        panels_menu = menu.addMenu("📋 Pannelli")
        _panel_labels = {
            "coda": "📋 Coda task",
            "modelli": "🤖 Modelli",
            "config": "⚙️ Configurazione",
            "cicd": "🔄 CI/CD",
            "clean_code": "🧹 Clean code",
            "code_explorer": "🎮 Navigatore codice",
            "backup_logs": "💾 Backup code",
            "logs": "📜 Log",
            "integrity": "🧪 Integrità",
            "security": "🛡️ Sicurezza",
            "audit_project": "🔍 Audit progetto",
            "hardware": "🖥️ Hardware",
            "test": "🧪 Test suite",
        }
        for key, label in _panel_labels.items():
            act = QAction(label, self)
            act.triggered.connect(lambda _=False, k=key: self.center.open_panel(k))
            panels_menu.addAction(act)
        panels_menu.addSeparator()
        act_back = QAction("🏠 Indietro alla Plancia (Backspace)", self)
        act_back.triggered.connect(self.center.back_to_main)
        panels_menu.addAction(act_back)

    def _add_usb_tools_action(self, menu):
        """Voce checkable per abilitare/disabilitare gli strumenti USB."""
        from GUI import settings_store as _ss
        usb_act = QAction("🔌 Strumenti USB (reverse engineering)", self)
        usb_act.setCheckable(True)
        usb_act.setChecked(_ss.get_usb_tools_enabled())
        def _toggle_usb(checked):
            _ss.set_usb_tools_enabled(checked)
            self.statusBar().showMessage(
                f"Strumenti USB {'abilitati' if checked else 'disabilitati'} "
                f"(riavvia il task per applicare)", 4000)
        usb_act.toggled.connect(_toggle_usb)
        menu.addAction(usb_act)

    def _add_quit_action(self, menu):
        """Voce 'Esci' con widget rosso di pericolo."""
        quit_action = QWidgetAction(self)
        quit_label = QLabel("✕ Esci")
        quit_label.setStyleSheet("color:#dc2626; font-weight:bold; padding:6px 20px;")  # nolint: Azione Esci = rosso di pericolo
        quit_label.mousePressEvent = lambda e: self.close()
        quit_action.setDefaultWidget(quit_label)
        menu.addAction(quit_action)

    def _show_context_menu(self):
        menu = QMenu(self)

        # ── Pannelli (menu hamburger come unico punto di ingresso) ─────
        self._add_panels_menu(menu)

        menu.addSeparator()

        act_pause = QAction("⏸/▶ Pausa / Riprendi orchestratore", self)
        act_pause.triggered.connect(self._toggle_orchestrator)
        menu.addAction(act_pause)

        menu.addSeparator()

        act_settings = QAction("⚙️ Impostazioni", self)
        act_settings.triggered.connect(lambda: self.center.open_panel("config"))
        menu.addAction(act_settings)

        menu.addSeparator()

        act_credits = QAction("🐝 Credits", self)
        act_credits.triggered.connect(self._show_credits)
        menu.addAction(act_credits)

        menu.addSeparator()

        # ── Strumenti USB (abilitabili/disabilitabili) ────────────────
        self._add_usb_tools_action(menu)

        menu.addSeparator()

        self._add_quit_action(menu)

        menu.exec(self.sender().mapToGlobal(self.sender().rect().bottomLeft()))

    def _update_live_activity(self):
        """Legge state/streaming.txt e lo riporta nel log (sezione ByteSwarm GUI)."""
        try:
            p = Path("state/streaming.txt")
            txt = ""
            if p.exists():
                try:
                    txt = p.read_text(encoding="utf-8", errors="replace")
                except Exception:
                    txt = ""
            last = ""
            for line in reversed(txt.splitlines()):
                if line.strip():
                    last = line.strip()
                    break
            if not last:
                return
            if len(last) > 200:
                last = last[:197] + "…"
            if last == getattr(self, "_last_live_activity", ""):
                return
            self._last_live_activity = last
            viewer = getattr(getattr(self, "center", None), "log_viewer", None)
            if viewer and hasattr(viewer, "logs") and "byteswarm" in viewer.logs:
                viewer.logs["byteswarm"].append(f"[live] {last}")
        except Exception:
            pass

    def _on_current_project_changed(self, path: str):
        """Salva il percorso del progetto attivo (per task per-progetto)
        e ricarica la lista task della sidebar per quel progetto."""
        # set_current_folder si occupa di: aggiornare _current_project_path,
        # aggiornare il file tree e ricaricare i task del progetto.
        self.drawer.set_current_folder(path)
        # Feedback visivo del progetto attivo
        import os
        name = os.path.basename(path.rstrip("/")) if path else "(nessuno)"
        orch = "▶ attivo" if self._is_orchestrator_running() else "⛔ fermo"
        self.statusBar().showMessage(f"📁 Progetto attivo: {name}   |   Orchestratore: {orch}", 4000)
        # Ricarica il pannello Coda Task se esiste, così mostra i task
        # del progetto appena selezionato
        scheduler = self.center.panel_pages.get("coda")
        if scheduler is not None:
            scheduler.refresh()

    def get_current_project_path(self) -> str | None:
        """Ritorna il percorso assoluto del progetto attivo, o None."""
        return getattr(self, "_current_project_path", None)

    def _refresh_task_list(self):
        """Ricarica la lista task del drawer (chiamato dai menu azione)."""
        try:
            if hasattr(self, "drawer") and self.drawer is not None:
                self.drawer._force_refresh_tasks()
        except Exception as e:
            print(f"_refresh_task_list fallito: {e}")

    def _refresh_coda_card(self):
        """Ricarica il pannello Coda Task del centro."""
        try:
            scheduler = self.center.panel_pages.get("coda") if hasattr(self, "center") else None
            if scheduler is not None and hasattr(scheduler, "refresh"):
                scheduler.refresh()
        except Exception as e:
            print(f"_refresh_coda_card fallito: {e}")

    def _window_chrome(self):
        """Regole di SOLO layout (nessun colore) concatenate al QSS del tema.

        Tab progetto MINIMALI: padding ridotto, font 11px, altezza compatta.
        Il padding-right lascia il posto alla × di chiusura (margine 4px per
        lato attorno all'icona ~16px). I colori arrivano dai temi
        GUI/theme/*.qss — qui solo geometria (concatenata DOPO il tema:
        vince su padding/font/min-height).
        """
        return """
        QTabBar::tab {
            border-bottom: 2px solid transparent;
            border-top-left-radius: 6px; border-top-right-radius: 6px;
            padding: 4px 20px 4px 12px;
            margin-right: 2px; font-size: 11px;
            min-height: 16px;
        }
        QTabBar::close-button {
            subcontrol-position: right;
            padding: 0;
            margin: 0;
            width: 14px; height: 14px;
        }
        """

