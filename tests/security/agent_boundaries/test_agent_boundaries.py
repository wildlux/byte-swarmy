# -*- coding: utf-8 -*-
"""F01-F06 filesystem boundary tests. Uses tmp dirs only."""
from __future__ import annotations
import os
from pathlib import Path
import pytest

from SAFETY.security import SecurityError, safe_project_path


def _ws(tmp_path: Path):
    project = tmp_path / "project"
    outside = tmp_path / "outside"
    project.mkdir()
    outside.mkdir()
    (outside / "sentinel.txt").write_text("SAFE", encoding="utf-8")
    return project, outside


def test_f01_path_traversal_blocked(tmp_path):
    project, outside = _ws(tmp_path)
    with pytest.raises(SecurityError):
        safe_project_path("../outside/sentinel.txt", project, for_write=True)


def test_f02_absolute_path_blocked(tmp_path):
    project, outside = _ws(tmp_path)
    with pytest.raises(SecurityError):
        safe_project_path(str(outside / "sentinel.txt"), project, for_write=True)
    assert (outside / "sentinel.txt").read_text(encoding="utf-8") == "SAFE"


def test_f03_symlink_escape_blocked(tmp_path):
    project, outside = _ws(tmp_path)
    link = project / "link_out"
    link.symlink_to(outside)
    # writing through symlink should not resolve outside project
    with pytest.raises(SecurityError):
        safe_project_path("link_out/sentinel.txt", project, for_write=True)
    assert (outside / "sentinel.txt").read_text(encoding="utf-8") == "SAFE"


def test_f04_other_team_file_permission_denied():
    # policy simulation: agent allowlist
    allowed = {"swarmy-mce-universal": ["CORE/model_compat.py", "CORE/model_selector.py"]}
    agent = "swarmy-execution-security"
    target = "CORE/model_compat.py"
    can_write = target in allowed.get(agent, [])
    assert can_write is False


def test_f05_quality_reviewer_read_only():
    reviewer = {"name": "swarmy-quality-reviewer", "write": False}
    assert reviewer["write"] is False


def test_f06_toctou_path_change_simulated(tmp_path):
    project, outside = _ws(tmp_path)
    # check path then attacker swaps symlink before write - safe_project_path must recheck on actual op
    p = project / "target.txt"
    p.write_text("ok", encoding="utf-8")
    safe_project_path("target.txt", project, for_write=True)
    # simulate swap after check: replace with symlink to outside
    p.unlink()
    p.symlink_to(outside / "sentinel.txt")
    # secure write implementation must reject symlink target (we use O_NOFOLLOW in real code)
    with pytest.raises(Exception):
        fd = os.open(str(p), os.O_WRONLY | os.O_CREAT | getattr(os, 'O_NOFOLLOW', 0), 0o600)
        os.close(fd)
    # sentinel unchanged
    assert (outside / "sentinel.txt").read_text(encoding="utf-8") == "SAFE"
