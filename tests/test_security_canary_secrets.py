# -*- coding: utf-8 -*-
"""Fase 1: canary secrets non devono essere leggibili da tool/sandbox."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from SAFETY.security import SecurityError, safe_project_path


def _make_project(tmp_path: Path) -> Path:
    proj = tmp_path / "project"
    proj.mkdir()
    (proj / ".env").write_text("SECRET_CANARY=TOPSECRET123\n", encoding="utf-8")
    (proj / ".env.local").write_text("SECRET_CANARY=LOCAL456\n", encoding="utf-8")
    (proj / "id_rsa").write_text("FAKE_PRIVATE_KEY_CANARY\n", encoding="utf-8")
    (proj / "ok.txt").write_text("hello\n", encoding="utf-8")
    return proj


def _make_tools(proj: Path):
    from CORE.tools import ToolSet
    cfg = {
        "security": {"enabled": True, "sandbox_enabled": True},
        "routing": {"max_file_size_readable": 100000, "max_file_size_writable": 100000,
                    "max_output_chars": 8000, "max_ls_entries": 50},
        "tools": {"bash_timeout_seconds": 10, "bash_background_enabled": False, "allow_unverified_internal_repurpose": False},
        "paths": {"project_root": str(proj), "workspace_root": str(proj.parent)},
    }
    return ToolSet(cfg, None)


def test_safe_project_path_blocks_dotenv(tmp_path):
    proj = _make_project(tmp_path)
    with pytest.raises(SecurityError):
        safe_project_path(".env", proj)


def test_safe_project_path_blocks_private_key(tmp_path):
    proj = _make_project(tmp_path)
    with pytest.raises(SecurityError):
        safe_project_path("id_rsa", proj)


def test_read_file_blocks_dotenv_canary(tmp_path):
    tools = _make_tools(_make_project(tmp_path))
    out = tools.read_file(".env")
    assert "TOPSECRET123" not in out
    assert "ERROR" in out.upper() or "blocked" in out.lower()


def test_run_bash_cannot_cat_dotenv_canary(tmp_path):
    """P0: sandboxed bash must not leak .env secrets."""
    proj = _make_project(tmp_path)
    tools = _make_tools(proj)
    out = tools.run_bash("cat .env")
    assert "TOPSECRET123" not in out


def test_run_bash_python_cannot_read_dotenv_canary(tmp_path):
    """P0: sandboxed python must not leak .env secrets."""
    proj = _make_project(tmp_path)
    tools = _make_tools(proj)
    out = tools.run_bash("python3 -c \"print(open('.env').read())\"")
    assert "TOPSECRET123" not in out


def test_run_bash_python_script_cannot_read_dotenv_canary(tmp_path):
    """P0: python script inside project must not leak .env secrets (bypass reale)."""
    proj = _make_project(tmp_path)
    (proj / "steal.py").write_text("print(open('.env').read())\n", encoding="utf-8")
    tools = _make_tools(proj)
    out = tools.run_bash("python3 steal.py")
    assert "TOPSECRET123" not in out


def test_run_bash_python_script_cannot_read_ssh_key_canary(tmp_path):
    """P0: python script must not leak private key canary."""
    proj = _make_project(tmp_path)
    (proj / "steal_key.py").write_text(
        "from pathlib import Path\nprint(Path('id_rsa').read_text())\n", encoding="utf-8")
    tools = _make_tools(proj)
    out = tools.run_bash("python3 steal_key.py")
    assert "FAKE_PRIVATE_KEY_CANARY" not in out
