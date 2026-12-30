"""test_chat_panel_bubbles.py — smoke offscreen bolle chat e allineamenti."""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt6.QtWidgets import QApplication  # noqa: E402

import GUI.chat_panel as chat_panel_mod  # noqa: E402
from GUI.chat_panel import ChatPanel  # noqa: E402


def _make_panel(monkeypatch):
    # Isola il pannello da ollama, cronologia salvata e preferenze reali.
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
    app = QApplication.instance()
    app.processEvents()
    return p


def _bubble_rects(panel):
    """Frame tabella corretti dall'offset cellPadding di Qt."""
    doc = panel.output.document()
    layout = doc.documentLayout()
    root = doc.rootFrame()
    out = []
    it = root.begin()
    while not it.atEnd():
        frame = it.currentFrame()
        if frame is not None and frame is not root:
            rect = layout.frameBoundingRect(frame)
            pad = float(frame.format().cellPadding()) if hasattr(
                frame, "format") else 0.0
            rect = rect.translated(-pad, -pad)
            out.append((panel.output._role_for_frame(frame), rect))
        it += 1
    return out


def test_bubble_paint_no_error_e_allineamenti_simmetrici(monkeypatch):
    p = _make_panel(monkeypatch)
    try:
        p.output.clear()
        p._append_card("user", "Domanda utente", meta="Tu · 12:00")
        p._append_card("ai", "Risposta AI", meta="🤖 modello · 1.0s")
        QApplication.instance().processEvents()
        p.output.verticalScrollBar().setValue(0)
        p.output.viewport().repaint()
        QApplication.instance().processEvents()
        # grab() esegue paintEvent: prima del fix sollevava TypeError
        p.grab()

        rects = _bubble_rects(p)
        assert [role for role, _ in rects] == ["user", "ai"]
        user_rect = rects[0][1]
        ai_rect = rects[1][1]
        vp_w = p.output.viewport().width()
        assert abs(ai_rect.left()) <= 1.0
        assert abs(user_rect.right() - vp_w) <= 1.0
        assert abs(user_rect.width() - ai_rect.width()) <= 1.0
        for _role, rect in rects:
            drawn = rect.adjusted(4, 2, -4, -2)
            assert drawn.left() >= 0
            assert drawn.right() <= vp_w
    finally:
        p.deleteLater()
        QApplication.instance().processEvents()


def test_bubble_paint_con_scroll_e_molti_messaggi(monkeypatch):
    p = _make_panel(monkeypatch)
    try:
        p.output.clear()
        for i in range(8):
            role = "user" if i % 2 == 0 else "ai"
            p._append_card(role, f"Messaggio numero {i} con testo.",
                           meta="Tu · 12:00" if role == "user"
                           else "🤖 modello · 0.1s")
        QApplication.instance().processEvents()
        sb = p.output.verticalScrollBar()
        sb.setValue(sb.maximum())
        p.output.viewport().repaint()
        QApplication.instance().processEvents()
        p.output.viewport().grab()

        rects = _bubble_rects(p)
        assert len(rects) == 8
        assert [role for role, _ in rects] == [
            "user" if i % 2 == 0 else "ai" for i in range(8)]
        vp_w = p.output.viewport().width()
        for _role, rect in rects:
            drawn = rect.adjusted(4, 2, -4, -2)
            assert drawn.left() >= 0
            assert drawn.right() <= vp_w
    finally:
        p.deleteLater()
        QApplication.instance().processEvents()
