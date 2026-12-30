"""test_chat_system_prompt.py — toggle e contenuto del system prompt chat."""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt6.QtWidgets import QApplication, QHBoxLayout  # noqa: E402

import GUI.chat_panel as chat_panel_mod  # noqa: E402
from CORE import chat_context  # noqa: E402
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


def test_compose_system_prompt_chat_base_custom_e_contesto(monkeypatch):
    base_only = chat_context.compose_system_prompt("", [], [])
    assert base_only == chat_context.CHAT_SYSTEM_PROMPT

    monkeypatch.setattr(
        chat_context, "build_context",
        lambda tools, skills: ("CONTESTO:" + ",".join(tools + skills))
        if tools or skills else "")
    full = chat_context.compose_system_prompt(
        "Regole custom", ["read_file"], ["py-gui-scaffold"])
    assert full.startswith(chat_context.CHAT_SYSTEM_PROMPT)
    assert "Regole custom" in full
    assert "CONTESTO:read_file,py-gui-scaffold" in full
    assert full.index("Regole custom") < full.index("CONTESTO:")


def test_pulsante_system_prompt_nascosto_e_toggle_mostra_contenuto(monkeypatch):
    p = _make_panel(monkeypatch)
    try:
        btn = p.system_prompt_toggle_btn
        assert btn.text() == "📝 System prompt"
        assert btn.isCheckable()
        assert not btn.isChecked()
        outer = p.rag_test_btn.parentWidget().layout()
        row = next(
            outer.itemAt(i).layout() for i in range(outer.count())
            if isinstance(outer.itemAt(i).layout(), QHBoxLayout)
            and outer.itemAt(i).layout().indexOf(p.rag_test_btn) >= 0)
        assert row.indexOf(btn) == row.indexOf(p.rag_test_btn) + 1
        assert btn.geometry().x() > p.rag_test_btn.geometry().x()
        assert p.system_prompt_section.isHidden()
        assert p.system_prompt_preview.isReadOnly()
        assert not p.system_input.isVisible()

        btn.click()
        QApplication.instance().processEvents()
        assert btn.isChecked()
        assert not p.system_prompt_section.isHidden()
        assert p.system_input.isVisible()
        text = p.system_prompt_preview.toPlainText()
        assert chat_panel_mod.chat_ctx.CHAT_SYSTEM_PROMPT in text

        p.system_input.setText("Rispondi in modo poetico")
        QApplication.instance().processEvents()
        text = p.system_prompt_preview.toPlainText()
        assert chat_panel_mod.chat_ctx.CHAT_SYSTEM_PROMPT in text
        assert "Rispondi in modo poetico" in text

        btn.click()
        QApplication.instance().processEvents()
        assert not btn.isChecked()
        assert p.system_prompt_section.isHidden()
    finally:
        p.deleteLater()
        QApplication.instance().processEvents()
