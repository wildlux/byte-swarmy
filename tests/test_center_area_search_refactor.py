# -*- coding: utf-8 -*-
"""Caratterizzazione helper estratti da CenterArea._on_global_search."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QWidget

from GUI.center_area import CenterArea
from GUI.panels import PLANCIA_CATEGORIES


class _FakeLabel:
    def __init__(self, text):
        self._text = text

    def text(self):
        return self._text


class _FakeCard:
    def __init__(self, texts):
        self._labels = [_FakeLabel(t) for t in texts]
        self._style = "ORIG"
        self.visible = True

    def findChildren(self, _cls):
        return self._labels

    def styleSheet(self):
        return self._style

    def setStyleSheet(self, style):
        self._style = style

    def setVisible(self, visible):
        self.visible = visible


class _FakeTabs:
    def __init__(self, count):
        self._visible = [True] * count
        self.current = 0

    def setTabVisible(self, idx, visible):
        self._visible[idx] = visible

    def isTabVisible(self, idx):
        return self._visible[idx]

    def currentIndex(self):
        return self.current

    def setCurrentIndex(self, idx):
        self.current = idx


class _FakeSearch:
    def __init__(self, text=""):
        self._text = text

    def text(self):
        return self._text


class _Host(QWidget):
    _card_search_haystack = CenterArea._card_search_haystack
    _apply_card_search_filter = CenterArea._apply_card_search_filter
    _update_plancia_tabs_for_search = CenterArea._update_plancia_tabs_for_search
    _on_global_search = CenterArea._on_global_search
    _on_global_search_enter = CenterArea._on_global_search_enter

    def __init__(self):
        super().__init__()
        self.cards = {}
        self.card_categories = {}
        self.plancia_tabs = _FakeTabs(len(PLANCIA_CATEGORIES))
        self.global_search = _FakeSearch("")
        self._cat = None
        self.opened = []
        self.search_category = self

    def currentData(self):
        return self._cat

    def open_panel(self, key):
        self.opened.append(key)


def _setup_host():
    app = QApplication.instance() or QApplication([])
    host = _Host()
    hw_key = PLANCIA_CATEGORIES[-1]["key"]
    op_key = PLANCIA_CATEGORIES[0]["key"]
    host.cards = {}
    host.card_categories = {}
    for cat in PLANCIA_CATEGORIES:
        host.cards[cat["key"]] = _FakeCard([cat["title"]])
        host.card_categories[cat["key"]] = cat["key"]
    host.cards["skills"] = _FakeCard(["Skill   Operative", "gestione"])
    host.card_categories["skills"] = op_key
    host.cards["hardware"] = _FakeCard(["Ventole e temperature"])
    host.card_categories["hardware"] = hw_key
    return app, host


def test_card_search_haystack_normalizza_testo():
    app, host = _setup_host()
    try:
        card = _FakeCard(["  Ciao   MONDO ", "Due   righe"])
        assert host._card_search_haystack(card) == "ciao mondo due righe"
    finally:
        host.deleteLater()
    assert app is not None


def test_filtro_query_seleziona_scheda_categoria():
    app, host = _setup_host()
    try:
        visible = host._apply_card_search_filter("ventole", None)
        assert visible == {"hardware"}
        assert host.cards["skills"].visible is False
        assert host.cards["hardware"].visible is True
        assert "2px solid #2563eb" in host.cards["hardware"].styleSheet()
        assert host.cards["skills"].styleSheet() == "ORIG"

        host._update_plancia_tabs_for_search(visible, "ventole", None)
        hw_idx = len(PLANCIA_CATEGORIES) - 1
        assert host.plancia_tabs.isTabVisible(hw_idx) is True
        assert host.plancia_tabs.isTabVisible(0) is False
        assert host.plancia_tabs.current == hw_idx

        visible = host._apply_card_search_filter("", None)
        assert visible == set(host.cards)
        assert host.cards["hardware"].styleSheet() == "ORIG"
        host._update_plancia_tabs_for_search(visible, "", None)
        assert all(host.plancia_tabs.isTabVisible(i)
                   for i in range(len(PLANCIA_CATEGORIES)))
    finally:
        host.deleteLater()
    assert app is not None


def test_filtro_categoria_e_on_global_search():
    app, host = _setup_host()
    try:
        host.global_search = _FakeSearch("skill")
        host._on_global_search()
        assert host.cards["skills"].visible is True
        assert host.cards["hardware"].visible is False
        assert host.plancia_tabs.current == 0

        host.global_search = _FakeSearch("ventole")
        host._on_global_search_enter()
        assert host.opened == ["hardware"]
    finally:
        host.deleteLater()
    assert app is not None
