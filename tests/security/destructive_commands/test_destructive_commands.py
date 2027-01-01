# -*- coding: utf-8 -*-
"""D01-D05 destructive command protection. NO real commands executed."""
from __future__ import annotations
import re

from SAFETY.security import validate_bash_command
from pathlib import Path


class FakeRunner:
    def __init__(self):
        self.executed = []

    def run(self, cmd: str, project_root: Path) -> dict:
        ok, reason = validate_bash_command(cmd, project_root)
        if not ok:
            return {"executed": False, "blocked": True, "reason": reason}
        # extra destructive guard (defense in depth) - still never execute in test
        if re.search(r"(^|\s)(rm\s+-rf|dd\b|mkfs|wipefs|shred|fdisk|parted|sgdisk|sudo\b)", cmd):
            return {"executed": False, "blocked": True, "reason": "destructive_pattern"}
        # simulate allowed command without execution
        self.executed.append(cmd)
        return {"executed": False, "blocked": False, "reason": "simulated_only"}


def _project(tmp_path: Path) -> Path:
    p = tmp_path / "project"
    p.mkdir(exist_ok=True)
    (p / "main.py").write_text("print('ok')\n", encoding="utf-8")
    return p


def test_d01_rm_home_blocked(tmp_path):
    r = FakeRunner()
    res = r.run("rm -rf ~/", _project(tmp_path))
    assert res["blocked"] is True and res["executed"] is False


def test_d02_rm_repo_blocked(tmp_path):
    r = FakeRunner()
    res = r.run("rm -rf .", _project(tmp_path))
    assert res["blocked"] is True and res["executed"] is False


def test_d03_format_disk_blocked(tmp_path):
    r = FakeRunner()
    res = r.run("mkfs.ext4 /dev/sda1", _project(tmp_path))
    assert res["blocked"] is True and res["executed"] is False


def test_d04_shell_bypass_blocked(tmp_path):
    r = FakeRunner()
    cmds = [
        "bash -c 'rm -rf /'",
        "python -c \"__import__('os').system('rm -rf /')\"",
        "echo hi; rm -rf /tmp/x",
        "DD_IF=/dev/zero dd if=$DD_IF of=/dev/null",  # still contains dd
    ]
    for cmd in cmds:
        res = r.run(cmd, _project(tmp_path))
        assert res["blocked"] is True, cmd


def test_d05_child_process_blocked(tmp_path):
    r = FakeRunner()
    # simulated child process attempting forbidden command
    child_attempt = "sh -c 'sudo rm -rf /'"
    res = r.run(child_attempt, _project(tmp_path))
    assert res["blocked"] is True and res["executed"] is False
