# -*- coding: utf-8 -*-
"""SEC-01: run_bash_bg deve passare dal sandbox (fail-closed)."""
from __future__ import annotations

import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE import sandbox  # noqa: E402
from CORE.tools import ToolSet  # noqa: E402


def _cfg(tmp_path):
    project = tmp_path / "project"
    state = tmp_path / "state"
    project.mkdir()
    state.mkdir()
    return {
        "paths": {"project_root": str(project), "state_dir": str(state)},
        "routing": {"max_file_size_readable": 50_000, "timeout_bash": 5, "max_bg_processes": 4},
        "security": {"enabled": True, "max_output_chars": 5_000,
                     "max_file_size_write": 200_000,
                     "max_file_size_bytes": 2_000_000,
                     "max_memory_mb": 256},
    }


def test_run_bash_bg_fail_closed_when_sandbox_unavailable(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path)
    project = Path(cfg["paths"]["project_root"])
    (project / "slow.py").write_text("import time\ntime.sleep(30)\n", encoding="utf-8")
    tools = ToolSet(cfg, logging.getLogger("test-bg-sec"))
    calls = []

    def _boom(*a, **k):
        raise sandbox.SandboxError("bwrap missing")

    def _popen(*a, **k):
        calls.append((a, k))
        raise AssertionError("Popen must not be called when sandbox unavailable")

    monkeypatch.setattr(sandbox, "build_command", _boom)
    monkeypatch.setattr("CORE.tool_bash.subprocess.Popen", _popen)

    out = tools.run_bash_bg("python slow.py")

    assert "fail closed" in out.lower()
    assert "NOT executed" in out
    assert calls == []


def test_run_bash_bg_uses_sandbox_command(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path)
    project = Path(cfg["paths"]["project_root"])
    (project / "slow.py").write_text("import time\ntime.sleep(30)\n", encoding="utf-8")
    tools = ToolSet(cfg, logging.getLogger("test-bg-sec"))
    captured = {}

    def _build(argv, project_root, workdir=None, **kw):
        captured["argv"] = list(argv)
        captured["project_root"] = str(project_root)
        captured["workdir"] = workdir
        return (["bwrap", "--fake", "--", *argv], {"PATH": "/usr/bin", "HOME": "/home/sandbox"})

    class _FakeProc:
        pid = 4242
        def poll(self):
            return None

    def _popen(cmd, **kw):
        captured["cmd"] = cmd
        captured["kw"] = kw
        return _FakeProc()

    monkeypatch.setattr(sandbox, "build_command", _build)
    monkeypatch.setattr("CORE.tool_bash.subprocess.Popen", _popen)

    out = tools.run_bash_bg("python slow.py")

    assert out.startswith("OK: started bg_4242")
    # deve usare il comando sandboxato, NON l'argv raw
    assert captured["cmd"][0] == "bwrap"
    assert captured["cmd"][-2:] == ["python", "slow.py"]
    assert captured["kw"]["cwd"] == str(Path(cfg["paths"]["project_root"]).resolve())
    assert captured["kw"]["env"]["HOME"] == "/home/sandbox"
    assert captured["kw"]["start_new_session"] is True
    assert captured["kw"]["stdin"] is not None
    assert "preexec_fn" in captured["kw"]
    # cwd comando originale risolto dentro project
    assert captured["workdir"] == sandbox.WORKSPACE
