# -*- coding: utf-8 -*-
"""Batteria deterministica offline per i nuovi tool dell'agente (punto 8).

Copre due livelli, zero LLM esterno/rete esterna:
- manifest dichiarativo ``evals/agent_battery_cases.json`` eseguito da
  ``tools/run_agent_battery.py`` (sandbox temporanei isolati);
- dispatch del loop Worker con modello scriptato (alias, plan, web_fetch,
  run_bash, hook diagnosi post-edit).
"""
from __future__ import annotations

import json
import logging
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE import tool_contract  # noqa: E402
from CORE.memory import AgentMemory  # noqa: E402
from CORE.tools import ToolSet  # noqa: E402
from CORE.worker import Worker  # noqa: E402
from tools import run_agent_battery as battery  # noqa: E402

logger = logging.getLogger("test-agent-battery")
logger.addHandler(logging.NullHandler())


# ---------------------------------------------------------------------------
# Helper: Worker con modello scriptato (stesso pattern di test_worker_planner_loop)
# ---------------------------------------------------------------------------

class _ScriptedModel:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def call_streaming(self, **kwargs):
        self.calls.append({"prompt": kwargs.get("prompt", ""),
                           "system": kwargs.get("system", "")})
        if self.replies:
            return self.replies.pop(0)
        return json.dumps({"thought": "fine", "action": "none", "args": [],
                           "done": True, "result": "fatto"})

    def call(self, **kwargs):
        return next(iter(self.call_streaming(**kwargs)), "")


def _worker(tmp_path, replies, task, setup=None):
    project = tmp_path / "project"
    state = tmp_path / "state"
    project.mkdir(exist_ok=True)
    state.mkdir(exist_ok=True)
    if setup:
        for rel, content in setup.items():
            p = project / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
    cfg = {
        "paths": {"project_root": str(project), "state_dir": str(state)},
        "routing": {"max_file_size_readable": 50_000, "timeout_bash": 5},
        "security": {"enabled": True, "max_output_chars": 5_000,
                     "max_file_size_write": 200_000,
                     "max_file_size_bytes": 2_000_000,
                     "max_memory_mb": 256},
    }
    tools = ToolSet(cfg, logger)
    memory = AgentMemory("battery-test", state, None, logger)
    model = _ScriptedModel(replies)
    worker = Worker("battery-test", "worker_coder", tools, memory, model, logger)
    worker.test_generator = SimpleNamespace(
        generate_and_verify=lambda *a, **k: "OK: skip")
    return worker, model, project, state


def _act(name, args):
    return json.dumps({"thought": "t", "action": name, "args": args, "done": False})


def _done(text="fatto"):
    return json.dumps({"thought": "chiudo", "action": "none", "args": [],
                       "done": True, "result": text})


# ---------------------------------------------------------------------------
# Manifest battery: validazione + esecuzione verde
# ---------------------------------------------------------------------------

def test_battery_manifest_valido():
    data = battery.load_battery(battery.DEFAULT_CASES)
    assert battery.validate_battery(data) == []


def test_battery_manifest_tutta_verde():
    report = battery.run_battery(battery.DEFAULT_CASES)
    assert report["ok"], battery.format_report(report)
    assert report["failed"] == 0
    assert report["total"] >= 15
    assert report["passed"] == report["total"]


def test_runner_rileva_un_caso_fallito(tmp_path):
    manifest = {
        "battery": "negativa",
        "cases": [{
            "id": "neg-01",
            "title": "attesa sbagliata",
            "setup": {"files": {"a.py": "x = 1\n"}},
            "tool": "read_file",
            "args": ["a.py"],
            "expect": {"result_contains": ["MARKER_ASSENTE"]},
        }],
    }
    path = tmp_path / "bad_cases.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    report = battery.run_battery(path)
    assert report["ok"] is False
    assert report["failed"] == 1
    assert any("MARKER_ASSENTE" in e for e in report["cases"][0]["errors"])


def test_validator_rifiuta_tool_sconosciuto():
    errors = battery.validate_battery({"cases": [{
        "id": "x-01", "title": "x", "tool": "tool_inventato", "args": [],
    }]})
    assert any("tool sconosciuto" in e for e in errors)


def test_runner_isola_i_casi_e_non_tocca_il_repo(tmp_path):
    """Il caso scrive solo nel sandbox temporaneo, non in project/ del repo."""
    manifest = {
        "battery": "isolamento",
        "cases": [{
            "id": "iso-01",
            "title": "scrive un file nel sandbox",
            "tool": "edit_file",
            "setup": {"files": {"a.py": "x = 1\n"}},
            "args": ["a.py", "x = 1", "x = 2"],
            "expect": {"files_equal": {"a.py": "x = 2\n"}},
        }],
    }
    path = tmp_path / "iso.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    assert battery.run_battery(path)["ok"]
    assert not (ROOT / "project" / "a.py").exists()


