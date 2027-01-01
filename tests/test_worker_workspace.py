import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from CORE.worker_workspace import check_tests_possible, workspace_snapshot, project_state, reset_task_memory


def test_tests_possible_flag_and_tests_dir(tmp_path: Path):
    assert check_tests_possible(True, tmp_path) is True
    assert check_tests_possible(False, None) is False
    assert check_tests_possible(False, tmp_path) is False
    (tmp_path / "tests").mkdir()
    assert check_tests_possible(False, tmp_path) is True


def test_workspace_snapshot_filters_budget_and_empty(tmp_path: Path):
    (tmp_path / "main.py").write_text("print('ok')\n", encoding="utf-8")
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "mod.py").write_text("x=1\n", encoding="utf-8")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_x.py").write_text("def test_x(): pass\n", encoding="utf-8")
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "__pycache__" / "a.py").write_text("junk\n", encoding="utf-8")
    (tmp_path / "GUI").mkdir()
    (tmp_path / "GUI" / "refs").mkdir(parents=True)
    (tmp_path / "GUI" / "refs" / "r.py").write_text("ref\n", encoding="utf-8")
    (tmp_path / "empty.py").write_text("", encoding="utf-8")

    snap = workspace_snapshot(tmp_path, max_files=10, max_chars=6000)
    assert "[workspace files]" in snap
    assert "--- main.py ---" in snap
    assert "pkg/mod.py" in snap
    assert "tests/test_x.py" not in snap
    assert "__pycache__" not in snap
    assert "GUI/refs/r.py" not in snap
    assert "empty.py" in snap

    small = workspace_snapshot(tmp_path, max_files=10, max_chars=20)
    assert "omesso, budget contesto" in small or "--- main.py ---" in small

    assert workspace_snapshot(tmp_path / "nope") == ""


def test_project_state_ordering_exclusions_refs_and_empty(tmp_path: Path):
    (tmp_path / "z").mkdir()
    (tmp_path / "z" / "b.py").write_text("b\n", encoding="utf-8")
    (tmp_path / "a.py").write_text("a\n", encoding="utf-8")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "x.py").write_text("x\n", encoding="utf-8")
    (tmp_path / ".byteswarm").mkdir()
    (tmp_path / ".byteswarm" / "y.py").write_text("y\n", encoding="utf-8")
    (tmp_path / "GUI" / "refs").mkdir(parents=True)
    (tmp_path / "GUI" / "refs" / "ref.py").write_text("r\n", encoding="utf-8")

    out = project_state(tmp_path)
    lines = out.splitlines()
    assert lines[0] == "a.py"
    assert "z/b.py" in lines
    assert not any(".git" in l for l in lines)
    assert not any(".byteswarm" in l for l in lines)
    assert not any(l.startswith("GUI/refs") for l in lines)
    assert "REFS: cheat sheets available — call list_refs()" in out

    empty = tmp_path / "empty"
    empty.mkdir()
    assert project_state(empty) == "(empty project)"


def test_reset_task_memory_and_wrapper_cleanup():
    class Mem:
        def __init__(self):
            self.events = [1]
            self.working = [2]
            self.long_term = [3]
            self.short_term = [4]
            self.reset_called = False
        def reset_short_term(self):
            self.reset_called = True
            self.short_term = []

    mem = Mem()
    reset_task_memory(mem)
    assert mem.events == []
    assert mem.working == []
    assert mem.long_term == [3]
    assert mem.reset_called is True

    class Mem2:
        pass
    reset_task_memory(Mem2())  # should not raise

    # wrapper behavior (thin): clears error history and calls cleanup
    class FakeWorker:
        def __init__(self):
            self.memory = Mem()
            self._error_history = ["x"]
            self.cleaned = False
        def _cleanup_error_context_file(self):
            self.cleaned = True
        def _reset_task_memory(self):
            from CORE.worker_workspace import reset_task_memory as _rtm
            _rtm(self.memory)
            self._error_history = []
            self._cleanup_error_context_file()

    fw = FakeWorker()
    fw._reset_task_memory()
    assert fw.memory.events == []
    assert fw._error_history == []
    assert fw.cleaned is True
