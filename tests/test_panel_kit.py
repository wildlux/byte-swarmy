# -*- coding: utf-8 -*-
"""Test del kit condiviso dei pannelli GUI (GUI/panel_kit.py).

Uniforma i pattern ricorrenti:
- header "← Indietro alla Plancia (Backspace)" + titolo;
- pulsanti icona trasparenti;
- pulsanti generici con ruolo tema / callback / dimensione.

Offscreen (QT_QPA_PLATFORM=offscreen): nessun LLM, nessun display.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt6.QtWidgets import (  # noqa: E402
    QApplication, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from GUI.panel_kit import (  # noqa: E402
    BACK_TEXT,
    back_button,
    clear_button,
    icon_button,
    make_button,
    panel_header,
)

_app = QApplication.instance() or QApplication(sys.argv[:1] + ["test_panel_kit"])


class TestMakeButton:
    def test_role_and_callback(self):
        fired: list = []

        def _fire() -> None:
            fired.append(1)

        btn = make_button("💾 Salva", role="primary", tooltip="Salva",
                         callback=_fire)
        assert btn.text() == "💾 Salva"
        assert btn.property("role") == "primary"
        assert btn.toolTip() == "Salva"
        btn.click()
        assert fired

    def test_object_name_and_dimensions(self):
        btn = make_button("X", object_name="custom_btn", fixed_size=30)
        assert btn.objectName() == "custom_btn"
        assert btn.size().width() == 30
        assert btn.size().height() == 30


class TestBackButton:
    def test_back_text_and_object_name(self):
        btn = back_button(lambda: None)
        assert btn.text() == BACK_TEXT == "← Indietro alla Plancia (Backspace)"
        assert btn.objectName() == "back_btn"


class TestPanelHeader:
    def _host(self) -> QWidget:
        host = QWidget()
        host.setLayout(QVBoxLayout())
        host.layout().addLayout(panel_header("🔍 Audit Progetto", lambda: None))
        return host

    def test_header_with_title_has_back_and_title(self):
        host = self._host()
        backs = [b for b in host.findChildren(QPushButton)
                 if b.objectName() == "back_btn"]
        assert backs, "panel_header deve creare il back_btn"
        assert backs[0].text() == BACK_TEXT
        titles = [l.text() for l in host.findChildren(QLabel)
                  if l.text().startswith("<b")]
        assert any("🔍 Audit Progetto" in t for t in titles), titles


class TestIconButton:
    def test_icon_button_plain(self):
        fired: list = []

        def _fire() -> None:
            fired.append(1)

        btn = icon_button("🔄", "Aggiorna", _fire)
        assert btn.text() == "🔄"
        assert btn.toolTip() == "Aggiorna"
        assert btn.width() == 28 and btn.height() == 28
        btn.click()
        assert fired

    def test_icon_button_danger_uses_danger_style(self):
        btn = icon_button("🗑️", "Elimina", None, danger=True)
        assert btn.toolTip() == "Elimina"
        assert "fee2e2" in (btn.styleSheet() or ""), btn.styleSheet()


class TestClearButton:
    def test_clear_button(self):
        btn = clear_button(lambda: None)
        assert btn.text() == "✕"
        assert btn.toolTip() == "Cancella ricerca"
        assert btn.width() == 30
