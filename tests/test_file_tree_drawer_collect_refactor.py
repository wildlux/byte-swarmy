# -*- coding: utf-8 -*-
"""Verifica comportamentale delle estrazioni in GUI/file_tree_drawer.py."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from GUI.file_tree_drawer import FileTreeDrawer  # noqa: E402


def _make_project(base: Path):
    proj = base / "project"
    proj.mkdir(parents=True)
    for rel in ("main.py", "app.py", "readme.txt", "__pycache__/cached.pyc"):
        path = proj / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")
    return proj


def test_collect_task_files_da_commit_git_con_ordine_prioritario(tmp_path, monkeypatch):
    _make_project(tmp_path)
    now = time.time()

    class _Completed:
        stdout = "app.py\nreadme.txt\n__pycache__/cached.pyc\nmain.py\napp.py\n../escape.py\n"
        stderr = ""

    monkeypatch.setattr(
        "GUI.file_tree_drawer.subprocess.run",
        lambda *a, **k: _Completed(),
    )

    result = FileTreeDrawer._collect_task_files(
        {"id": "task-42", "started_at": now - 10, "completed_at": now},
        str(tmp_path),
    )

    assert result == ["main.py", "app.py", "readme.txt"]


def test_collect_task_files_fallback_mtime_con_finestra(tmp_path, monkeypatch):
    proj = _make_project(tmp_path)
    now = time.time()
    os.utime(proj / "main.py", (now - 10, now - 10))
    os.utime(proj / "readme.txt", (now - 10, now - 10))
    os.utime(proj / "app.py", (now - 5000, now - 5000))

    class _Empty:
        stdout = ""
        stderr = ""

    monkeypatch.setattr(
        "GUI.file_tree_drawer.subprocess.run",
        lambda *a, **k: _Empty(),
    )

    result = FileTreeDrawer._collect_task_files(
        {"id": "task-7", "started_at": now - 20, "completed_at": now},
        str(tmp_path),
    )

    assert result == ["main.py", "readme.txt"]


def test_collect_task_files_senza_cartella_project(tmp_path):
    assert FileTreeDrawer._collect_task_files({"id": "task-1"}, str(tmp_path)) == []