# ---------------------------------------------------------------------------
# web_fetch locale (loopback in-process, nessuna rete esterna)
# ---------------------------------------------------------------------------

def _make_tools(tmp_path, **sec_overrides):
    project = tmp_path / "project"
    state = tmp_path / "state"
    project.mkdir(exist_ok=True)
    state.mkdir(exist_ok=True)
    security = {"enabled": True, "allowed_commands": ["python", "ls"],
                "max_output_chars": 5_000}
    security.update(sec_overrides)
    cfg = {"paths": {"project_root": str(project), "state_dir": str(state)},
           "routing": {"max_file_size_readable": 50_000, "timeout_bash": 5},
           "security": security, "git": {"auto_commit": False}}
    return ToolSet(cfg, logger), project


def test_web_fetch_loopback_e_troncamento(tmp_path):
    body = b"hello battery " * 200  # ~2800 byte > 1024 (clamp minimo)

    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        tools, _ = _make_tools(tmp_path, web_fetch_enabled=True)
        url = f"http://127.0.0.1:{server.server_port}/"
        # SECURITY: il loopback ora è bloccato (anti-SSRF, fail-closed).
        blocked = tools.web_fetch(url)
        assert blocked.startswith("ERROR: web_fetch blocked"), blocked
        # Il troncamento si verifica isolando il guard host, che ha i
        # suoi test dedicati (tests/test_web_ssrf_guard.py).
        from CORE.tool_web import ToolWebMixin
        _orig = ToolWebMixin._ssrf_host_ok
        ToolWebMixin._ssrf_host_ok = staticmethod(lambda h: (True, ""))
        try:
            ok = tools.web_fetch(url)
            assert "URL:" in ok and "hello battery" in ok
            assert "[...truncated...]" not in ok
            cut = tools.web_fetch(url, max_bytes=1024)
            assert "[...truncated...]" in cut
            assert len(cut) < len(body)
        finally:
            ToolWebMixin._ssrf_host_ok = staticmethod(_orig)
    finally:
        server.shutdown()
        server.server_close()


# ---------------------------------------------------------------------------
# Worker scriptato: dispatch nuovi tool + hook diagnosi post-edit
# ---------------------------------------------------------------------------

def test_worker_dispatch_edit_file_e_diagnose(tmp_path):
    task = {"id": "b-1", "title": "modifica main.py",
            "description": "sistema il codice in main.py",
            "allow_unverified_done": True}
    worker, model, project, _ = _worker(tmp_path, [
        _act("edit", ["main.py", "return 1", "return 2"]),
        _act("diagnose_file", ["main.py"]),
        _done(),
    ], task, setup={"main.py": "def f():\n    return 1\n"})

    result = worker.execute(task)

    assert result
    assert "return 2" in (project / "main.py").read_text(encoding="utf-8")
    prompts = "\n".join(c["prompt"] for c in model.calls)
    assert "OK: edited main.py" in prompts
    assert "PY_COMPILE OK" in prompts


def test_worker_dispatch_diagnose_su_file_rotto(tmp_path):
    task = {"id": "b-2", "title": "controlla broken.py",
            "description": "diagnostica broken.py", "allow_unverified_done": True}
    worker, model, _, _ = _worker(tmp_path, [
        _act("diagnose_file", ["broken.py"]),
        _done(),
    ], task, setup={"broken.py": "def broken(:\n"})

    worker.execute(task)

    prompts = "\n".join(c["prompt"] for c in model.calls)
    assert "ERROR: PY_COMPILE FAILED" in prompts


def test_worker_dispatch_web_fetch_disabilitato(tmp_path):
    task = {"id": "b-3", "title": "leggi pagina web",
            "description": "scarica https://example.com", "allow_unverified_done": True}
    worker, model, _, _ = _worker(tmp_path, [
        _act("web_fetch", ["https://example.com"]),
        _done(),
    ], task)

    worker.execute(task)

    prompts = "\n".join(c["prompt"] for c in model.calls)
    assert "web_fetch disabled by config" in prompts


def test_worker_dispatch_bash_con_cwd(tmp_path):
    task = {"id": "b-4", "title": "elenca sub",
            "description": "elenca i file in sub", "allow_unverified_done": True}
    worker, model, project, _ = _worker(tmp_path, [
        _act("bash", ["ls", "sub"]),
        _done(),
    ], task)
    (project / "sub").mkdir(parents=True, exist_ok=True)
    (project / "sub" / "marker.txt").write_text("x\n", encoding="utf-8")

    worker.execute(task)

    prompts = "\n".join(c["prompt"] for c in model.calls)
    assert "marker.txt" in prompts


