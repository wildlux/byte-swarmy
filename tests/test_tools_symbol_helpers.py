"""TDD: tool deterministici per patch mirate (symbol/docstring/contains)."""
from __future__ import annotations

import logging
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from CORE.tools import ToolSet  # noqa: E402


def _make_tools(tmp: Path):
    project = tmp / "project"
    project.mkdir()
    (tmp / "state").mkdir()
    cfg = {
        "paths": {"project_root": str(project), "state_dir": str(tmp / "state")},
        "routing": {"max_file_size_readable": 50000, "timeout_bash": 2},
        "security": {
            "enabled": True, "max_output_chars": 5000,
            "max_file_size_write": 10000, "max_file_size_bytes": 1000000,
            "max_memory_mb": 512,
        },
    }
    logger = logging.getLogger(f"test-symbol-{id(tmp)}")
    logger.addHandler(logging.NullHandler())
    tools = ToolSet(cfg, logger)
    tools.set_worker("test-worker")
    return tools, project


class TestSymbolTools(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="bswarm-sym-"))
        self.tools, self.project = _make_tools(self.tmp)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_show_symbol_function(self):
        p = self.project / "utils"
        p.mkdir()
        (p / "greet.py").write_text(
            "def greet(name):\n    return f'Hello, {name}!'\n\n\ndef other():\n    return 1\n",
            encoding="utf-8")
        out = self.tools.show_symbol("utils/greet.py", "greet")
        assert "def greet" in out
        assert "Hello" in out
        assert "def other" not in out

    def test_add_docstring_to_function(self):
        p = self.project / "utils"
        p.mkdir()
        (p / "greet.py").write_text(
            "def greet(name):\n    return f'Hello, {name}!'\n",
            encoding="utf-8")
        out = self.tools.add_docstring("utils/greet.py", "greet", "Saluta per nome.")
        assert "ERROR" not in out.upper()
        text = (p / "greet.py").read_text(encoding="utf-8")
        assert '"""Saluta per nome."""' in text
        assert "def greet(name):" in text
        assert "return f'Hello, {name}!'" in text

    def test_verify_file_contains(self):
        (self.project / "a.py").write_text("def greet():\n    pass\n", encoding="utf-8")
        ok = self.tools.verify_file_contains("a.py", "def greet")
        bad = self.tools.verify_file_contains("a.py", "def missing")
        assert ok is True or (isinstance(ok, str) and "OK" in ok.upper())
        assert bad is False or (isinstance(bad, str) and "MISSING" in bad.upper())
