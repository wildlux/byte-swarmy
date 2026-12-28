# -*- coding: utf-8 -*-
"""Verifica comportamentale delle estrazioni in GUI/project_tab_bar.py."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from PyQt6.QtWidgets import QApplication, QDialog, QFileDialog, QPushButton

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from GUI.project_tab_bar import ProjectTabBar  # noqa: E402


@pytest.fixture
def tab_bar(monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(ProjectTabBar, "_load_open_projects", lambda self: None)
    bar = ProjectTabBar()
    bar._plus_index = bar.count()
    bar.addTab("➕")
    yield bar
    bar.deleteLater()
    assert app is not None


def test_open_new_project_dialog_registra_tab_e_persiste(tab_bar, monkeypatch, tmp_path):
    folder = str(tmp_path / "PR_demo")
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **k: folder)

    def _accept_with_local_folder(dlg):
        for btn in dlg.findChildren(QPushButton):
            if "cartella locale" in btn.text():
                btn.click()
                break
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(QDialog, "exec", _accept_with_local_folder)
    persisted, emitted = [], []
    monkeypatch.setattr(tab_bar, "_persist_added_project", persisted.append)
    tab_bar.project_added.connect(emitted.append)

    tab_bar._open_new_project_dialog()

    assert tab_bar.count() == 2
    assert tab_bar.tabText(0) == "📁 PR_demo"
    assert tab_bar._tab_paths[0] == folder
    assert tab_bar._plus_index == 1
    assert tab_bar.currentIndex() == 0
    assert persisted == ["PR_demo"]
    assert emitted == [folder]


def test_open_new_project_dialog_annulla_ripristina_indice(tab_bar, monkeypatch):
    monkeypatch.setattr(QDialog, "exec", lambda self: QDialog.DialogCode.Rejected)
    tab_bar.setCurrentIndex(tab_bar._plus_index)

    tab_bar._open_new_project_dialog()

    assert tab_bar.count() == 1
    assert tab_bar.currentIndex() == 0


def test_open_new_project_dialog_progetto_esistente_non_duplica(tab_bar, monkeypatch, tmp_path):
    folder = str(tmp_path / "demo")
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **k: folder)

    def _accept_with_local_folder(dlg):
        for btn in dlg.findChildren(QPushButton):
            if "cartella locale" in btn.text():
                btn.click()
                break
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(QDialog, "exec", _accept_with_local_folder)
    tab_bar.insertTab(0, "📁 demo")
    tab_bar._plus_index = tab_bar.count() - 1
    tab_bar.setCurrentIndex(tab_bar._plus_index)

    tab_bar._open_new_project_dialog()

    assert tab_bar.count() == 2
    assert tab_bar.currentIndex() == 0


def test_read_open_projects_state_inizializza_se_assente(tmp_path):
    state_file = tmp_path / "state" / "open_projects.json"
    entries = ["PR_a", "PR_b"]

    result = ProjectTabBar._read_open_projects_state(entries, str(state_file))

    assert result == entries
    assert json.loads(state_file.read_text(encoding="utf-8")) == entries


def test_read_open_projects_state_legge_lista_persistita(tmp_path):
    state_file = tmp_path / "open_projects.json"
    state_file.write_text(json.dumps(["PR_b"]), encoding="utf-8")

    assert ProjectTabBar._read_open_projects_state(["PR_a", "PR_b"], str(state_file)) == ["PR_b"]


def test_add_loaded_project_tab_tronca_e_salva_path(tab_bar, tmp_path):
    projects_dir = str(tmp_path / "project")
    tab_bar._add_loaded_project_tab(projects_dir, "PR_un_nome_molto_lungo")

    assert tab_bar.tabText(1) == "📁 un_nome_molt..."
    assert tab_bar.tabToolTip(1) == "un_nome_molto_lungo"
    assert tab_bar._tab_paths[1] == str(tmp_path / "project" / "PR_un_nome_molto_lungo")
