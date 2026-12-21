"""Regressione helper runtime/utility di ToolSet (zero LLM, zero rete).

Copre i metodi che restano in CORE/tools.py dopo l'estrazione dei mixin
(read/write/edit, fs, git, bash, analysis, state): quoting/audit, limiti
di processo, traduzione path per il sandbox, quota disco, macro e
approvazioni. Serve da rete durante l'eventuale split in ToolRuntimeMixin.
"""
from __future__ import annotations

import json
import logging
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE import sandbox  # noqa: E402
from CORE.tool_support import TOOL_SIGNATURES, TRUNCATED  # noqa: E402
from CORE.tools import ToolSet  # noqa: E402

logger = logging.getLogger("test-tool-runtime-helpers")
logger.addHandler(logging.NullHandler())


def _make_tools(tmp_path: Path) -> ToolSet:
    project = tmp_path / "project"
    state = tmp_path / "state"
    project.mkdir()
    state.mkdir()
    cfg = {
        "paths": {
            "project_root": str(project),
            "state_dir": str(state),
        },
        "routing": {
            "max_file_size_readable": 50_000,
            "timeout_bash": 2,
        },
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


def test_truncate_corto_invariato_e_lungo_con_marker(tmp_path):
    tools = _make_tools(tmp_path)
    tools.max_output = 40
    short = "x" * 40
    assert tools._truncate(short) == short

    long = "A" * 100 + "B" * 100
    out = tools._truncate(long)
    assert out == long[:20] + TRUNCATED + long[-20:]
    assert TRUNCATED in out


def test_q_escapa_newline_e_tronca_a_300(tmp_path):
    tools = _make_tools(tmp_path)
    assert tools._q("a\nb\rc") == "a\\nb\\rc"
    assert len(tools._q("x" * 400)) == 300


def test_safe_ref_accetta_ref_valide_e_rifiuta_injection(tmp_path):
    tools = _make_tools(tmp_path)
    assert tools._safe_ref("main") == "main"
    assert tools._safe_ref("feat/x-1") == "feat/x-1"
    assert tools._safe_ref("v1.2.3") == "v1.2.3"
    for bad in ("", "a b", "a;rm -rf /", "x$(id)", "a\nb"):
        assert tools._safe_ref(bad) is None, bad


def test_sandbox_argv_traduce_python_e_path_progetto(tmp_path):
    tools = _make_tools(tmp_path)
    project = tmp_path / "project"
    args = [
        sys.executable, "-m", "pytest",
        str(project / "tests" / "test_x.py"), "rel.py",
    ]
    out = tools._sandbox_argv(args)
    assert out == [
        sandbox.python_executable(), "-m", "pytest",
        f"{sandbox.WORKSPACE}/tests/test_x.py", "rel.py",
    ]


@pytest.mark.skipif(not sys.platform.startswith("linux"),
                    reason="rlimit POSIX/Linux")
def test_preexec_applica_rlimit_al_figlio(tmp_path):
    tools = _make_tools(tmp_path)
    code = (
        "import resource;"
        "print(resource.getrlimit(resource.RLIMIT_NOFILE)[0],"
        "resource.getrlimit(resource.RLIMIT_CPU)[0])"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        preexec_fn=tools._preexec(5),
        capture_output=True, text=True, timeout=15,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "64 5"


def test_project_disk_mb_e_disk_guard(tmp_path):
    tools = _make_tools(tmp_path)
    project = tmp_path / "project"
    assert tools._project_disk_mb() == 0
    assert tools._disk_guard() == ""

    old_limit = tools.max_project_mb
    try:
        (project / "big.bin").write_bytes(b"x" * (1024 * 1024 + 1024))
        tools.max_project_mb = 1
        assert tools._project_disk_mb() >= 1
        guard = tools._disk_guard()
        assert guard.startswith("ERROR: project/ disk quota exceeded")
    finally:
        tools.max_project_mb = old_limit


def test_action_template_default_e_done_con_limiti(tmp_path):
    tools = _make_tools(tmp_path)
    base = json.loads(tools.action_template())
    assert base == {
        "thought": "next step",
        "action": "write_file",
        "args": [],
        "done": False,
    }
    full = json.loads(tools.action_template(
        "run_tests", "non-lista", thought="t" * 200,
        done=True, result="r" * 600,
    ))
    assert full["action"] == "run_tests"
    assert full["args"] == []
    assert full["done"] is True
    assert len(full["thought"]) == 120
    assert len(full["result"]) == 500


def test_list_tools_ritorna_copia_di_tool_signatures(tmp_path):
    tools = _make_tools(tmp_path)
    out = tools.list_tools()
    assert out == TOOL_SIGNATURES
    out["tool_finto"] = "x"
    assert "tool_finto" not in TOOL_SIGNATURES
    assert "tool_finto" not in tools.list_tools()


def test_run_macro_json_invalido_e_lista_vuota(tmp_path):
    tools = _make_tools(tmp_path)
    assert tools.run_macro("not-json").startswith("ERROR: invalid steps_json")
    assert tools.run_macro([]) == "ERROR: steps must be a non-empty list"


def test_run_macro_tool_step_list_tools(tmp_path):
    tools = _make_tools(tmp_path)
    out = tools.run_macro([{"type": "tool", "name": "list_tools", "args": []}])
    assert out.startswith("Macro: 1 steps, ok=True")
    assert "1. [tool] OK:" in out


def test_disabled_ritorna_errore_e_registra_audit(tmp_path):
    tools = _make_tools(tmp_path)
    calls = []
    tools._audit = lambda event, details, severity: calls.append(
        (event, details, severity))
    out = tools._disabled("git_push")
    assert out.startswith("ERROR: git_push is disabled for workers")
    assert calls == [(
        "blocked_tool",
        'tool=git_push reason="disabled for workers"',
        "WARNING",
    )]


def test_approval_gate_l2_e_approvazione(tmp_path):
    tools = _make_tools(tmp_path)
    assert tools._approval_gate("write_file", ["notes.txt", "x = 1\n"]) is None

    blocked = tools._approval_gate("delete_file", ["SAFETY/x.py"])
    assert blocked is not None
    assert blocked.startswith("ERROR: APPROVAL_REQUIRED[L2]")

    listed = tools.list_action_approvals()
    assert "delete_file" in listed
    store = json.loads(
        (tmp_path / "project" / "state" / "tool_approvals.json").read_text(
            encoding="utf-8"))
    pending = [r for r in store.get("pending", {}).values()
               if r.get("status") == "pending"]
    assert len(pending) == 1
    req_id = pending[0]["id"]

    approved = tools.approve_action_request(req_id, actor="tester")
    assert approved.startswith("OK: approved action request")
    assert tools._approval_gate("delete_file", ["SAFETY/x.py"]) is None
