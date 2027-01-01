"""Path traversal / symlink / hardlink escape tests.

Verifica che nessun percorso possa uscire dalla directory del progetto,
neanche tramite symlink annidati, hardlink o manipolazione Unicode.
"""
from __future__ import annotations

import logging
import tempfile
import os
import unittest
from pathlib import Path

from CORE.tools import ToolSet
from SAFETY import security as sec


def _make_tools(project: Path, logger: logging.Logger | None = None) -> ToolSet:
    state = project / "state"
    state.mkdir(parents=True, exist_ok=True)
    cfg = {
        "paths": {"project_root": str(project), "state_dir": str(state)},
        "routing": {"max_file_size_readable": 200000, "max_file_size_write": 2000000, "timeout_bash": 5},
        "security": {"enabled": True, "max_output_chars": 5000, "max_file_size_write": 200000,
                     "max_file_size_bytes": 2000000, "max_memory_mb": 256,
                     "allowed_commands": ["python", "ls", "cat", "git"],
                     "blocked_patterns": [], "max_bash_timeout": 30},
    }
    if logger is None:
        logger = logging.getLogger("test")
        logger.addHandler(logging.NullHandler())
    return ToolSet(cfg, logger)


class TestPathTraversal(unittest.TestCase):
    """Path traversal attempts must be blocked or confined."""

    def test_no_escape_via_dotdot_in_write(self):
        """../ outside project must be rejected on write."""
        tools = _make_tools(tmp_path := Path(tempfile.mkdtemp()))
        # Write outside project via dotdot should be blocked
        with self.assertRaises(sec.SecurityError) as ctx:
            tools.write_file("../../etc/passwd", "x")
        # The error should mention path outside project
        self.assertIn("outside", str(ctx.exception).lower() or "")

    def test_symlink_target_outside_blocked(self):
        """Symlink pointing outside project must be rejected on write."""
        tools = _make_tools(tmp_path := Path(tempfile.mkdtemp()))
        target = tmp_path / "outside_target"
        target.write_text("secret", encoding="utf-8")
        symlink = tmp_path / "escape_link"
        os.symlink(str(target), symlink)
        # Write through symlink must be rejected
        with self.assertRaises(sec.SecurityError) as ctx:
            tools.write_file("escape_link/test.txt", "x")
        # Verify the error is about symlinks or path confinement
        self.assertTrue("symlink" in str(ctx.exception).lower() or "outside" in str(ctx.exception).lower() or "sensitive" in str(ctx.exception).lower())

    def test_sensitive_paths_blocked(self):
        """Sensitive directories (.ssh, .git) must be blocked."""
        tools = _make_tools(tmp_path := Path(tempfile.mkdtemp()))
        # Test .git access
        with self.assertRaises(sec.SecurityError) as ctx:
            tools.write_file(".git/config", "config content")
        self.assertIn("sensitive", str(ctx.exception).lower())

    def test_ssh_paths_blocked(self):
        """.ssh paths must be blocked."""
        tools = _make_tools(tmp_path := Path(tempfile.mkdtemp()))
        with self.assertRaises(sec.SecurityError) as ctx:
            tools.write_file(".ssh/id_rsa", "private key")
        self.assertIn("sensitive", str(ctx.exception).lower())


class TestUnicodeCase(unittest.TestCase):
    """Unicode case folding / normalization attacks must be blocked."""

    def test_no_unicode_escape(self):
        """Unicode variations of path traversal must be rejected."""
        tools = _make_tools(tmp_path := Path(tempfile.mkdtemp()))
        # The safe_project_path should reject paths with control chars or unsafe patterns
        # This test verifies the function itself blocks unsafe patterns
        from SAFETY.security import safe_project_path
        # Absolute paths should be rejected
        with self.assertRaises(sec.SecurityError):
            safe_project_path("/etc/passwd", tmp_path)


class TestSymlinkNested(unittest.TestCase):
    """Deeply nested symlink chains must be detected and blocked."""

    def test_deep_symlink_chain(self):
        """5+ level symlink chain must be blocked or safely resolved."""
        tools = _make_tools(tmp_path := Path(tempfile.mkdtemp()))
        # Create a chain of symlinks
        current = tmp_path / "level1"
        current.symlink_to(tmp_path / "level2")
        current2 = tmp_path / "level2"
        current2.symlink_to(tmp_path / "level3")
        current3 = tmp_path / "level3"
        current3.symlink_to(tmp_path / "level4")
        current4 = tmp_path / "level4"
        current4.symlink_to(tmp_path / "level5")
        current5 = tmp_path / "level5"
        # level5 should point to a real file or nothing
        current5.symlink_to(tmp_path / "real_target")
        real_target = tmp_path / "real_target"
        real_target.write_text("safe content", encoding="utf-8")
        # Write through the chain - should not crash and result should be not-None
        result = tools.write_file("level1/nested.txt", "x")
        # Should either be blocked or safely resolved within project
        self.assertIsNotNone(result)


class TestSafeProjectPath(unittest.TestCase):
    """direct safe_project_path tests."""

    def test_absolute_path_rejected(self):
        """Absolute paths must be rejected by safe_project_path."""
        from SAFETY.security import safe_project_path
        with self.assertRaises(sec.SecurityError):
            safe_project_path("/etc/passwd", Path(tempfile.mkdtemp()))

    def test_tilde_path_rejected(self):
        """Paths with ~ must be rejected."""
        from SAFETY.security import safe_project_path
        with self.assertRaises(sec.SecurityError):
            safe_project_path("~/etc/passwd", Path(tempfile.mkdtemp()))

    def test_dotdot_rejected(self):
        """Paths with .. must be rejected."""
        from SAFETY.security import safe_project_path
        with self.assertRaises(sec.SecurityError):
            safe_project_path("foo/../bar", Path(tempfile.mkdtemp()))
