"""Pannello Plancia — piccoli circuiti elettrici → SVG.

Generazione deterministica (tools/circuit_svg.py), nessun LLM.
"""
from __future__ import annotations

import json
from pathlib import Path

from PyQt6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QPlainTextEdit, QVBoxLayout, QWidget,
)

from GUI.panel_kit import make_button, panel_header


class CircuitPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._out = Path(__file__).resolve().parent.parent / "data" / "state" / "circuit.svg"
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        self._status = QLabel("")
        self._status.setStyleSheet("color: #64748b; font-size: 11px;")
        self._status.setWordWrap(True)
        layout.addLayout(panel_header("Circuiti elettrici (SVG)", self._back_to_main,
                                      right=[self._status]))

        info = QLabel(
            "Crea piccoli circuiti elettrici e stampali in SVG (deterministico, no LLM). "
            "Modifica lo spec JSON e premi Genera.")
        info.setWordWrap(True)
        info.setStyleSheet("color: #475569; font-size: 12px;")
        layout.addWidget(info)

        self._spec = QPlainTextEdit()
        self._spec.setPlainText(json.dumps(self._demo_spec(), indent=2, ensure_ascii=False))
        self._spec.setMinimumHeight(220)
        layout.addWidget(self._spec, 1)

        row = QHBoxLayout()
        row.addWidget(make_button("🔌 Genera SVG", callback=self._generate,
                                  tooltip="Genera il circuito SVG dallo spec JSON"))
        row.addWidget(make_button("🧮 Risolvi", callback=self._solve,
                                  tooltip="Calcola corrente/tensioni (Ohm/Kirchhoff)"))
        row.addWidget(make_button("📄 Demo", callback=self._load_demo,
                                  tooltip="Ricarica lo spec demo"))
        row.addWidget(make_button("💾 Salva come…", callback=self._save_as,
                                  tooltip="Scegli dove salvare l'SVG"))
        row.addStretch(1)
        layout.addLayout(row)

        self._result = QPlainTextEdit()
        self._result.setReadOnly(True)
        self._result.setPlaceholderText("Risultato solver (matematica applicata)…")
        self._result.setMaximumHeight(160)
        layout.addWidget(self._result)

    def _demo_spec(self) -> dict:
        from tools.circuit_svg import demo_spec
        return demo_spec()

    def _load_demo(self) -> None:
        self._spec.setPlainText(json.dumps(self._demo_spec(), indent=2, ensure_ascii=False))
        self._status.setText("Spec demo caricato")

    def _generate(self, out: Path | None = None) -> None:
        try:
            from tools.circuit_svg import render_circuit
            spec = json.loads(self._spec.toPlainText())
            svg = render_circuit(spec)
            target = out or self._out
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(svg, encoding="utf-8")
            self._status.setText(f"✅ Scritto: {target} ({len(svg)} byte)")
        except Exception as e:
            self._status.setText(f"⚠ Errore: {e}")

    def _save_as(self) -> None:
        name, _ = QFileDialog.getSaveFileName(self, "Salva circuito SVG", str(self._out), "SVG (*.svg)")
        if name:
            self._generate(Path(name))

    def _solve(self) -> None:
        try:
            from tools.circuit_solver import solve_series, format_report
            spec = json.loads(self._spec.toPlainText())
            result = solve_series(spec)
            self._result.setPlainText(format_report(result))
            if result.get("ok"):
                self._status.setText("✅ Circuito risolto (Ohm/Kirchhoff)")
            else:
                self._status.setText(f"⚠ {result.get('error','errore')}")
        except Exception as e:
            self._status.setText(f"⚠ Errore: {e}")
            self._result.setPlainText(str(e))

    def _back_to_main(self):
        p = self.parent()
        while p and not hasattr(p, "back_to_main"):
            p = p.parent()
        if p and hasattr(p, "back_to_main"):
            p.back_to_main()
