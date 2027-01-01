# -*- coding: utf-8 -*-
"""B3 (P0 1.4) — subagent: timeout senza thread vivi, depth, report idempotente.

Offline: runner, temperatura e modello sono fake; nessun LLM/rete.
"""
from __future__ import annotations

import re
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.subagent import SubagentRegistry

_LOG = SimpleNamespace(info=lambda *a, **k: None,
                       warning=lambda *a, **k: None,
                       error=lambda *a, **k: None)
_MODELS = SimpleNamespace()


def _config(tmp_path):
    return {
        "paths": {"project_root": str(tmp_path / "project"),
                  "state_dir": str(tmp_path / "state")},
        "models": {"worker_coder": {"name": "fake-coder:3b"},
                   "worker_general": {"name": "fake:1.5b"},
                   "planner": {"name": "fake-planner"}},
        "security": {},
    }


def _registry(tmp_path, runner=None, temp=35.0):
    cfg = _config(tmp_path)
    (tmp_path / "project").mkdir(exist_ok=True)
    return SubagentRegistry(cfg, _MODELS, _LOG, temp_fn=lambda: temp,
                            runner=runner)


def _spawn(reg, task="analizza il modulo", model="worker_coder"):
    out = reg.spawn("worker-worker_coder", model, task)
    assert out.startswith("OK"), out
    return re.search(r"'([^']+)'", out).group(1)


def test_timeout_ferma_il_figlio_e_non_lascia_thread(tmp_path):
    started = threading.Event()

    def runner(worker, task):
        started.set()
        worker.cancel_event.wait(5)
        return "OK: fermato dal parent"

    reg = _registry(tmp_path, runner=runner)
    aid = _spawn(reg)

    out = reg.run(aid, timeout=1)
    assert out.startswith("TIMEOUT"), out
    assert started.is_set()

    deadline = time.time() + 3
    alive = [t for t in threading.enumerate()
             if t.name == f"subagent-{aid}"]
    while alive and time.time() < deadline:
        time.sleep(0.01)
        alive = [t for t in threading.enumerate()
                 if t.name == f"subagent-{aid}"]
    assert alive == []


def test_timeout_annulla_scritture_successive_del_figlio(tmp_path):
    late_started = threading.Event()

    def runner(worker, task):
        worker.cancel_event.wait(5)
        late_started.set()
        out = worker._call_tool("write_file", ["late.txt", "non dovevi scrivere"])
        assert out.startswith("ERROR"), out
        return out

    reg = _registry(tmp_path, runner=runner)
    aid = _spawn(reg)
    out = reg.run(aid, timeout=1)
    assert out.startswith("TIMEOUT"), out
    assert late_started.wait(3)
    assert not (tmp_path / "project" / "late.txt").exists()


def test_depth_ereditato_blocca_il_nipote(tmp_path):
    seen = {}

    def runner(worker, task):
        seen["worker"] = worker
        return "OK: done"

    reg = _registry(tmp_path, runner=runner)
    aid = _spawn(reg)
    assert reg.get_report(aid).startswith("OK")

    child = seen["worker"]
    assert getattr(child.tools, "subagent_depth", None) == 1
    out = child.tools.spawn_subagent("worker_coder", "nipote")
    assert out.startswith("ERROR"), out
    assert "annidamento" in out.lower()


def test_run_idempotente_su_failed(tmp_path):
    calls = []

    def runner(worker, task):
        calls.append(worker.agent_id)
        return "ERROR: boom simulato"

    reg = _registry(tmp_path, runner=runner)
    aid = _spawn(reg)

    first = reg.run(aid, timeout=5)
    second = reg.run(aid, timeout=5)

    assert first == second == "ERROR: boom simulato"
    assert calls == [aid]
    assert "failed" in reg.list_agents()


def test_run_concorrente_non_avvia_un_secondo_thread(tmp_path):
    started = threading.Event()
    release = threading.Event()
    calls = []

    def runner(worker, task):
        calls.append(worker.agent_id)
        started.set()
        release.wait(5)
        return "OK: unico"

    reg = _registry(tmp_path, runner=runner)
    aid = _spawn(reg)
    out_first = {}
    t = threading.Thread(target=lambda: out_first.setdefault("r", reg.run(aid, timeout=5)))
    t.start()
    assert started.wait(3)
    second = reg.run(aid, timeout=5)
    assert second.startswith("ERROR"), second
    assert "esecuzione" in second.lower()
    release.set()
    t.join(5)
    assert out_first["r"].startswith("OK"), out_first
    assert calls == [aid]


def test_timeout_non_rilancia_subagent_ancora_vivo(tmp_path):
    started = threading.Event()
    stop = threading.Event()
    calls = []

    def runner(worker, task):
        calls.append(worker.agent_id)
        started.set()
        stop.wait(5)  # ignora la cancellazione cooperativa
        return "OK: tardi"

    reg = _registry(tmp_path, runner=runner)
    aid = _spawn(reg)
    first = reg.run(aid, timeout=1)
    assert first.startswith("TIMEOUT"), first
    assert started.is_set()
    second = reg.run(aid, timeout=1)
    assert second == first
    assert calls == [aid]
    stop.set()
    deadline = time.time() + 3
    alive = [t for t in threading.enumerate() if t.name == f"subagent-{aid}"]
    while alive and time.time() < deadline:
        time.sleep(0.01)
        alive = [t for t in threading.enumerate()
                 if t.name == f"subagent-{aid}"]
    assert alive == []
