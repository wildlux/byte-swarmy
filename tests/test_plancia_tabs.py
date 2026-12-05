# -*- coding: utf-8 -*-
"""Test Plancia a schede: una scheda per categoria e righe compatte.

Verifica che la Plancia sia organizzata in ``QTabWidget`` (niente griglie
di tile da scorrere), che le righe restino ``PlanciaCard`` cliccabili e che
il filtro globale nasconda le schede senza risultati.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt6.QtWidgets import QApplication  # noqa: E402

_app = QApplication.instance() or QApplication(
    sys.argv[:1] + ["test_plancia_tabs"])

_WIN = None


def _window():
    global _WIN
    if _WIN is None:
        from GUI.control_center import ControlCenter
        _WIN = ControlCenter()
        _WIN.show()
        _app.processEvents()
    return _WIN


def test_plancia_ha_una_scheda_per_categoria():
    from GUI.panels import PLANCIA_CATEGORIES, build_plancia_categories

    tabs, cards, card_categories = build_plancia_categories(lambda key: None)
    assert tabs.count() == len(PLANCIA_CATEGORIES)
    assert [tabs.tabText(i) for i in range(tabs.count())] == [
        "🚀 Operatività", "🛠️ Sviluppo", "🔍 Analisi",
        "🛡️ Sicurezza", "🖥️ Hardware", "⚙️ Sistema",
    ]
    assert set(cards) == set(card_categories)
    assert set(tabs._card_tab_indices) == set(cards)
    assert card_categories["skills"] == "operativita"
    assert tabs._card_tab_indices["skills"] == 0
    assert card_categories["config"] == "sistema"
    assert tabs._card_tab_indices["config"] == 5


def test_righe_compatte_non_tile():
    """Le righe della Plancia hanno il layout orizzontale (row=True)."""
    from GUI.panels import build_plancia_categories

    tabs, cards, _cats = build_plancia_categories(lambda key: None)
    row = cards["skills"]
    assert row.objectName() == "card"
    assert row.layout().direction() == row.layout().Direction.LeftToRight
    # La riga è più larga che alta: non è un tile quadrato.
    assert row.sizeHint().width() > row.sizeHint().height()


def test_filtro_nasconde_schede_vuote_e_seleziona_quella_giusta():
    center = _window().center
    tabs = center.plancia_tabs
    config_idx = tabs._card_tab_indices["config"]

    center.global_search.setText("skills")
    _app.processEvents()
    assert tabs.isTabVisible(0) is True
    assert tabs.isTabVisible(config_idx) is False
    assert tabs.currentIndex() == 0

    center.global_search.setText("configurazione")
    _app.processEvents()
    assert tabs.isTabVisible(0) is False
    assert tabs.isTabVisible(config_idx) is True
    assert tabs.currentIndex() == config_idx

    center.global_search.clear()
    _app.processEvents()
    assert all(tabs.isTabVisible(i) for i in range(tabs.count()))
