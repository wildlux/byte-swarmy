import os
from pathlib import Path

from CORE.tools import ToolSet


class _Log:
    def info(self, *a, **k): pass
    def warning(self, *a, **k): pass
    def error(self, *a, **k): pass
    def debug(self, *a, **k): pass


def _mk(tmp_path: Path) -> ToolSet:
    project = tmp_path / "project"
    project.mkdir()
    cfg = {
        "paths": {"project_root": str(project)},
        "routing": {"max_file_size_readable": 50000},
        "security": {},
    }
    return ToolSet(cfg, _Log())


def test_read_write_roundtrip(tmp_path: Path):
    ts = _mk(tmp_path)
    out = ts.write_file("hello.py", "print('hi')\n")
    assert "OK" in out
    got = ts.read_file("hello.py")
    assert got == "print('hi')\n"


def test_read_missing(tmp_path: Path):
    ts = _mk(tmp_path)
    out = ts.read_file("nope.txt")
    assert out.startswith("ERROR")


def test_write_blocks_outside_project(tmp_path: Path):
    ts = _mk(tmp_path)
    out = ts.write_file("../evil.py", "x=1\n")
    assert out.startswith("ERROR")


def test_edit_file_replaces_once(tmp_path: Path):
    ts = _mk(tmp_path)
    ts.write_file("a.py", "x = 1\n")
    out = ts.edit_file("a.py", "x = 1", "x = 2")
    assert "OK" in out
    assert ts.read_file("a.py") == "x = 2\n"
from pathlib import Path
from CORE.tools import ToolSet

class _Log:
    def info(self, *a, **k): pass
    def warning(self, *a, **k): pass
    def error(self, *a, **k): pass
    def debug(self, *a, **k): pass

def _mk(tmp_path: Path) -> ToolSet:
    project = tmp_path / "project"
    project.mkdir()
    cfg = {
        "paths": {"project_root": str(project)},
        "routing": {"max_file_size_readable": 50000},
        "security": {},
    }
    return ToolSet(cfg, _Log())


def test_patch_code(tmp_path: Path):
    ts = _mk(tmp_path)
    ts.write_file("a.py", "x = 1\n")
    out = ts.patch_code("a.py", "x = 1", "x = 2")
    assert "OK" in out
    assert ts.read_file("a.py") == "x = 2\n"


def test_edit_multi(tmp_path: Path):
    ts = _mk(tmp_path)
    ts.write_file("a.py", "a=1\nb=2\n")
    out = ts.edit_multi([{"path": "a.py", "old": "a=1", "new": "a=9"}])
    assert "OK" in out
    assert "a=9" in ts.read_file("a.py")

def test_write_blocks_stub_overwrite_real_code(tmp_path: Path):
    ts = _mk(tmp_path)
    real = "def foo():\n    return 1\n"
    out = ts.write_file("m.py", real)
    assert "OK" in out
    stub = "import os\n\ndef foo():\n    pass\n"
    out2 = ts.write_file("m.py", stub)
    assert out2.startswith("ERROR")
    assert "blocked" in out2.lower() or "real code" in out2.lower()
    assert ts.read_file("m.py") == real
