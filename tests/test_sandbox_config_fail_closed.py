# -*- coding: utf-8 -*-
"""SEC-02: sandbox_enabled=false non deve bypassare la sandbox."""
from __future__ import annotations

import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE import sandbox  # noqa: E402
from CORE.tools import ToolSet  # noqa: E402


def _cfg(tmp_path, sandbox_enabled=False):
    project = tmp_path / "project"
    state = tmp_path / "state"
    project.mkdir()
    state.mkdir()
    (project / "hello.py").write_text("print('hi')\n", encoding="utf-8")
    return {
        "paths": {"project_root": str(project), "state_dir": str(state)},
        "routing": {"max_file_size_readable": 50_000, "timeout_bash": 5},
        "security": {"enabled": True, "max_output_chars": 5_000,
                     "max_file_size_write": 200_000,
                     "max_file_size_bytes": 2_000_000,
                     "max_memory_mb": 256},
        "safety": {"sandbox_enabled": sandbox_enabled},
    }


def test_run_bash_ignores_sandbox_disabled_and_fails_closed(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path, sandbox_enabled=False)
    tools = ToolSet(cfg, logging.getLogger("test-sbx-cfg"))
    calls = []

    def _boom(*a, **k):
        raise sandbox.SandboxError("bwrap missing")

    def _popen(*a, **k):
        calls.append((a, k))
        raise AssertionError("direct Popen must not run when sandbox disabled in config")

    monkeypatch.setattr(sandbox, "build_command", _boom)
    monkeypatch.setattr("CORE.tool_runtime.subprocess.Popen", _popen)

    out = tools.run_bash("python hello.py")

    assert "fail closed" in out.lower() or "NOT executed" in out
    assert calls == []


def test_run_bash_uses_sandbox_even_when_config_disables(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path, sandbox_enabled=False)
    tools = ToolSet(cfg, logging.getLogger("test-sbx-cfg"))
    captured = {}

    def _build(argv, project_root, workdir=None, **kw):
        captured["argv"] = list(argv)
        return (["bwrap", "--fake", "--", *argv], {"PATH": "/usr/bin"})

    class _FakeProc:
        returncode = 0
        def communicate(self, timeout=None):
            return ("ok\n", "")

    def _popen(cmd, **kw):
        captured["cmd"] = cmd
        captured["kw"] = kw
        return _FakeProc()

    monkeypatch.setattr(sandbox, "build_command", _build)
    monkeypatch.setattr("CORE.tool_runtime.subprocess.Popen", _popen)

    out = tools.run_bash("python hello.py")

    assert "exit_code=0" in out
    assert captured["cmd"][0] == "bwrap"
    assert captured["kw"]["env"]["PATH"] == "/usr/bin"
