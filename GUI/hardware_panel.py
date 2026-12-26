"""hardware_panel.py — Pannello "Hardware & Modelli" per la Plancia.

Mostra il profilo hardware rilevato da CORE/hardware_detector.py:
  - Tipo GPU (Apple Metal / NVIDIA CUDA / AMD ROCm / CPU)
  - Memoria (unificata vs dedicata, RAM/VRAM totale)
  - Bandwidth (GB/s)
  - Strategia auto-suggerita (cpu_only, unified_parallel, nvidia_dual, ecc.)
  - Worker count, keep_alive, modelli in RAM

Pulsante "🔄 Rileva di nuovo" per rieseguire il rilevamento (utile se
si collega una GPU esterna mentre byte-swarmy è in esecuzione).
"""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame,
    QGroupBox, QPlainTextEdit, QScrollArea,
)
from PyQt6.QtCore import Qt

from GUI.theme.theme import set_prop as _theme_prop
from GUI.theme.theme import set_banner as _theme_banner
from GUI.theme.theme import token_color as _token_color
from GUI.panel_kit import panel_header

_BASE = Path(__file__).resolve().parent.parent


def _rgba(hex_color: str, alpha: float) -> str:
    """Converte `#rrggbb` in `rgba(r,g,b,alpha)` per QSS Qt.

    NB: in QSS Qt un hex a 8 cifre è #AARRGGBB (alpha PRIMA), quindi
    `{color}11` non fa ciò che sembra — si usa rgba() esplicita.
    """
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r},{g},{b},{alpha:g})"


