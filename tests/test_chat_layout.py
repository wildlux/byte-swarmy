"""test_chat_layout.py — posizione pulsanti e testo input della chat."""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt6.QtWidgets import QApplication, QHBoxLayout, QWidget  # noqa: E402

import GUI.chat_panel as chat_panel_mod  # noqa: E402
from GUI.cc_shell import ShellMixin  # noqa: E402
from GUI.chat_panel import ChatPanel  # noqa: E402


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
    p = ChatPanel()
    p.resize(1000, 600)
    p.show()
    QApplication.instance().processEvents()
    return p


def test_ricarica_a_destra_del_modello(monkeypatch):
    p = _make_panel(monkeypatch)
    try:
        outer = p.model_combo.parentWidget().layout()
        row = next(
            outer.itemAt(i).layout() for i in range(outer.count())
            if isinstance(outer.itemAt(i).layout(), QHBoxLayout)
            and outer.itemAt(i).layout().indexOf(p.model_combo) >= 0)
        assert row.indexOf(p.refresh_btn) == row.indexOf(p.model_combo) + 1
        assert p.refresh_btn.geometry().x() > p.model_combo.geometry().x()
        assert "modelli" in p.refresh_btn.toolTip().lower()
    finally:
        p.deleteLater()
        QApplication.instance().processEvents()


def test_placeholder_chat_semplificato_e_distinto_dallo_sciame(monkeypatch):
    p = _make_panel(monkeypatch)
    try:
        placeholder = p.input_field.placeholderText()
        assert placeholder == "💬 Scrivi un messaggio alla chat..."
        assert "Zero-token" not in placeholder
        assert placeholder != "Cosa deve fare lo Sciame di Agenti 🐝?"
        assert "chat" in p.input_field.toolTip().lower()
    finally:
        p.deleteLater()
        QApplication.instance().processEvents()


class _DummyCommandBar(ShellMixin, QWidget):
    def _setup_command_completers(self):
        pass

    def _add_command_bar_buttons(self, _lay):
        pass


def test_placeholder_sciame_con_emoji_ape_in_cc_shell(qapp):
    bar = _DummyCommandBar()
    frame = None
    try:
        frame = bar._build_command_bar()
        assert bar.cmd_input.placeholderText() == (
            "Cosa deve fare lo Sciame di Agenti 🐝?")
    finally:
        if frame is not None:
            frame.deleteLater()
        bar.deleteLater()
        QApplication.instance().processEvents()
