"""test_chat_history.py — cronologia chat: header, tasto destro e cancellazione."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtWidgets import (  # noqa: E402
    QApplication, QLabel, QPushButton,
)

import GUI.chat_panel as chat_panel_mod  # noqa: E402
from GUI.chat_panel import ChatPanel  # noqa: E402


def _make_panel(monkeypatch, patch_history=True):
    monkeypatch.setattr(ChatPanel, "_reload_models", lambda self: None)
    if patch_history:
        monkeypatch.setattr(ChatPanel, "_refresh_history_list", lambda self: None)
    monkeypatch.setattr(ChatPanel, "_load_bubble_actions_align",
                        lambda self: "right")
    monkeypatch.setattr(ChatPanel, "_fill_context_lists", lambda self: None)
    monkeypatch.setattr(ChatPanel, "_update_auto_previews", lambda self: None)
    monkeypatch.setattr(chat_panel_mod.chat_ctx, "load_auto_skill",
                        lambda: False)
    monkeypatch.setattr(chat_panel_mod.chat_ctx, "load_auto_tool",
                        lambda: False)
    p = ChatPanel()
    p.resize(1000, 600)
    p.show()
    QApplication.instance().processEvents()
    return p


class _FakeSignal:
    def __init__(self):
        self.slots = []

    def connect(self, slot):
        self.slots.append(slot)

    def emit(self, *args):
        for slot in list(self.slots):
            slot(*args)


class _FakeAction:
    def __init__(self, text):
        self._text = text
        self.triggered = _FakeSignal()

    def text(self):
        return self._text


class _FakeMenu:
    last = None

    def __init__(self, _parent=None):
        self.action_list = []
        self.pos = None
        _FakeMenu.last = self

    def addAction(self, text):
        action = _FakeAction(text)
        self.action_list.append(action)
        return action

    def exec(self, pos):
        self.pos = pos


def test_header_nuova_a_destra_e_pulsanti_in_basso_rimossi(monkeypatch):
    p = _make_panel(monkeypatch)
    try:
        title = next(
            lbl for lbl in p.findChildren(QLabel)
            if lbl.text() == "Cronologia chat")
        btn = p.new_chat_btn
        assert btn.text() == "Nuova"
        assert not hasattr(p, "del_chat_btn")
        assert "Elimina" not in [
            b.text() for b in p.findChildren(QPushButton)]
        assert btn.geometry().x() > title.geometry().x()
        assert btn.geometry().y() < p.history_list.geometry().y()
        assert abs(btn.geometry().center().y()
                   - title.geometry().center().y()) <= 6
    finally:
        p.deleteLater()
        QApplication.instance().processEvents()


def test_tasto_destro_cronologia_elimina_solo_chat_scelta(
        monkeypatch, tmp_path, qapp):
    sessions = tmp_path / "chat_history"
    sessions.mkdir()
    a = sessions / "sess_a.json"
    b = sessions / "sess_b.json"
    a.write_text(json.dumps({
        "id": "sess_a", "title": "Chat A", "updated_at": 200,
        "messages": [{"role": "user", "text": "ciao A"}],
    }), encoding="utf-8")
    b.write_text(json.dumps({
        "id": "sess_b", "title": "Chat B", "updated_at": 100,
        "messages": [{"role": "user", "text": "ciao B"}],
    }), encoding="utf-8")
    monkeypatch.setattr(ChatPanel, "_history_dir", lambda self: sessions)
    monkeypatch.setattr(chat_panel_mod, "QMenu", _FakeMenu)
    p = _make_panel(monkeypatch, patch_history=False)
    try:
        assert p.history_list.count() == 2
        p.history_list.scrollToItem(p.history_list.item(0))
        QApplication.instance().processEvents()
        item_a = next(
            p.history_list.item(i)
            for i in range(p.history_list.count())
            if p.history_list.item(i).data(Qt.ItemDataRole.UserRole)
            == str(a))
        pos = p.history_list.visualItemRect(item_a).center()
        p._show_history_context_menu(pos)
        menu = _FakeMenu.last
        assert menu is not None
        assert [act.text() for act in menu.action_list] == ["🗑️ Elimina chat"]
        assert menu.pos is not None

        menu.action_list[0].triggered.emit(False)
        assert not a.exists()
        assert b.exists()
        assert p.history_list.count() == 1

        p._chat_session_id = "sess_b"
        p._history = [{"role": "user", "text": "ciao B"}]
        item_b = p.history_list.item(0)
        p._show_history_context_menu(
            p.history_list.visualItemRect(item_b).center())
        _FakeMenu.last.action_list[0].triggered.emit(False)
        assert not b.exists()
        assert p._chat_session_id == ""
        assert p._history == []
        assert p.history_list.count() == 0
    finally:
        p.deleteLater()
        QApplication.instance().processEvents()
