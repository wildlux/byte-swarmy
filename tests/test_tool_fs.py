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


def test_list_and_find_files(tmp_path: Path):
    ts = _mk(tmp_path)
    ts.write_file("a.py", "x=1\n")
    ts.write_file("pkg/b.py", "y=2\n")
    ls = ts.list_files(".")
    assert "a.py" in ls
    found = ts.find_files("*.py")
    assert "a.py" in found


def test_read_file_slice(tmp_path: Path):
    ts = _mk(tmp_path)
    ts.write_file("a.py", "l1\nl2\nl3\n")
    out = ts.read_file_slice("a.py", 2, 2)
    assert "l2" in out
