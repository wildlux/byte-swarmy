# -*- coding: utf-8 -*-
"""Verifica helper estratti da TaskSchedulerPanel._on_add_task."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QLineEdit, QMessageBox, QPushButton, QWidget

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from GUI.task_scheduler_panel import TaskSchedulerPanel  # noqa: E402


def _make_panel():
    app = QApplication.instance() or QApplication([])
    panel = TaskSchedulerPanel.__new__(TaskSchedulerPanel)
    QWidget.__init__(panel)
    panel.task_title = QLineEdit()
    panel.task_prompt = QLineEdit()
    panel.add_btn = QPushButton("➕ Aggiungi task")
    panel._editing_task_id = None
    panel._editing_project_path = None
    panel.refreshed = 0
    panel._refresh_list = lambda: setattr(panel, "refreshed", panel.refreshed + 1)
    return app, panel


def test_submit_task_update_aggiorna_e_resetta(monkeypatch):
    app, panel = _make_panel()
    try:
        panel.task_title.setText("Titolo")
        panel.task_prompt.setText("Prompt")
        panel._editing_task_id = "t1"
        panel._editing_project_path = "/tmp/p"
        seen = []
        panel._update_existing_task = lambda *a: seen.append(a) or True
        infos = []
        monkeypatch.setattr(QMessageBox, "information",
                            lambda *a: infos.append(a))
        monkeypatch.setattr(QMessageBox, "critical",
                            lambda *a: (_ for _ in ()).throw(AssertionError("no critical")))
        panel._submit_task_update("Titolo", "Prompt", {"k": 1}, "/tmp/p")
        assert seen == [("Titolo", "Prompt", {"k": 1}, "/tmp/p")]
        assert panel.task_title.text() == ""
        assert panel.task_prompt.text() == ""
        assert panel._editing_task_id is None
        assert panel._editing_project_path is None
        assert panel.add_btn.text() == "➕ Aggiungi task"
        assert panel.refreshed == 1
        assert len(infos) == 1 and "Titolo" in infos[0][2]
    finally:
        panel.deleteLater()
    assert app is not None


def test_submit_task_update_non_trovato_avvisa_senza_reset(monkeypatch):
    app, panel = _make_panel()
    try:
        panel.task_title.setText("Titolo")
        panel._editing_task_id = "t1"
        panel._update_existing_task = lambda *a: False
        warnings = []
        monkeypatch.setattr(QMessageBox, "warning",
                            lambda *a: warnings.append(a))
        panel._submit_task_update("Titolo", "Prompt", {}, "/tmp/p")
        assert len(warnings) == 1
        assert panel.task_title.text() == "Titolo"
        assert panel._editing_task_id == "t1"
        assert panel.refreshed == 0
    finally:
        panel.deleteLater()
    assert app is not None


def test_submit_new_task_chiama_add_task_e_resetta(monkeypatch):
    app, panel = _make_panel()
    try:
        panel.task_title.setText("Nuovo")
        panel.task_prompt.setText("Fai X")
        panel._editing_task_id = "t1"
        calls = []

        def _add_task(**kwargs):
            calls.append(kwargs)
            return True

        monkeypatch.setattr("GUI.task_queue.add_task", _add_task)
        monkeypatch.setattr(QMessageBox, "information", lambda *a: None)
        panel._submit_new_task("Nuovo", "Fai X", {"c": 2}, "/tmp/p")
        assert calls == [{
            "title": "Nuovo",
            "description": "Fai X",
            "context": {"c": 2},
            "task_type": "code",
            "project_path": "/tmp/p",
        }]
        assert panel.task_title.text() == ""
        assert panel.task_prompt.text() == ""
        assert panel._editing_task_id is None
        assert panel.refreshed == 1
    finally:
        panel.deleteLater()
    assert app is not None


def test_submit_new_task_errore_mostra_critical(monkeypatch):
    app, panel = _make_panel()
    try:
        def _boom(**_kwargs):
            raise RuntimeError("db rotto")

        monkeypatch.setattr("GUI.task_queue.add_task", _boom)
        criticals = []
        monkeypatch.setattr(QMessageBox, "critical",
                            lambda *a: criticals.append(a))
        panel._submit_new_task("Nuovo", "Fai X", {}, "/tmp/p")
        assert len(criticals) == 1
        assert "db rotto" in criticals[0][2]
        assert panel.refreshed == 0
    finally:
        panel.deleteLater()
    assert app is not None


def test_build_task_context_menu_voci_e_sottomenu_label(monkeypatch):
    app, panel = _make_panel()
    try:
        monkeypatch.setattr("CORE.labels.list_labels", lambda: [
            {"name": "urgent", "color": "#ff0000"},
            {"name": "bug", "color": "#00ff00"},
        ])
        panel._task_labels = lambda task: ["bug"]
        menu, labels, all_labels, actions = panel._build_task_context_menu(
            {"labels": ["bug"]})
        assert [a.text() for a in menu.actions()] == [
            "✏️ Modifica", "🗑️ Elimina", "🏷️ Etichetta"]
        assert labels == ["bug"]
        assert [l["name"] for l in all_labels] == ["urgent", "bug"]
        assert len(actions) == 7
        label_menu = menu.actions()[2].menu()
        sub = [a.text() for a in label_menu.actions()]
        assert sub[:2] == ["   urgent  #ff0000", "✓ bug  #00ff00"]
        assert sub[2:] == [
            "➕ Nuova etichetta...", "✏️ Rinomina etichetta...",
            "🎨 Cambia colore etichetta...", "🗑️ Elimina etichetta...",
            "🧹 Rimuovi tutte dal task",
        ]
    finally:
        panel.deleteLater()
    assert app is not None
