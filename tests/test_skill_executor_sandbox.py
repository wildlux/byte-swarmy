# -*- coding: utf-8 -*-
"""SEC-05: skill_executor.verify_runtime esegue in sandbox (fail-closed)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE import sandbox  # noqa: E402
import CORE.skill_executor as se  # noqa: E402


def test_verify_runtime_runs_script(tmp_path):
    if not sandbox.is_available():
        import pytest
        pytest.skip("bubblewrap non disponibile")
    script = tmp_path / "hello.py"
    script.write_text("print('NAME=ok')\n", encoding="utf-8")
    code = script.read_text(encoding="utf-8")
    err, out = se.verify_runtime(code, script, expected_markers=[("NAME", "ok")])
    assert err is None
    assert "NAME=ok" in out


def test_verify_runtime_fail_closed_no_sandbox(tmp_path, monkeypatch):
    script = tmp_path / "hello.py"
    script.write_text("print('NAME=ok')\n", encoding="utf-8")

    def _boom(*a, **k):
        raise sandbox.SandboxError("bwrap missing")
    monkeypatch.setattr(sandbox, "build_command", _boom)

    code = script.read_text(encoding="utf-8")
    err, out = se.verify_runtime(code, script, expected_markers=[("NAME", "ok")])
    assert err is not None
    assert "fail" in err.lower() or "sandbox" in err.lower()
