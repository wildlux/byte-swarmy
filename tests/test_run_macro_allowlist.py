# -*- coding: utf-8 -*-
"""Regressione sicurezza: run_macro deve chiamare SOLO tool allowlistati.

Il caller interno (_tool_caller) usava getattr(self, name) senza allowlist:
un LLM poteva invocare qualunque metodo del ToolSet, incluse le funzioni di
approvazione (approve_action_request) e i metodi privati (_run), bypassando
il gate di approvazione umana e l'allowlist comandi. Qui si verifica che:
  - i tool consentiti (list_tools) girano da macro;
  - i tool fuori allowlist (approve_action_request, _run, list_action_approvals)
    vengono rifiutati con ERROR e la macro riporta il passo come FAIL.
"""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.tools import ToolSet  # noqa: E402

logger = logging.getLogger("test-run-macro-allowlist")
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


@pytest.mark.parametrize("bad_tool", [
    "approve_action_request",
    "list_action_approvals",
    "_run",
    "allowed_tools",
    "set_worker",
])
# Nota: "run_macro" è consentito (allowlist) — la ricorsione passa comunque
# dallo stesso _tool_caller protetto, quindi non è un vettore di bypass.
def test_run_macro_rifiuta_tool_fuori_allowlist(tmp_path, bad_tool):
    tools = _make_tools(tmp_path)
    steps = [{"type": "tool", "name": bad_tool, "args": ["x"]}]
    out = tools.run_macro(json.dumps(steps))
    assert f"ERROR: unknown tool '{bad_tool}'" in out, out
    assert "FAIL" in out
    assert "ok=False" in out


def test_run_macro_rifiuta_nome_non_stringa(tmp_path):
    tools = _make_tools(tmp_path)
    steps = [{"type": "tool", "name": 123, "args": []}]
    out = tools.run_macro(steps)
    assert "ERROR" in out
    assert "ok=False" in out


def test_run_macro_consentito_tool_allowlistato(tmp_path):
    tools = _make_tools(tmp_path)
    steps = [{"type": "tool", "name": "list_tools", "args": []}]
    out = tools.run_macro(steps)
    assert "ERROR: unknown tool" not in out
    assert "ok=True" in out
    assert "FAIL" not in out


def test_approve_action_request_non_in_allowed_tools(tmp_path):
    """Controllo di coerenza: le funzioni di approvazione non devono mai
    comparire nell'allowlist dei worker."""
    tools = _make_tools(tmp_path)
    allowed = tools.allowed_tools()
    for forbidden in ("approve_action_request", "list_action_approvals", "_run"):
        assert forbidden not in allowed
