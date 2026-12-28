# -*- coding: utf-8 -*-
"""Verifica comportamentale delle estrazioni in GUI/project_tab_bar.py."""

from __future__ import annotations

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
