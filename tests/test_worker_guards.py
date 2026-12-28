import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from CORE.worker_guards import (
    task_file_hint,
    task_write_action,
    source_excerpt,
    project_file_excerpt,
    task_verify_marker,
    required_marker_line,
    missing_required_marker,
    write_first_hint,
    pivot_hint,
    paths_from_write_args,
)


def test_task_file_hint_explicit_and_default():
    assert task_file_hint({"description": "fix utils/math.py now"}) == "utils/math.py"
    assert task_file_hint({"description": "create something"}) == "main.py"


def test_task_write_action():
    assert task_write_action({"description": "add docstring to foo"}) == "add_docstring"
    assert task_write_action({"description": "refactor the function"}) == "patch_code"
    assert task_write_action({"description": "create a new file"}) == "write_file"


def test_source_excerpt_error_and_line_numbers():
    assert source_excerpt("ERROR: boom") == ""
    out = source_excerpt("1\tdef foo():\n2\t    return 1\n")
    assert "def foo():" in out
    assert "1\t" not in out


def test_project_file_excerpt(tmp_path: Path):
    p = tmp_path / "a.py"
    p.write_text("print('hi')\n", encoding="utf-8")
    assert project_file_excerpt("a.py", tmp_path) == "print('hi')"


def test_task_verify_marker_explicit_and_default():
    assert task_verify_marker({"expected_marker": "X"}) == "X"
    assert task_verify_marker({"description": "add validate_input"}) == "def validate_input"
    assert task_verify_marker({"description": "add greet"}) == "def greet"
    assert task_verify_marker({"description": "add pyqt signal"}) == "pyqtSignal"
    assert task_verify_marker({"description": "create a class"}) == "class "
    assert task_verify_marker({"description": "do stuff"}) == "<marker-or-text-introduced-by-the-change>"


def test_required_marker_line_only_signal():
    assert "pyqtSignal" in required_marker_line({"description": "add signal"})
    assert required_marker_line({"description": "add greet"}) == ""


def test_missing_required_marker_present_absent_not_derivable(tmp_path: Path):
    (tmp_path / "a.py").write_text("sig = pyqtSignal(int)\n", encoding="utf-8")
    task = {"description": "add signal"}
    assert missing_required_marker(task, ["a.py"], tmp_path) == ""
    (tmp_path / "b.py").write_text("x=1\n", encoding="utf-8")
    assert missing_required_marker(task, ["b.py"], tmp_path) == "pyqtSignal"
    assert missing_required_marker({"description": "add greet"}, ["b.py"], tmp_path) == ""


def test_write_first_hint_patch_and_write():
    hint = write_first_hint(
        {"description": "refactor function in a.py"},
        "no writes",
        project_root="/tmp",
        read_output="1\tdef f():\n2\t    return 1\n",
        read_path="a.py",
    )
    assert "patch_code" in hint
    assert "REAL SOURCE EXCERPT" in hint
    hint2 = write_first_hint({"description": "create file"}, "no writes", project_root="/tmp")
    assert "write_file" in hint2
    assert "main.py" in hint2


def test_pivot_hint_docstring_nofile_alts():
    h = pivot_hint({"description": "add docstring"}, "patch_code", ["add_docstring", "patch_code"], wrote_file=True)
    assert "add_docstring" in h
    h2 = pivot_hint({"description": "fix bug"}, "patch_code", ["write_file", "patch_code"], wrote_file=False)
    assert "write_file" in h2
    h3 = pivot_hint({"description": "fix bug"}, "patch_code", ["read_file", "search"], wrote_file=True)
    assert "Use a different tool" in h3


def test_paths_from_write_args_edit_multi_and_single():
    assert paths_from_write_args("edit_multi", ['[{"path":"a.py","old":"x","new":"y"}]']) == ["a.py"]
    assert paths_from_write_args("edit_multi", [{"edits": [{"path": "b.py"}]}]) == ["b.py"]
    assert paths_from_write_args("edit_multi", [[{"path": "c.py"}, {"path": "c.py"}]]) == ["c.py"]
    assert paths_from_write_args("write_file", ["d.py", "content"]) == ["d.py"]
    assert paths_from_write_args("write_file", []) == []
