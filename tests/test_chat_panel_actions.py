"""test_chat_panel_actions.py — azioni bolle chat: leggi/pausa/stop e copia."""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import Qt, QUrl  # noqa: E402
from PyQt6.QtGui import QTextCursor  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtTextToSpeech import QTextToSpeech  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

import GUI.chat_panel as chat_panel_mod  # noqa: E402
from GUI.chat_panel import ChatPanel  # noqa: E402

_STATE = QTextToSpeech.State


class _FakeTTS:
    def __init__(self):
        self.state_value = _STATE.Ready
        self.said = []
        self.paused = 0
        self.resumed = 0
        self.stopped = 0

    def say(self, text):
        self.said.append(text)

    def state(self):
        return self.state_value

    def pause(self):
        self.paused += 1
        self.state_value = _STATE.Paused

    def resume(self):
        self.resumed += 1
        self.state_value = _STATE.Speaking

    def stop(self):
        self.stopped += 1
        self.state_value = _STATE.Ready


def _make_panel(monkeypatch):
    monkeypatch.setattr(ChatPanel, "_reload_models", lambda self: None)
    monkeypatch.setattr(ChatPanel, "_refresh_history_list", lambda self: None)
    monkeypatch.setattr(ChatPanel, "_load_bubble_actions_align",
                        lambda self: "right")
    monkeypatch.setattr(ChatPanel, "_fill_context_lists", lambda self: None)
    monkeypatch.setattr(ChatPanel, "_update_auto_previews", lambda self: None)
    monkeypatch.setattr(chat_panel_mod.chat_ctx, "load_auto_skill",
                        lambda: False)
    monkeypatch.setattr(chat_panel_mod.chat_ctx, "load_auto_tool",
                        lambda: False)
    fake = _FakeTTS()
    monkeypatch.setattr(ChatPanel, "_get_qt_tts", lambda self: fake)
    p = ChatPanel()
    p.resize(1000, 600)
    p.show()
    QApplication.instance().processEvents()
    p.output.clear()
    p._append_card("user", "Domanda utente", meta="Tu · 12:00")
    p._append_card("ai", "Risposta AI", meta="🤖 modello · 1.0s")
    QApplication.instance().processEvents()
    return p, fake


def _cleanup(panel):
    panel.deleteLater()
    QApplication.instance().processEvents()


def test_leggi_mostra_pausa_stop_e_torna_leggi(monkeypatch):
    p, fake = _make_panel(monkeypatch)
    try:
        card_id = list(p._chat_cards)[-1]
        block = p._chat_cards[card_id]["block"]
        assert "Leggi" in block.text()
        assert "Copia" in block.text()

        p._on_chat_anchor(QUrl(f"act:read:ai:{card_id}"))
        QApplication.instance().processEvents()
        assert fake.said == ["Risposta AI"]
        text = block.text()
        assert "Pausa" in text and "Stop" in text and "Leggi" not in text
        assert "Lettura in corso" not in p.output.document().toPlainText()

        fake.state_value = _STATE.Speaking
        p._on_qt_tts_state_changed(_STATE.Speaking)
        p._on_chat_anchor(QUrl(f"act:pause:ai:{card_id}"))
        assert fake.paused == 1
        assert "Riprendi" in block.text() and "Stop" in block.text()

        p._on_chat_anchor(QUrl(f"act:pause:ai:{card_id}"))
        assert fake.resumed == 1
        assert "Pausa" in block.text() and "Riprendi" not in block.text()

        p._on_chat_anchor(QUrl(f"act:stop:ai:{card_id}"))
        assert fake.stopped == 1
        assert "Leggi" in block.text() and "Pausa" not in block.text()
        assert "Lettura vocale fermata" not in p.output.document().toPlainText()

        p._on_chat_anchor(QUrl(f"act:read:ai:{card_id}"))
        fake.state_value = _STATE.Speaking
        p._on_qt_tts_state_changed(_STATE.Speaking)
        assert "Pausa" in block.text()
        p._on_qt_tts_state_changed(_STATE.Ready)
        assert "Leggi" in block.text()
    finally:
        _cleanup(p)


def test_copia_diventa_copiato_e_torna_copia_dopo_5s(monkeypatch):
    p, _fake = _make_panel(monkeypatch)
    try:
        card_id = list(p._chat_cards)[-1]
        block = p._chat_cards[card_id]["block"]
        p._on_chat_anchor(QUrl(f"act:copy:ai:{card_id}"))
        QApplication.instance().processEvents()

        assert QApplication.clipboard().text() == "Risposta AI"
        assert "Copiato" in block.text()
        assert "Copia" not in block.text().replace("Copiato", "")
        full = p.output.document().toPlainText()
        assert "Copia in corso" not in full
        assert "Testo copiato" not in full

        timer = p._copy_timers[card_id]
        assert timer.isSingleShot()
        assert timer.isActive()
        assert timer.interval() == chat_panel_mod.COPY_FEEDBACK_MS == 5000

        p._reset_copied_label(card_id)
        assert "Copiato" not in block.text()
        assert "Copia" in block.text()
        assert card_id not in p._copy_timers
    finally:
        _cleanup(p)


def test_azioni_isolate_per_bolla_e_allineamento_preservato(monkeypatch):
    p, _fake = _make_panel(monkeypatch)
    try:
        user_id, ai_id = list(p._chat_cards)
        p._on_chat_anchor(QUrl(f"act:read:ai:{ai_id}"))
        QApplication.instance().processEvents()
        assert "Leggi" in p._chat_cards[user_id]["block"].text()
        assert "Pausa" in p._chat_cards[ai_id]["block"].text()

        p._on_chat_anchor(QUrl(f"act:copy:user:{user_id}"))
        assert QApplication.clipboard().text() == "Domanda utente"
        for card_id in (user_id, ai_id):
            align = p._chat_cards[card_id]["block"].blockFormat().alignment()
            assert align & Qt.AlignmentFlag.AlignRight
        p.grab()
    finally:
        _cleanup(p)


def test_click_stop_reale_non_svuota_la_chat(monkeypatch):
    p, _fake = _make_panel(monkeypatch)
    try:
        assert p.output.openLinks() is False
        card_id = list(p._chat_cards)[-1]
        p._on_chat_anchor(QUrl(f"act:read:ai:{card_id}"))
        QApplication.instance().processEvents()
        doc = p.output.document()
        stop_pos = None
        block = doc.begin()
        while block.isValid():
            it = block.begin()
            while not it.atEnd():
                href = it.fragment().charFormat().anchorHref()
                if href.startswith("act:stop:ai:"):
                    stop_pos = it.fragment().position() + 1
                it += 1
            block = block.next()
        assert stop_pos is not None
        cursor = QTextCursor(doc)
        cursor.setPosition(stop_pos)
        p.output.ensureCursorVisible()
        QApplication.instance().processEvents()
        rect = p.output.cursorRect(cursor)
        QTest.mouseClick(
            p.output.viewport(), Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier, rect.center())
        QApplication.instance().processEvents()

        assert not doc.isEmpty()
        plain = p.output.toPlainText()
        assert "Domanda utente" in plain
        assert "Risposta AI" in plain
        assert "Leggi" in plain
    finally:
        _cleanup(p)