def test_worker_plan_read_e_dispatch_plan_update(tmp_path):
    task = {"id": "b-5", "title": "apri piano",
            "description": "leggi il piano corrente", "allow_unverified_done": True}
    worker, model, _, state = _worker(tmp_path, [
        _act("plan_read", []),
        _done(),
    ], task)
    # Seed piano via ToolSet + chiamata diretta al dispatch del worker.
    out = worker._call_tool("plan_update", [[{"text": "fix a.py", "status": "doing"}]])
    assert "1. [doing] fix a.py" in out
    assert "fix a.py" in (state / "agent_plan.json").read_text(encoding="utf-8")

    worker.execute(task)

    prompts = "\n".join(c["prompt"] for c in model.calls)
    assert "1. [doing] fix a.py" in prompts


def test_hook_post_edit_diag_errore(tmp_path, monkeypatch):
    """Se diagnose_file ritorna errore dopo una scrittura, il risultato lo segnala."""
    task = {"id": "b-6", "title": "scrivi main.py",
            "description": "crea main.py con una funzione", "allow_unverified_done": True}
    worker, model, _, _ = _worker(tmp_path, [
        _act("write", ["main.py", "def main():\n    pass\n"]),
        _done(),
    ], task)
    monkeypatch.setattr(
        worker.tools, "diagnose_file",
        lambda path: f"ERROR: PY_COMPILE FAILED for {path}: boom")

    worker.execute(task)

    prompts = "\n".join(c["prompt"] for c in model.calls)
    assert "POST-EDIT DIAG ERROR" in prompts


# ---------------------------------------------------------------------------
# Regressione: plan_update nel formato naturale del modello
# ---------------------------------------------------------------------------

def test_contract_plan_update_preserva_items():
    items = [{"text": "fix a.py", "status": "doing"},
             {"text": "test", "status": "todo"}]
    forme = [
        {"action": "plan_update", "args": [items]},
        {"action": "plan_update", "args": items},
        {"action": "plan_update", "args": [{"items": items}]},
        {"action": "plan_update", "args": [[items[0]]]},
    ]
    for forma in forme:
        parsed = tool_contract.parse_action(json.dumps(forma))
        assert parsed is not None, forma
        first = parsed["args"][0]
        assert isinstance(first, list), (forma, parsed["args"])
        assert all(isinstance(it, dict) and "text" in it for it in first)


def test_worker_dispatch_plan_update_forma_naturale(tmp_path):
    task = {"id": "b-7", "title": "aggiorna piano",
            "description": "aggiorna il piano di lavoro", "allow_unverified_done": True}
    items = [{"text": "fix a.py", "status": "doing"},
             {"text": "run tests", "status": "todo"}]
    worker, model, _, state = _worker(tmp_path, [
        _act("plan_update", [items]),
        _act("plan_read", []),
        _done(),
    ], task)

    worker.execute(task)

    prompts = "\n".join(c["prompt"] for c in model.calls)
    assert "1. [doing] fix a.py" in prompts
    assert "2. [todo] run tests" in prompts
    saved = json.loads((state / "agent_plan.json").read_text(encoding="utf-8"))
    assert saved["items"][0] == {"text": "fix a.py", "status": "doing"}


# ---------------------------------------------------------------------------
# Worker dispatch: run_bash_bg / bash_status / bash_stop (alias)
# ---------------------------------------------------------------------------

def test_worker_dispatch_bash_bg_lifecycle(tmp_path):
    from CORE import sandbox as _sandbox
    if not _sandbox.is_available():
        import pytest
        pytest.skip("bubblewrap non disponibile")
    task = {"id": "b-8", "title": "processo lungo",
            "description": "avvia slow.py in background", "allow_unverified_done": True}
    worker, _, project, _ = _worker(tmp_path, [_done()], task)
    (project / "slow.py").write_text("import time\ntime.sleep(30)\n",
                                     encoding="utf-8")

    started = worker._call_tool("bash_bg", ["python slow.py"])
    assert started.startswith("OK: started bg_"), started
    match = re.search(r"bg_\d+", started)
    assert match, started
    proc_id = match.group(0)
    try:
        status = worker._call_tool("bstatus", [proc_id])
        assert f"PROCESS {proc_id} status=running" in status
        stopped = worker._call_tool("bstop", [proc_id])
        assert stopped.startswith(f"OK: stopped {proc_id}")
    finally:
        worker._call_tool("bstop", [proc_id])
