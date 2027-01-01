# -*- coding: utf-8 -*-
"""Test offline per il modello uniforme approvazioni (punto 7)."""
from __future__ import annotations

import json
import logging
from pathlib import Path

from SAFETY import approvals
from SAFETY.security import validate_bash_command
from CORE.tools import ToolSet

logger = logging.getLogger("test-approvals")
logger.addHandler(logging.NullHandler())


def _cfg(project: Path, state: Path) -> dict:
    return {
        "paths": {"project_root": str(project), "state_dir": str(state)},
        "routing": {"max_file_size_readable": 200000, "max_file_size_write": 2000000, "timeout_bash": 5},
        "security": {"enabled": True, "max_output_chars": 5000, "max_file_size_write": 200000,
                     "max_file_size_bytes": 2000000, "max_memory_mb": 256,
                     "allowed_commands": ["python", "ls", "cat", "git"],
                     "blocked_patterns": [], "max_bash_timeout": 30},
        "git": {"auto_commit": False},
    }


def _setup(tmp_path):
    project = tmp_path / "project"
    state = tmp_path / "state"
    (project / "SAFETY").mkdir(parents=True, exist_ok=True)
    (project / "CONFIG").mkdir(parents=True, exist_ok=True)
    (project / "CORE").mkdir(parents=True, exist_ok=True)
    state.mkdir(parents=True, exist_ok=True)
    return ToolSet(_cfg(project, state), logger), project, state


def test_classify_bash_command_levels():
    assert approvals.classify_bash_command("ls -la")["level"] == "L0"
    assert approvals.classify_bash_command("git status")["level"] == "L0"
    assert approvals.classify_bash_command("python main.py")["level"] == "L1"
    d = approvals.classify_bash_command("rm -rf /tmp/x")
    assert d["level"] == "L2"
    assert approvals.requires_human(d["level"]) is True
    assert approvals.classify_bash_command("shutdown now")["level"] == "L2"
    assert approvals.classify_bash_command("mkfs.ext4 /dev/sda1")["level"] == "L2"


def test_classify_tool_action_uniforme():
    assert approvals.classify_tool_action("read_file", ["a.py"])["level"] == "L0"
    assert approvals.classify_tool_action("search", ["x"])["level"] == "L0"
    assert approvals.classify_tool_action("write_file", ["notes.txt", "x"])["level"] == "L1"
    assert approvals.classify_tool_action("edit_file", ["a.py", "a", "b"])["level"] == "L1"
    # delete normale L1, delete su path critico L2
    assert approvals.classify_tool_action("delete_file", ["tmp.txt"])["level"] == "L1"
    crit = approvals.classify_tool_action("delete_file", ["SAFETY/security.py"])
    assert crit["level"] == "L2"
    assert crit["requires_human"] is True
    crit2 = approvals.classify_tool_action("move_file", ["a.py", "CONFIG/config.toml"])
    assert crit2["level"] == "L2"
    # bash passa attraverso classify_bash_command
    bash = approvals.classify_tool_action("run_bash", ["rm -rf project"])
    assert bash["level"] == "L2"
    assert "bash" in bash


def test_validate_bash_command_usa_modello_uniforme(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    (root / "main.py").write_text("print('hi')\n", encoding="utf-8")
    # comandi distruttivi: bloccati (dal modello uniforme L2 e/o dalla blacklist)
    for cmd in ["rm -rf /tmp/x", "shutdown now", "mkfs.ext4 /dev/sda1", "dd if=/dev/zero of=x"]:
        ok, reason = validate_bash_command(cmd, root)
        assert not ok, cmd
        assert reason
    # comandi normali: ammessi
    ok, reason = validate_bash_command("ls", root)
    assert ok, reason
    ok, reason = validate_bash_command("python main.py", root)
    assert ok, reason


def test_delete_critical_path_requires_approval_and_can_be_approved(tmp_path):
    tools, project, state = _setup(tmp_path)
    target = project / "SAFETY" / "x.py"
    target.write_text("x = 1\n", encoding="utf-8")

    res = tools.delete_file("SAFETY/x.py")
    assert res.startswith("ERROR: APPROVAL_REQUIRED[L2]")
    assert "request_id=" not in res.lower()  # usa id=...
    assert "id=" in res
    assert target.exists()

    store_path = approvals._store_path(project)
    store = json.loads(store_path.read_text(encoding="utf-8"))
    pending = [r for r in store["pending"].values() if r.get("status") == "pending"]
    assert len(pending) == 1
    req = pending[0]
    assert req["tool"] == "delete_file"
    assert req["level"] == "L2"

    listed = tools.list_action_approvals()
    assert req["id"] in listed

    approved = tools.approve_action_request(req["id"], actor="test")
    assert approved.startswith("OK: approved action request")

    # dopo approvazione la stessa azione passa
    res2 = tools.delete_file("SAFETY/x.py")
    assert res2.startswith("OK: deleted")
    assert not target.exists()


def test_normal_delete_still_works_without_approval(tmp_path):
    tools, project, _ = _setup(tmp_path)
    target = project / "tmp.txt"
    target.write_text("ciao", encoding="utf-8")
    res = tools.delete_file("tmp.txt")
    assert res.startswith("OK: deleted")
    assert not target.exists()

def test_approval_gate_fail_closed_on_classifier_error(tmp_path, monkeypatch):
    tools, project, _ = _setup(tmp_path)
    target = project / "tmp.txt"
    target.write_text("ciao", encoding="utf-8")

    def boom(*a, **k):
        raise RuntimeError("classifier broken")

    monkeypatch.setattr(approvals, "classify_tool_action", boom)
    res = tools.delete_file("tmp.txt")
    assert "fail-closed" in res.lower()
    assert res.startswith("ERROR")
    assert target.exists(), "azione non deve partire se la classificazione fallisce"


def test_approval_gate_fail_closed_on_request_error(tmp_path, monkeypatch):
    tools, project, _ = _setup(tmp_path)
    target = project / "SAFETY" / "x.py"
    target.write_text("x = 1\n", encoding="utf-8")

    def boom(*a, **k):
        raise RuntimeError("store broken")

    monkeypatch.setattr(approvals, "request_approval", boom)
    res = tools.delete_file("SAFETY/x.py")
    assert "fail-closed" in res.lower()
    assert target.exists()



def test_move_critical_path_requires_approval(tmp_path):
    tools, project, _ = _setup(tmp_path)
    src = project / "a.py"
    src.write_text("x = 1\n", encoding="utf-8")
    dst = project / "CONFIG" / "generated.py"
    res = tools.move_file("a.py", "CONFIG/generated.py")
    assert res.startswith("ERROR: APPROVAL_REQUIRED[L2]")
    assert src.exists()
    assert not dst.exists()


def test_approval_store_roundtrip(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    decision = {"level": "L2", "reason": "test"}
    rec = approvals.request_approval(project, tool="delete_file", args=["SAFETY/x.py"], decision=decision)
    assert rec["status"] == "pending"
    assert approvals.is_approved(project, tool="delete_file", args=["SAFETY/x.py"]) is False
    out = approvals.approve(project, rec["id"], actor="human")
    assert out["ok"] is True
    assert approvals.is_approved(project, tool="delete_file", args=["SAFETY/x.py"]) is True
    # idempotente / unknown
    bad = approvals.approve(project, "missing", actor="human")
    assert bad["ok"] is False
