# -*- coding: utf-8 -*-
"""Verifica comportamentale degli helper estratti per nuovo file/cartella."""

from __future__ import annotations

import sys
from pathlib import Path

from PyQt6.QtWidgets import QMessageBox

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from GUI.file_tree_drawer import FileTreeDrawer  # noqa: E402


class _FakeDrawer:
    _resolve_free_item_path = FileTreeDrawer._resolve_free_item_path
    _new_item_target_dir = FileTreeDrawer._new_item_target_dir


class _FakeIndex:
    def __init__(self, valid=True, item=None):
        self._valid = valid
        self._item = item

    def isValid(self):
        return self._valid

    def siblingAtColumn(self, _col):
        return self


class _FakeItem:
    def __init__(self, path):
        self._path = path

    def data(self, _role):
        return self._path


class _FakeModel:
    def __init__(self, items=None, root_path=""):
        self._items = items or {}
        self._root_path = root_path

    def itemFromIndex(self, index):
        return index._item


class _FakeSelection:
    def __init__(self, index):
        self._index = index

    def currentIndex(self):
        return self._index


class _FakeTree:
    def __init__(self, index):
        self._selection = _FakeSelection(index)

    def selectionModel(self):
        return self._selection


def test_resolve_free_item_path_nuovo_file(tmp_path):
    drawer = _FakeDrawer()
    result = drawer._resolve_free_item_path(str(tmp_path), "note.txt", is_folder=False)
    assert result == str(tmp_path / "note.txt")


def test_resolve_free_item_path_file_esistente_suggerisce_progressivo(tmp_path, monkeypatch):
    (tmp_path / "note.txt").write_text("", encoding="utf-8")
    (tmp_path / "note (1).txt").write_text("", encoding="utf-8")
    seen = {}

    def _yes(parent, title, msg, buttons):
        seen["title"] = title
        seen["msg"] = msg
        return QMessageBox.StandardButton.Yes

    monkeypatch.setattr("GUI.file_tree_drawer.QMessageBox.question", _yes)
    drawer = _FakeDrawer()
    result = drawer._resolve_free_item_path(str(tmp_path), "note.txt", is_folder=False)
    assert result == str(tmp_path / "note (2).txt")
    assert "note (2).txt" in seen["msg"]


def test_resolve_free_item_path_cartella_esistente_rifiutata(tmp_path, monkeypatch):
    (tmp_path / "src").mkdir()
    monkeypatch.setattr(
        "GUI.file_tree_drawer.QMessageBox.question",
        lambda *a, **k: QMessageBox.StandardButton.No,
    )
    drawer = _FakeDrawer()
    assert drawer._resolve_free_item_path(str(tmp_path), "src", is_folder=True) is None


def test_new_item_target_dir_selezione_cartella(tmp_path):
    sub = tmp_path / "sub"
    sub.mkdir()
    idx = _FakeIndex(item=_FakeItem(str(sub)))
    drawer = _FakeDrawer()
    drawer.tree = _FakeTree(idx)
    drawer.model = _FakeModel()
    assert drawer._new_item_target_dir() == str(sub)


def test_new_item_target_dir_selezione_file_usa_cartella_padre(tmp_path):
    f = tmp_path / "main.py"
    f.write_text("x", encoding="utf-8")
    idx = _FakeIndex(item=_FakeItem(str(f)))
    drawer = _FakeDrawer()
    drawer.tree = _FakeTree(idx)
    drawer.model = _FakeModel()
    assert drawer._new_item_target_dir() == str(tmp_path)


def test_new_item_target_dir_fallback_root_modello(tmp_path):
    idx = _FakeIndex(valid=False)
    drawer = _FakeDrawer()
    drawer.tree = _FakeTree(idx)
    drawer.model = _FakeModel(root_path=str(tmp_path))
    assert drawer._new_item_target_dir() == str(tmp_path)
