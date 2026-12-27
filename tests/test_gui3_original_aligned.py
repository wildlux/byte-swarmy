"""Regressioni per CLAUDE/byte_swarmy_gui_3_original_aligned.py.

Verifica standalone/dentro repo che zoom, etichette task e gestione
etichette in Impostazioni siano collegati anche nella variante allineata.
"""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
MODULE_PATH = ROOT / "CLAUDE" / "byte_swarmy_gui_3_original_aligned.py"


@pytest.fixture(scope="module")
def aligned(qapp):
    old_cwd = os.getcwd()
    spec = importlib.util.spec_from_file_location(
        "bswarm_gui3_original_aligned", MODULE_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    os.chdir(old_cwd)
    return mod


def test_aligned_zoom_etichette_e_impostazioni(aligned, qapp, monkeypatch,
                                               tmp_path):
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QColor
    from PyQt6.QtWidgets import QMenu

    from CORE import labels as L
    from GUI import settings_store
    from GUI import task_queue as tq

    monkeypatch.setattr(settings_store, "SETTINGS_FILE",
                        str(tmp_path / "settings.json"))
    monkeypatch.setattr(L, "LABELS_FILE", tmp_path / "labels.json")
    monkeypatch.setattr(L, "DELETED_FILE", tmp_path / "labels_deleted.json")

    prima_qss = qapp.styleSheet()
    win = aligned.Main()
    try:
        win._apply_app_stylesheet(aligned.QSS)
        stile_base = win.work_title.styleSheet()
        win._set_zoom(150)
        assert win.zoom_lbl.text() == "150%"
        assert "font-size:24.00px" in win.work_title.styleSheet()
        assert "font-size:21.00px" in qapp.styleSheet()
        win._set_zoom(100)
        assert win.work_title.styleSheet() == stile_base
        assert "font-size:14px" in qapp.styleSheet()

        stato = {
            "task-a": {
                "id": "task-a", "title": "Task label", "status": "pending",
                "labels": ["GUI"], "description": "d", "parent": None,
            },
        }
        aggiornamenti = []

        def fake_load(project_path=None):
            return [
                dict(t, labels=list(t["labels"])
                     if isinstance(t.get("labels"), list) else t.get("labels"))
                for t in stato.values()
            ]

        def fake_update(task_id, labels, project_path=None):
            aggiornamenti.append((str(task_id), list(labels)))
            stato[str(task_id)]["labels"] = list(labels)

        monkeypatch.setattr(aligned, "load_tasks", fake_load)
        monkeypatch.setattr(aligned, "update_task_labels", fake_update)
        monkeypatch.setattr(tq, "load_tasks", fake_load)
        monkeypatch.setattr(tq, "update_task_labels", fake_update)

        win._current_project_path = ""
        win._settings_refresh_labels()
        win._refresh_tasks()
        riga = win.tasks_list.topLevelItem(0).text(0)
        assert "🏷" in riga and "#GUI" in riga

        menu = QMenu(win)
        sub = menu.addMenu("🏷️ Etichetta")
        win._populate_task_label_menu(sub, "task-a")
        azione_feature = next(
            a for a in sub.actions()
            if a.text().startswith("   ") and "Feature" in a.text())
        azione_feature.trigger()
        assert aggiornamenti[-1] == ("task-a", ["GUI", "Feature"])
        win._refresh_work_page()
        assert "#GUI" in win.work_status.text()
        assert "#Feature" in win.work_status.text()

        assert aligned.SlantTabs.NAMES == [
            "🎨 Aspetto", "⚙️ Sistema", "🔧 Avanzate", "🤖 Modelli",
            "🏷️ Etichette",
        ]
        assert aligned.SlantTabs.NAMES[-1] == "🏷️ Etichette"
        assert win.labels_settings_list.count() == len(L.list_labels())

        from GUI.actors_panel import ActorsPanel
        assert "modelli" in aligned._REAL_PANELS
        assert any(t[4] == "modelli" for t in aligned.TILES)
        assert win.settings_stack.count() == len(aligned.SlantTabs.NAMES)
        assert win.settings_stack.widget(3) is win.models_settings_tab
        assert isinstance(win.models_panel, ActorsPanel)
        assert win.models_panel.llm_model.count() >= 1
        assert win.models_panel.dec_model.count() >= 1
        win.open_real_panel("modelli")
        assert len(win._open_windows) == 1
        assert isinstance(win._open_windows[-1], ActorsPanel)
        assert "Modelli" in win._open_windows[-1].windowTitle()
        win._open_windows[-1].close()

        monkeypatch.setattr(
            aligned.QInputDialog, "getText",
            staticmethod(lambda *a, **k: ("TagAligned", True)))
        monkeypatch.setattr(
            aligned.QColorDialog, "getColor",
            staticmethod(lambda *a, **k: QColor("#334455")))
        win._settings_new_label()
        assert "TagAligned" in [x["name"] for x in L.list_labels()]
        assert any(
            win.labels_settings_list.item(i).data(
                Qt.ItemDataRole.UserRole) == "TagAligned"
            for i in range(win.labels_settings_list.count()))
    finally:
        win._set_zoom(100)
        qapp.setStyleSheet(prima_qss)
        win.deleteLater()
