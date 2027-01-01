# -*- coding: utf-8 -*-
"""SEC-05: runtime_verifier.verify_tests esegue in sandbox (fail-closed)."""
from __future__ import annotations

import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE import sandbox  # noqa: E402
from CORE.runtime_verifier import RuntimeVerifier  # noqa: E402


def _log():
    return logging.getLogger("test-rv-sandbox")


def test_verify_tests_runs_in_sandbox(tmp_path):
    if not sandbox.is_available():
        import pytest
        pytest.skip("bubblewrap non disponibile")
    (tmp_path / "test_ok.py").write_text("def test_ok():\n    assert 1 == 1\n", encoding="utf-8")
    v = RuntimeVerifier(tmp_path, _log())
    out = v.verify_tests(tmp_path / "test_ok.py")
    assert out.startswith("OK:")


def test_verify_tests_fail_closed_when_sandbox_unavailable(tmp_path, monkeypatch):
    (tmp_path / "test_ok.py").write_text("def test_ok():\n    assert 1 == 1\n", encoding="utf-8")
    def _boom(*a, **k):
        raise sandbox.SandboxError("bwrap missing")
    monkeypatch.setattr(sandbox, "build_command", _boom)
    v = RuntimeVerifier(tmp_path, _log())
    out = v.verify_tests(tmp_path / "test_ok.py")
    assert out.startswith("ERROR:")
    assert "fail closed" in out.lower() or "sandbox" in out.lower()
