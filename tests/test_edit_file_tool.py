# -*- coding: utf-8 -*-
"""Test offline per ToolSet.edit_file / patch atomico (old->new)."""
from __future__ import annotations

import logging
import shutil
import tempfile
import unittest
from pathlib import Path

from CORE.tools import ToolSet


def _cfg(project: Path, state: Path) -> dict:
    return {
        "paths": {
            "project_root": str(project),
            "state_dir": str(state),
            "backups_dir": str(state / "backups"),
            "git_dir": str(project),
        },
        "routing": {"max_file_size_readable": 200000, "max_file_size_write": 2000000},
        "security": {"allowed_commands": ["python", "pytest", "ls", "cat"], "blocked_patterns": [], "max_bash_timeout": 30},
        "git": {"auto_commit": False},
    }


class TestEditFile(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.project = self.tmp / "project"
        self.project.mkdir()
        self.state = self.tmp / "state"
        self.state.mkdir()
        self.tools = ToolSet(_cfg(self.project, self.state), logging.getLogger("test-edit-file"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_edit_file_replaces_once(self):
        p = self.project / "a.py"
        p.write_text("def foo():\n    return 1\n", encoding="utf-8")
        res = self.tools.edit_file("a.py", "return 1", "return 2")
        self.assertTrue(res.startswith("OK:"), res)
        self.assertIn("return 2", p.read_text(encoding="utf-8"))

    def test_edit_file_fails_when_old_missing(self):
        p = self.project / "a.py"
        p.write_text("x = 1\n", encoding="utf-8")
        res = self.tools.edit_file("a.py", "y = 2", "y = 3")
        self.assertTrue(res.startswith("ERROR"))
        self.assertIn("x = 1", p.read_text(encoding="utf-8"))

    def test_edit_file_fails_on_multiple_matches_without_replace_all(self):
        p = self.project / "a.py"
        p.write_text("x = 1\nx = 1\n", encoding="utf-8")
        res = self.tools.edit_file("a.py", "x = 1", "x = 2")
        self.assertTrue(res.startswith("ERROR"))
        self.assertIn("matches 2 times", res)

    def test_edit_file_replace_all(self):
        p = self.project / "a.py"
        p.write_text("x = 1\nx = 1\n", encoding="utf-8")
        res = self.tools.edit_file("a.py", "x = 1", "x = 2", replace_all=True)
        self.assertTrue(res.startswith("OK:"), res)
        self.assertEqual(p.read_text(encoding="utf-8"), "x = 2\nx = 2\n")

    def test_edit_file_rejects_same_old_new(self):
        p = self.project / "a.py"
        p.write_text("x = 1\n", encoding="utf-8")
        res = self.tools.edit_file("a.py", "x = 1", "x = 1")
        self.assertTrue(res.startswith("ERROR"))

    def test_patch_code_alias_works(self):
        p = self.project / "a.py"
        p.write_text("def f():\n    return 1\n", encoding="utf-8")
        res = self.tools.patch_code("a.py", "return 1", "return 42")
        self.assertTrue(res.startswith("OK:"), res)
        self.assertIn("return 42", p.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
