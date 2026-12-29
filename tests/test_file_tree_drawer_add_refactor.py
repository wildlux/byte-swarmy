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


from PyQt6.QtCore import QObject


class _MenuDrawer(QObject):
    _add_task_primary_actions = FileTreeDrawer._add_task_primary_actions
    _add_task_manage_actions = FileTreeDrawer._add_task_manage_actions
    _add_task_result_action = FileTreeDrawer._add_task_result_action

    def __init__(self):
        super().__init__()
        self.calls = []

    def _show_task_details(self, task_id):
        self.calls.append(("details", task_id))

    def _restart_task_with_refresh(self, task_id, item):
        self.calls.append(("restart", task_id))

    def _resume_task_with_refresh(self, task_id, item):
        self.calls.append(("resume", task_id))

    def _pause_task_with_refresh(self, task_id, item):
        self.calls.append(("pause", task_id))

    def _stop_task_with_refresh(self, task_id, item):
        self.calls.append(("stop", task_id))

    def _copy_task_id(self, task_id):
        self.calls.append(("copy", task_id))

    def _populate_task_label_menu(self, menu, task_id):
        menu.addAction("Etichetta menu")

    def _delete_task_with_refresh(self, task_id, item):
        self.calls.append(("delete", task_id))

    def _open_task_result(self, task_id):
        self.calls.append(("open", task_id))

    def _get_task_status(self, task_id):
        return "pending"


def test_context_menu_order_e_separatori_invariati():
    from PyQt6.QtWidgets import QApplication, QMenu

    app = QApplication.instance() or QApplication([])
    drawer = _MenuDrawer()
    menu = QMenu()
    drawer._add_task_primary_actions(menu, "t1", object())
    drawer._add_task_manage_actions(menu, "t1", object())
    drawer._add_task_result_action(menu, "t1")
    seq = [a.text() if not a.isSeparator() else "---" for a in menu.actions()]
    assert seq == [
        "📋 Dettagli task", "---", "🔄 Riavvia task", "⏸ Pausa task",
        "🛑 Ferma task", "📋 Copia ID task", "---", "🏷️ Etichetta", "---",
        "🗑 Elimina task", "---", "📂 Apri risultato",
    ]
    assert app is not None


def test_protected_delete_paths_includono_radice_e_progetto(tmp_path):
    from GUI import file_tree_drawer as ftd

    class _Win:
        def get_current_project_path(self):
            return str(tmp_path)

    drawer = _FakeDrawer()
    drawer.main_win = _Win()
    prot = FileTreeDrawer._protected_delete_paths(drawer)
    assert str(ftd.BASE_DIR.resolve()) in prot
    assert str(tmp_path.resolve()) in prot


def test_selected_delete_paths_preferisce_checked(tmp_path):
    class _Model:
        def checked_paths(self):
            return {"/tmp/a"}

    class _Tree:
        def selectionModel(self):
            raise AssertionError("non deve leggere la selezione se ci sono check")

    drawer = _FakeDrawer()
    drawer.model = _Model()
    drawer.tree = _Tree()
    assert FileTreeDrawer._selected_delete_paths(drawer) == {"/tmp/a"}


def test_reset_failed_tasks_in_db_riapre_solo_bloccati(tmp_path):
    import sqlite3

    db = tmp_path / "queue.db"
    con = sqlite3.connect(db)
    con.execute(
        "CREATE TABLE tasks (id TEXT, status TEXT, attempts INTEGER, "
        "last_error TEXT, failure_reason TEXT, started_at TEXT, completed_at TEXT)"
    )
    for tid, status in (("a", "failed"), ("b", "stuck"),
                        ("c", "failed_definitively"), ("d", "pending"),
                        ("e", "done")):
        con.execute(
            "INSERT INTO tasks VALUES (?, ?, 3, 'err', 'reason', 's', 'c')",
            (tid, status),
        )
    con.commit()
    con.close()

    n_reset = FileTreeDrawer._reset_failed_tasks_in_db(db)
    assert n_reset == 3

    con = sqlite3.connect(db)
    rows = dict(con.execute("SELECT id, status FROM tasks").fetchall())
    con.close()
    assert rows["a"] == rows["b"] == rows["c"] == "pending"
    assert rows["d"] == "pending" and rows["e"] == "done"
    con = sqlite3.connect(db)
    row = con.execute(
        "SELECT attempts, last_error, failure_reason, started_at, completed_at FROM tasks WHERE id='a'"
    ).fetchone()
    con.close()
    assert row == (0, None, None, None, None)


class _TreeMenuHost:
    _build_tree_context_menu = FileTreeDrawer._build_tree_context_menu
    _add_tree_clipboard_actions = FileTreeDrawer._add_tree_clipboard_actions
    _add_tree_manage_actions = FileTreeDrawer._add_tree_manage_actions


def _make_tree_menu_host():
    from PyQt6.QtWidgets import QWidget

    class _Host(QWidget, _TreeMenuHost):
        def __init__(self):
            super().__init__()
            self.calls = []
            self._file_clipboard = None
            self.main_win = None

        def _copy_item(self, path):
            self.calls.append(("copy", path))

        def _cut_item(self, path):
            self.calls.append(("cut", path))

        def _paste_item(self, clip_path, clip_mode, path):
            self.calls.append(("paste", clip_path, clip_mode, path))

        def _rename_item(self, path):
            self.calls.append(("rename", path))

        def _delete_item(self, path):
            self.calls.append(("delete", path))

    return _Host()


def test_tree_context_menu_file_e_cartella(tmp_path):
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    host = _make_tree_menu_host()
    f = tmp_path / "a.txt"
    f.write_text("x", encoding="utf-8")
    d = tmp_path / "sub"
    d.mkdir()

    menu_file = host._build_tree_context_menu(str(f), None)
    seq_file = [a.text() if not a.isSeparator() else "---"
                for a in menu_file.actions()]
    assert seq_file == [
        "✏️ Modifica file", "---", "📋 Copia", "✂️ Taglia", "📌 Incolla",
        "---", "📝 Rinomina", "🗑️ Cancella",
    ]
    paste = next(a for a in menu_file.actions() if a.text() == "📌 Incolla")
    assert paste.isEnabled() is False

    menu_dir = host._build_tree_context_menu(
        str(d), (str(f), "copy"))
    seq_dir = [a.text() if not a.isSeparator() else "---"
               for a in menu_dir.actions()]
    assert seq_dir == [
        "📋 Copia", "✂️ Taglia", "📌 Incolla", "---",
        "📝 Rinomina", "🗑️ Cancella",
    ]
    paste = next(a for a in menu_dir.actions() if a.text() == "📌 Incolla")
    assert paste.isEnabled() is True
    paste.trigger()
    assert host.calls[-1] == ("paste", str(f), "copy", str(d))
    app.processEvents()
