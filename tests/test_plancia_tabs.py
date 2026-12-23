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
        "🛡️ Sicurezza", "🖥️ Hardware",
    ]
    assert set(cards) == set(card_categories)
    assert set(tabs._card_tab_indices) == set(cards)
    assert card_categories["skills"] == "operativita"
    assert tabs._card_tab_indices["skills"] == 0
    # config è stato promosso a scheda diretta (non più card in Plancia)
    assert "config" not in cards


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
    hw_idx = tabs._card_tab_indices["hardware"]

    center.global_search.setText("skills")
    _app.processEvents()
    assert tabs.isTabVisible(0) is True
    assert tabs.isTabVisible(hw_idx) is False
    assert tabs.currentIndex() == 0

    center.global_search.setText("ventole")
    _app.processEvents()
    assert tabs.isTabVisible(0) is False
    assert tabs.isTabVisible(hw_idx) is True
    assert tabs.currentIndex() == hw_idx

    center.global_search.clear()
    _app.processEvents()
    assert all(tabs.isTabVisible(i) for i in range(tabs.count()))


def test_ogni_scheda_e_scrollabile_con_scrollbar_as_needed():
    """Regression 2026-12-23: le card sforavano l'area di disegno.

    Ogni scheda della Plancia deve vivere in una QScrollArea con
    widgetResizable e scrollbar (verticali e orizzontali) AsNeeded: se le
    card superano la finestra, la scrollbar compara invece di tagliare il
    contenuto in modo irrecuperabile.
    """
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QScrollArea
    from GUI.panels import build_plancia_categories

    tabs, _cards, _cats = build_plancia_categories(lambda key: None)
    for i in range(tabs.count()):
        page = tabs.widget(i)
        assert isinstance(page, QScrollArea), (
            f"scheda {i} non è avvolta in QScrollArea")
        assert page.widgetResizable() is True, (
            f"scheda {i}: widgetResizable disattivato")
        assert (page.verticalScrollBarPolicy()
                == Qt.ScrollBarPolicy.ScrollBarAsNeeded), (
            f"scheda {i}: scrollbar verticale non AsNeeded")
        assert (page.horizontalScrollBarPolicy()
                == Qt.ScrollBarPolicy.ScrollBarAsNeeded), (
            f"scheda {i}: scrollbar orizzontale non AsNeeded")


def test_card_non_sforano_area_disegno_a_finestra_stretta():
    """A finestra stretta (800x600) nessuna card deve uscire dal
    viewport della sua scroll area: o sta dentro, o la scrollbar è
    presente (contenuto raggiungibile, mai tagliato irrecuperabile)."""
    from PyQt6.QtWidgets import QScrollArea

    center = _window().center

    old_size = center.size()
    try:
        center.resize(800, 600)
        _app.processEvents()
        for key, card in center.cards.items():
            if not card.isVisible():
                continue
            # La card vive dentro una QScrollArea: il viewport è il
            # bounds effettivo dell'area di disegno.
            scroll = None
            p = card.parentWidget()
            while p is not None:
                if isinstance(p, QScrollArea):
                    scroll = p
                    break
                p = p.parentWidget()
            assert scroll is not None, f"card {key} senza scroll area"
            # Geometria in coordinate globali (le geometrie locali sono
            # relative al parent e non confrontabili col viewport).
            card_right = card.mapToGlobal(card.rect().topRight()).x()
            vp = scroll.viewport()
            vp_right = vp.mapToGlobal(vp.rect().topRight()).x()
            vp_left = vp.mapToGlobal(vp.rect().topLeft()).x()
            card_left = card.mapToGlobal(card.rect().topLeft()).x()
            inside = card_left >= vp_left and card_right <= vp_right
            scrolls = (scroll.horizontalScrollBar().maximum() > 0
                       or scroll.verticalScrollBar().maximum() > 0)
            assert inside or scrolls, (
                f"card {key} sfora l'area di disegno senza scrollbar "
                f"(card.right={card_right}, vp.right={vp_right})")
    finally:
        center.resize(old_size)
        _app.processEvents()
