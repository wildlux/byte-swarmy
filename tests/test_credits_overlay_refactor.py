"""Caratterizzazione helper estratti da CreditsOverlay.__init__."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtWidgets import QApplication, QPushButton

from GUI.credits_overlay import CreditsOverlay


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def _overlay(qapp):
    ov = CreditsOverlay()
    qapp.processEvents()
    return ov


def test_overlay_costruisce_struttura_e_timer(qapp):
    ov = _overlay(qapp)
    try:
        assert ov.objectName() == "credits_overlay"
        assert ov._credits_scroll.objectName() == "credits_film_viewport"
        assert ov._credits_film is not None
        assert ov._credits_scroll_timer.isActive()
        names = {b.objectName() for b in ov.findChildren(QPushButton)}
        assert {"credits_link_github", "credits_link_paypal",
                "credits_close_btn"} <= names
        assert len(ov._colored) >= 5
    finally:
        ov._credits_scroll_timer.stop()
        ov.deleteLater()
        qapp.processEvents()


def test_helper_card_e_chip(qapp):
    ov = _overlay(qapp)
    try:
        card = ov._make_contrib_card("👤", "Paolo Lo Bello",
                                     "Ideatore del progetto", "#4ade80")
        assert card.objectName() == "contrib_card"
        chip = ov._build_tech_chip("🦙", "Ollama", "LLM locale")
        assert chip.objectName() == "tech_chip"
    finally:
        ov._credits_scroll_timer.stop()
        ov.deleteLater()
        qapp.processEvents()


def test_apply_theme_sostituisce_placeholder_colori(qapp):
    ov = _overlay(qapp)
    try:
        ov.apply_theme("light")
        assert ov._theme == "light"
        for widget, _template, _base in ov._colored:
            assert "{color}" not in widget.styleSheet()
    finally:
        ov._credits_scroll_timer.stop()
        ov.deleteLater()
        qapp.processEvents()
