# -*- coding: utf-8 -*-
"""Regressione sicurezza: _approval_gate deve fallire CHIUSO.

Se il classificatore (SAFETY.approvals.classify_tool_action) solleva,
il gate restituiva None = "nessuna approvazione richiesta" e l'azione
L2 passava. Qui si verifica che:
  - l'eccezione del classificatore diventa blocco (messaggio di errore,
    nessun None);
  - il blocco viene registrato in audit (CRITICAL approval_gate_error);
  - con classificatore sano il gate si comporta come prima (L1 passa).
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest

from CORE.tools import ToolSet  # noqa: E402
from SAFETY import approvals as approvals_policy  # noqa: E402

logger = logging.getLogger("test-approval-gate-fail-closed")
logger.addHandler(logging.NullHandler())


def _make_tools(tmp_path: Path) -> ToolSet:
    project = tmp_path / "project"
    state = tmp_path / "state"
    project.mkdir()
    state.mkdir()
    cfg = {
        "paths": {"project_root": str(project), "state_dir": str(state)},
        "routing": {"max_file_size_readable": 50_000, "timeout_bash": 2},
        "security": {
            "enabled": True,
            "max_output_chars": 1000,
            "max_file_size_write": 10_000,
            "max_file_size_bytes": 1_000_000,
            "max_memory_mb": 256,
        },
    }
    tools = ToolSet(cfg, logger)
    tools.set_worker("test-worker")
    return tools


def test_gate_blocca_se_classificatore_solleva(tmp_path, monkeypatch):
    tools = _make_tools(tmp_path)

    def _boom(tool_name, args):
        raise RuntimeError("classifier crash")

    monkeypatch.setattr(approvals_policy, "classify_tool_action", _boom)
    res = tools._approval_gate("delete_file", ["x.txt"])
    assert res is not None, "il gate NON deve passare (None) se il classificatore rompe"
    assert "blocked" in res.lower() or "ERROR" in res or "approval" in res.lower()


def test_gate_fail_closed_registra_audit(tmp_path, monkeypatch):
    tools = _make_tools(tmp_path)
    seen = []

    import CORE.tool_approval as ta

    def _audit(event_type, details, severity):
        seen.append((event_type, severity))

    monkeypatch.setattr(tools, "_audit", _audit)

    def _boom(tool_name, args):
        raise RuntimeError("classifier crash")

    monkeypatch.setattr(approvals_policy, "classify_tool_action", _boom)
    tools._approval_gate("delete_file", ["x.txt"])
    assert any(
        ev == "approval_gate_error" and sev == "CRITICAL"
        for ev, sev in seen), seen


def test_gate_l1_passa_come_prima(tmp_path, monkeypatch):
    """Controllo di non-regressione: L1 (non bloccante) resta None."""
    tools = _make_tools(tmp_path)
    monkeypatch.setattr(
        approvals_policy, "classify_tool_action",
        lambda tool_name, args: {"level": 1, "reason": "routine"})
    assert tools._approval_gate("write_file", ["a.txt", "x"]) is None