class HardwarePanel(QWidget):
    """Pannello 'Hardware & Modelli' per la Plancia di byte-swarmy.

    Mostra il profilo hardware rilevato automaticamente + pulsante
    refresh per rilanciare il rilevamento.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("hardware_panel")
        self._build_ui()
        self._refresh_profile()

    # ──────────────────────────────────────────────────────────────────
    # UI
    # ──────────────────────────────────────────────────────────────────
    def _build_ui(self):
        # Scroll area di contorno: evita che il contenuto venga tagliato
        # quando la finestra è ridotta o non è a tutto schermo.
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea { background:transparent; border:none; }")

        self._scroll = scroll
        self._sections = []

        content = QWidget()
        content.setObjectName("panelScrollContent")
        content.setStyleSheet("QWidget#panelScrollContent { background: transparent; }")
        outer = QVBoxLayout(content)
        outer.setContentsMargins(20, 16, 20, 16)
        outer.setSpacing(14)

        # Header: pulsante Indietro + titolo (stile dal tema app-level QSS)
        outer.addLayout(
            panel_header("🖥️ Hardware & Modelli", self._back_to_main))

        # Spiegazione
        expl = QLabel(
            "Rilevamento automatico del tipo di GPU e memoria disponibile. "
            "La strategia ottimale (Worker paralleli, modelli in RAM, keep_alive) "
            "viene scelta in base all'hardware: Apple Silicon (memoria unificata), "
            "NVIDIA CUDA (VRAM dedicata), AMD ROCm, o solo CPU."
        )
        expl.setWordWrap(True)
        expl.setStyleSheet("font-size:11px;")
        _theme_prop(expl, "role", "muted")
        outer.addWidget(expl)

        # Pulsante refresh: stile primario dal tema (QPushButton[role="primary"])
        btn_row = QHBoxLayout()
        self.refresh_btn = QPushButton("🔄 Rileva hardware di nuovo")
        _theme_prop(self.refresh_btn, "role", "primary")
        self.refresh_btn.clicked.connect(self._refresh_profile)
        btn_row.addWidget(self.refresh_btn)
        btn_row.addStretch()
        outer.addLayout(btn_row)

        from PyQt6.QtWidgets import QTabWidget
        tabs = QTabWidget()
        tab1 = QWidget()
        tab1_layout = QVBoxLayout(tab1)
        tab1_layout.setSpacing(12)
        tab1_layout.setContentsMargins(0, 0, 0, 0)
        tab2 = QWidget()
        tab2_layout = QVBoxLayout(tab2)
        tab2_layout.setSpacing(12)
        tab2_layout.setContentsMargins(0, 0, 0, 0)
        tab3 = QWidget()
        tab3_layout = QVBoxLayout(tab3)
        tab3_layout.setSpacing(12)
        tab3_layout.setContentsMargins(0, 0, 0, 0)
        # Box profilo hardware (stile QGroupBox dal tema)
        prof_box = QGroupBox("📊 Profilo hardware rilevato")
        prof_lay = QVBoxLayout(prof_box)
        prof_lay.setSpacing(8)
        prof_lay.setContentsMargins(14, 14, 14, 14)

        # Griglia info hardware (label + valore per riga)
        self.info_labels: dict[str, QLabel] = {}
        info_grid_data = [
            ("platform", "Platform"),
            ("gpu_type", "Tipo GPU"),
            ("gpu_name", "Nome GPU"),
            ("gpu_vendor", "Vendor / fonte GPU"),
            ("npu", "NPU"),
            ("memory_unified", "Memoria unificata"),
            ("ram_total", "RAM totale"),
            ("vram_total", "VRAM totale"),
            ("bandwidth", "Bandwidth"),
            ("cpu_model", "Modello CPU"),
            ("cpu_arch", "Architettura CPU"),
            ("cpu_cores", "CPU cores"),
            ("llm_params", "Parametri LLM"),
            ("model_size", "Modello configurato"),
            ("model_fits", "Modello in VRAM?"),
            ("tier", "Tier hardware"),
            ("live_model_class", "Classe live"),
            ("teacher_capability", "Teacher offline"),
            ("teacher_models", "Teacher consigliati"),
        ]
        from PyQt6.QtWidgets import QSizePolicy
        for key, label_text in info_grid_data:
            row = QHBoxLayout()
            lbl = QLabel(f"<b>{label_text}:</b>")
            lbl.setStyleSheet("font-size:12px;")
            _theme_prop(lbl, "role", "muted")
            lbl.setFixedWidth(160)
            row.addWidget(lbl)
            val = QLabel("—")
            val.setStyleSheet("font-size:12px;")
            val.setWordWrap(True)
            val.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            val.setMinimumWidth(0)
            row.addWidget(val, stretch=1)
            self.info_labels[key] = val
            prof_lay.addLayout(row)

        tab1_layout.addWidget(prof_box)

        # Box strategia suggerita (stile QGroupBox dal tema)
        strat_box = QGroupBox("🎯 Strategia auto-suggerita")
        strat_lay = QVBoxLayout(strat_box)
        strat_lay.setSpacing(8)
        strat_lay.setContentsMargins(14, 14, 14, 14)

        # Badge grande strategia (ricolorato dinamico in _refresh_profile)
        self.strat_badge = QLabel("—")
        self.strat_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.strat_badge.setStyleSheet(
            "padding:8px; font-size:14px; font-weight:bold;"
        )
        strat_lay.addWidget(self.strat_badge)

        # Descrizione strategia
        self.strat_desc = QLabel("—")
        self.strat_desc.setWordWrap(True)
        self.strat_desc.setStyleSheet("font-size:11px; padding:8px;")
        _theme_prop(self.strat_desc, "role", "muted")
        strat_lay.addWidget(self.strat_desc)

        # Parametri strategia
        self.strat_params = QLabel("—")
        self.strat_params.setStyleSheet(
            "padding:10px; font-size:12px;"
        )
        self.strat_params.setWordWrap(True)
        strat_lay.addWidget(self.strat_params)

        tab2_layout.addWidget(strat_box)

        # Riepilogo one-line
        self.summary_lbl = QLabel("—")
        self.summary_lbl.setStyleSheet(
            "font-size:11px; font-style:italic; padding:8px;"
        )
        _theme_prop(self.summary_lbl, "role", "muted")
        self.summary_lbl.setWordWrap(True)
        outer.addWidget(tabs, stretch=1)
        outer.addWidget(self.summary_lbl)

        # Log rilevamento (usa lo spazio vuoto per testo utile)
        log_box = QGroupBox("📜 Log rilevamento")
        log_lay = QVBoxLayout(log_box)
        log_lay.setContentsMargins(10, 10, 10, 10)
        self.hw_log = QPlainTextEdit()
        self.hw_log.setReadOnly(True)
        self.hw_log.setMaximumBlockCount(200)
        self.hw_log.setStyleSheet(
            "font-family:'JetBrains Mono','Consolas',monospace; font-size:10.5px;"
        )
        self.hw_log.setPlaceholderText("Il log del rilevamento apparirà qui...")
        self.hw_log.setMaximumHeight(170)
        log_lay.addWidget(self.hw_log)
        tab3_layout.addWidget(log_box, stretch=0)
        outer.addStretch()

        for name, _w in self._sections:
            self.nav_combo.addItem(name)
        tabs.addTab(tab1, "📊 Profilo")
        tabs.addTab(tab2, "🎯 Strategia")
        tabs.addTab(tab3, "📜 Log")
        scroll.setWidget(content)

        main_lay = QVBoxLayout(self)
        main_lay.setContentsMargins(0, 0, 0, 0)
        main_lay.setSpacing(0)
        main_lay.addWidget(scroll)

    # ──────────────────────────────────────────────────────────────────
    # Handler
    # ──────────────────────────────────────────────────────────────────
    # NB: _group_style() rimosso — i QGroupBox ora prendono lo stile dal
    # tema app-level (QGroupBox nei .qss), così seguono il tema live.

    def _refresh_profile(self):
        """Rileva l'hardware e aggiorna la GUI."""
        try:
            from CORE.hardware_detector import get_profile
            # Forza refresh (utile se è stata collegata una GPU esterna)
            profile = get_profile(force_refresh=True)

            # Popola info hardware
            self.info_labels["platform"].setText(profile.platform)
            self.info_labels["gpu_type"].setText(profile.gpu_type)
            self.info_labels["gpu_name"].setText(profile.gpu_name or "—")
            vendor = getattr(profile, "gpu_vendor", "none") or "none"
            source = getattr(profile, "gpu_source", "") or "—"
            self.info_labels["gpu_vendor"].setText(f"{vendor} ({source})")
            npu_text = "—"
            if profile.npu_type and profile.npu_type != "none":
                npu_text = (f"{profile.npu_type} — {profile.npu_name}"
                            if profile.npu_name else str(profile.npu_type))
            self.info_labels["npu"].setText(npu_text)
            unified_text = "✓ Sì (Apple Silicon)" if profile.memory_unified else "✗ No (dedicata)"
            self.info_labels["memory_unified"].setText(unified_text)
            self.info_labels["ram_total"].setText(f"{profile.ram_total_gb:.1f} GB")
            if profile.vram_total_gb > 0:
                self.info_labels["vram_total"].setText(f"{profile.vram_total_gb:.1f} GB")
            else:
                self.info_labels["vram_total"].setText("— (no GPU)")
            if profile.bandwidth_gbps > 0:
                self.info_labels["bandwidth"].setText(f"{profile.bandwidth_gbps:.0f} GB/s")
            else:
                self.info_labels["bandwidth"].setText("—")
            cpu_vendor = getattr(profile, "cpu_vendor", "") or "?"
            cpu_model = getattr(profile, "cpu_model", "") or "—"
            self.info_labels["cpu_model"].setText(
                f"{cpu_model} ({cpu_vendor})" if cpu_model != "—" else "—")
            cpu_arch = getattr(profile, "cpu_arch", "") or "—"
            self.info_labels["cpu_arch"].setText(cpu_arch)
            physical = getattr(profile, "cpu_physical_cores", 0) or 0
            tpc = getattr(profile, "cpu_threads_per_core", 1) or 1
            cores_text = str(profile.cpu_cores)
            if physical:
                cores_text += f" logici / {physical} fisici (SMT {tpc}x)"
            self.info_labels["cpu_cores"].setText(cores_text)
            nthread = getattr(profile, "num_thread", 0) or 0
            ngpu = getattr(profile, "num_gpu", 0)
            placement = getattr(profile, "placement", "cpu") or "cpu"
            self.info_labels["llm_params"].setText(
                f"num_thread={nthread}, num_gpu={ngpu}, placement={placement}")

            # Nuovi campi: modello configurato + fits VRAM
            if profile.model_size_gb > 0:
                self.info_labels["model_size"].setText(
                    f"{profile.model_size_gb:.1f} GB (modello più grande in actors.json)"
                )
            else:
                self.info_labels["model_size"].setText("— (nessun actors.json)")
            if profile.vram_total_gb > 0:
                fits_text = "✓ Sì — GPU verrà usata" if profile.model_fits_vram else "✗ No — userà CPU"
                color = _token_color("ok") if profile.model_fits_vram else _token_color("alert")
                self.info_labels["model_fits"].setText(
                    f'<span style="color:{color};font-weight:bold">{fits_text}</span>'
                )
            else:
                self.info_labels["model_fits"].setText("— (no GPU)")

            # H8: tier, classe live, capacità teacher e modelli consigliati.
            self.info_labels["tier"].setText(str(profile.tier))
            self.info_labels["live_model_class"].setText(str(profile.live_model_class))
            teacher_ok = bool(profile.can_run_teacher_offline)
            self.info_labels["teacher_capability"].setText(
                "✓ Sì — teacher offline (7b/14b) in batch" if teacher_ok
                else "✗ No — live class attuale non supporta teacher offline")
            try:
                from CORE.model_catalog import recommend_models
                teacher_models = recommend_models(profile).get("teacher") or []
                self.info_labels["teacher_models"].setText(
                    ", ".join(str(m) for m in teacher_models)
                    or f"Nessun teacher consigliato (live {profile.live_model_class})")
            except Exception:
                self.info_labels["teacher_models"].setText(
                    f"Nessun teacher consigliato (live {profile.live_model_class})")

            # Badge strategia — token semantici dal tema (role), così il
            # colore resta sempre leggibile nel tema corrente.
            strat_tokens = {
                "unified_parallel": "ok",
                "unified_light":    "ok",
                "nvidia_dual":      "accent",
                "nvidia_cpu_split": "accent",
                "nvidia_light":     "accent",
                "amd_dual":         "alert",
                "amd_light":        "alert",
                "cpu_only":         "muted",
            }
            labels = {
                "unified_parallel": "🚀 unified_parallel",
                "unified_light":    "⚡ unified_light",
                "nvidia_dual":      "🎮 nvidia_dual",
                "nvidia_cpu_split": "🔀 nvidia_cpu_split",
                "nvidia_light":     "💡 nvidia_light",
                "amd_dual":         "🎮 amd_dual",
                "amd_light":        "💡 amd_light",
                "cpu_only":         "💻 cpu_only",
            }
            tok = strat_tokens.get(profile.strategy, "muted")
            color = _token_color(tok) or "#8f99ab"
            self.strat_badge.setText(
                f"Strategia: {labels.get(profile.strategy, profile.strategy)}")
            # NB: QSS Qt = #AARRGGBB: usiamo rgba() esplicita (l'hex a
            # 8 cifre {color}11 produrrebbe un bg oliva + testo illeggibile).
            self.strat_badge.setStyleSheet(
                f"background:{_rgba(color, 0.10)}; "
                f"border:2px solid {_rgba(color, 0.55)}; border-radius:8px; "
                f"padding:8px; font-size:14px; font-weight:bold; "
                f"color:{color};"
            )

            # Descrizione
            self.strat_desc.setText(profile.description)

            # Parametri
            self.strat_params.setText(
                f"<table cellpadding='4' style='font-size:13px;'>"
                f"<tr><td><b>Worker paralleli:</b></td><td>{profile.worker_count}</td></tr>"
                f"<tr><td><b>Keep alive:</b></td><td>{profile.keep_alive_sec}s</td></tr>"
                f"<tr><td><b>num_thread / num_gpu:</b></td><td>"
                f"{getattr(profile, 'num_thread', 0)} / {getattr(profile, 'num_gpu', 0)}"
                f" — placement {getattr(profile, 'placement', 'cpu')}</td></tr>"
                f"<tr><td><b>Margini RAM / VRAM:</b></td><td>"
                f"{getattr(profile, 'ram_margin_gb', 0):.1f} GB ×"
                f"{getattr(profile, 'ram_runtime_factor', 0):.1f} / "
                f"{getattr(profile, 'vram_margin_gb', 0):.1f} GB ×"
                f"{getattr(profile, 'vram_headroom_factor', 0):.2f}</td></tr>"
                f"<tr><td><b>Modelli in RAM:</b></td><td>{profile.models_in_ram}"
                f"{(' — ' + profile.capacity_note) if profile.capacity_note else ''}</td></tr>"
                f"<tr><td><b>Multi-modello:</b></td><td>"
                f"{'✓ Supportato' if profile.supports_multi_model else '✗ Non supportato'}"
                f"</td></tr>"
                f"<tr><td><b>Worker paralleli:</b></td><td>"
                f"{'✓ Supportato' if profile.supports_parallel_workers else '✗ Non supportato'}"
                f"</td></tr>"
                f"</table>"
            )

            # Summary
            self.summary_lbl.setText(f"📊 {profile.summary}")

            # Log rilevamento (usa lo spazio vuoto per testo utile)
            import time as _t
            self.hw_log.appendPlainText(
                f"[{_t.strftime('%H:%M:%S')}] Rilevamento OK"
            )
            self.hw_log.appendPlainText(
                f"  Piattaforma: {profile.platform}"
            )
            self.hw_log.appendPlainText(
                f"  GPU: {profile.gpu_type} — {profile.gpu_name or '—'} "
                f"[{getattr(profile, 'gpu_vendor', 'none')}/"
                f"{getattr(profile, 'gpu_source', '—')}]"
            )
            self.hw_log.appendPlainText(
                f"  RAM: {profile.ram_total_gb:.1f} GB  "
                f"VRAM: {profile.vram_total_gb:.1f} GB  "
                f"BW: {profile.bandwidth_gbps:.0f} GB/s"
            )
            self.hw_log.appendPlainText(
                f"  CPU: {getattr(profile, 'cpu_vendor', '')} "
                f"{getattr(profile, 'cpu_arch', '')} — "
                f"{getattr(profile, 'cpu_model', '—')} "
                f"({profile.cpu_cores} logici / "
                f"{getattr(profile, 'cpu_physical_cores', 0)} fisici)"
            )
            self.hw_log.appendPlainText(
                f"  Strategia: {profile.strategy}  "
                f"worker={profile.worker_count}  "
                f"keep_alive={profile.keep_alive_sec}s  "
                f"thread={getattr(profile, 'num_thread', 0)}  "
                f"num_gpu={getattr(profile, 'num_gpu', 0)}"
            )
            self.hw_log.appendPlainText(f"  {profile.summary}")
            self.hw_log.appendPlainText("")

        except Exception as e:
            self.strat_badge.setText(f"✗ Errore rilevamento: {e}")
            self.strat_badge.setStyleSheet(
                "padding:8px; font-size:14px; font-weight:bold;"
            )
            _theme_banner(self.strat_badge, "error")
            try:
                import time as _t
                self.hw_log.appendPlainText(
                    f"[{_t.strftime('%H:%M:%S')}] ERRORE: {e}"
                )
            except Exception:
                pass

    def _on_nav_changed(self, idx: int) -> None:
        """Scrolla alla sezione selezionata nel combo di navigazione rapida."""
        if idx < 0 or idx >= len(self._sections):
            return
        _name, section = self._sections[idx]
        try:
            self._scroll.ensureWidgetVisible(section)
        except Exception:
            pass

    def _back_to_main(self):
        """Torna alla plancia di controllo."""
        p = self.parent()
        while p and not hasattr(p, "back_to_main"):
            p = p.parent()
        if p and hasattr(p, "back_to_main"):
            p.back_to_main()
