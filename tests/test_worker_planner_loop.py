# -*- coding: utf-8 -*-
"""C4 — loop Worker: JSON invalido, tool sconosciuto, checklist al done.

Zero LLM/rete: modello scriptato + ToolSet reale su directory temporanea.
"""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.memory import AgentMemory  # noqa: E402
from CORE.tools import ToolSet  # noqa: E402
from CORE.worker import Worker  # noqa: E402

logger = logging.getLogger("test-worker-planner")
logger.addHandler(logging.NullHandler())


class _ScriptedModel:
    """Restituisce le risposte scriptate; registra prompt e system."""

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


def _worker(tmp_path, replies, task):
    project = tmp_path / "project"
    state = tmp_path / "state"
    project.mkdir(exist_ok=True)
    state.mkdir(exist_ok=True)
    cfg = {
        "paths": {"project_root": str(project), "state_dir": str(state)},
        "routing": {"max_file_size_readable": 50_000, "timeout_bash": 5},
        "security": {"enabled": True, "max_output_chars": 5_000,
                     "max_file_size_write": 200_000,
                     "max_file_size_bytes": 2_000_000,
                     "max_memory_mb": 256},
    }
    tools = ToolSet(cfg, logger)
    memory = AgentMemory("plan-test", state, None, logger)
    model = _ScriptedModel(replies)
    worker = Worker("plan-test", "worker_coder", tools, memory, model, logger)
    # Niente test generator: non è l'oggetto di questo test.
    worker.test_generator = SimpleNamespace(
        generate_and_verify=lambda *a, **k: "OK: skip")
    return worker, model, project


def _done(text="fatto"):
    return json.dumps({"thought": "chiudo", "action": "none", "args": [],
                       "done": True, "result": text})


# Codice minimo ma NON stub: una funzione con return reale (il guard
# `_looks_like_stub_py` rifiuta moduli con sole assegnazioni o pass/...).
_CODE = "def main():\n    return 1\n"


def _write(path="main.py", content=_CODE):
    return json.dumps({"thought": "scrivo", "action": "write_file",
                       "args": [path, content], "done": False})


def test_json_invalido_poi_azione_valida(tmp_path):
    task = {"id": "p-1", "title": "crea main.py",
            "description": "scrivi il file", "allow_unverified_done": True}
    worker, model, project = _worker(
        tmp_path, ["questa non è JSON", _write(), _done("ok")], task)

    result = worker.execute(task)

    assert result == "ok"
    assert (project / "main.py").read_text() == _CODE
    assert any("not valid JSON" in c["prompt"] for c in model.calls)
    assert worker.task_plan.is_complete()


def test_checklist_incompleta_al_done_viene_rifiutata(tmp_path):
    task = {"id": "p-2", "title": "crea main.py",
            "description": "scrivi il file", "allow_unverified_done": True}
    first_done = _done("fatto subito")
    worker, model, project = _worker(
        tmp_path, [first_done, _write(), _done("ok dopo write")], task)

    result = worker.execute(task)

    assert result == "ok dopo write"
    assert (project / "main.py").exists()
    # Il primo done è stato respinto con la checklist nel prompt.
    assert any("CHECKLIST" in c["prompt"] for c in model.calls[1:])
    assert worker.last_attempts >= 2
    assert worker.task_plan.is_complete()


def test_tool_sconosciuto_replan_senza_duplicati(tmp_path):
    task = {"id": "p-3", "title": "crea main.py",
            "description": "scrivi il file", "allow_unverified_done": True}
    unknown = json.dumps({"thought": "provo", "action": "tool_inesistente",
                          "args": [], "done": False})
    unknown2 = json.dumps({"thought": "riprovo", "action": "altro_tool",
                           "args": [], "done": False})
    worker, model, project = _worker(
        tmp_path, [unknown, unknown2, _write(), _done("ok")], task)

    result = worker.execute(task)

    assert result == "ok"
    assert (project / "main.py").exists()
    # Un solo item di recupero per la classe "api", non due.
    assert worker.task_plan.recovery_kinds == {"api"}
    recover = [i for i in worker.task_plan.items
               if i.kind.startswith("recover:")]
    assert len(recover) == 1
    # Il prompt di recovery contiene il suggerimento specifico.
    assert any("The API/tool does not exist" in c["prompt"] for c in model.calls)


def test_codice_breve_write_completa_la_checklist(tmp_path):
    task = {"id": "p-5", "title": "crea main.py",
            "description": "scrivi il file", "allow_unverified_done": True}
    short_write = json.dumps({"thought": "scrivo", "action": "write",
                              "args": ["main.py", _CODE], "done": False})
    worker, model, project = _worker(
        tmp_path, [short_write, _done("ok")], task)

    result = worker.execute(task)

    assert result == "ok"
    assert (project / "main.py").exists()
    assert worker.task_plan.is_complete()


def test_checklist_incompleta_bounded_dopo_due_rifiuti(tmp_path):
    task = {"id": "p-8", "title": "crea main.py",
            "description": "scrivi il file", "allow_unverified_done": True}
    worker, model, project = _worker(
        tmp_path, [_done("primo"), _done("secondo"), _done("terzo")], task)

    result = worker.execute(task)

    assert result == "terzo"
    assert worker.last_attempts == 3  # 1 + 2 rifiuti, poi fail-open
    assert not worker.task_plan.is_complete()
    assert any(e.get("type") == "plan_incomplete_allowed"
               for e in worker.memory.short_term)


def test_plan_reset_quando_il_percorso_non_e_react(tmp_path, monkeypatch):
    task = {"id": "p-6", "title": "crea main.py",
            "description": "scrivi il file", "allow_unverified_done": True}
    worker, model, project = _worker(
        tmp_path, [_write(), _done("ok")], task)
    worker.execute(task)
    assert worker.task_plan is not None

    # Secondo task su corsia diretta: nessun piano ereditato dal primo.
    monkeypatch.setattr("CORE.clarifier.detect_ambiguity",
                        lambda *a, **k: [])
    monkeypatch.setattr(worker, "_fast_lane_cfg",
                        lambda: SimpleNamespace(enabled=False))
    monkeypatch.setattr(worker, "_direct_mode_enabled", lambda: True)
    monkeypatch.setattr(worker, "_execute_direct", lambda t: "direct")

    assert worker.execute({"id": "p-7", "title": "riassumi",
                           "description": "spiega il file"}) == "direct"
    assert worker.task_plan is None


def test_checklist_persiste_nel_system_compatto(tmp_path):
    task = {"id": "p-4", "title": "crea main.py",
            "description": "scrivi il file", "allow_unverified_done": True}
    worker, model, project = _worker(
        tmp_path, [_write(), _done("ok")], task)

    worker.execute(task)

    assert len(model.calls) >= 2
    assert "CHECKLIST" in model.calls[0]["prompt"]
    assert "CHECKLIST" in model.calls[1]["system"]
