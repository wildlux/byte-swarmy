# -*- coding: utf-8 -*-
"""Regressioni P0 — Context Governor centralizzato.

Verifica il budget di input (system + prompt) su tutti i percorsi che
chiamano un LLM: ReAct, fast lane, single-shot, direct/correction,
subagent e gate finale di ModelClient. Nessun LLM/rete reali.
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from CORE.context_governor import budget_for, fit_prompt
from CORE.correction import _DIRECTIVE_TAIL, build_correction_prompt
from CORE.ollama_client import ModelClient
from CORE.subagent import SubagentRegistry
from CORE.worker import Worker


class _Log:
    def info(self, *a, **k): pass
    def warning(self, *a, **k): pass
    def error(self, *a, **k): pass
    def debug(self, *a, **k): pass


class _Memory:
    def __init__(self):
        self.events = []

    def add_event(self, event):
        self.events.append(event)


class _Tools:
    def __init__(self, root: Path):
        self.project_root = root
        self.written = []

    def write_file(self, path, content):
        self.written.append((path, content))
        return "OK: written"

    def allowed_tools(self):
        return {"write_file", "read_file", "patch_code"}


class _FakeModels:
    def __init__(self, cfg=None, reply="print('ok')\n"):
        self.models_cfg = cfg or {
            "worker_coder": {"num_ctx": 2048, "num_predict": 512}
        }
        self.reply = reply
        self.calls = []

    def call(self, **kwargs):
        self.calls.append(kwargs)
        return self.reply

    def call_streaming(self, **kwargs):
        self.calls.append(kwargs)
        yield self.reply


def _worker(tmp_path, models=None, model_key="worker_coder"):
    project = tmp_path / "project"
    project.mkdir(exist_ok=True)
    w = Worker.__new__(Worker)
    w.agent_id = "gov-test"
    w.model_key = model_key
    w.models = models or _FakeModels()
    w.tools = _Tools(project)
    w.memory = _Memory()
    w.log = _Log()
    w._last_task = None
    w._task_plan = None
    w.last_code = ""
    Worker._system_prompt_cache = {}
    return w


def test_budget_configurato_e_default():
    models = _FakeModels({"m": {"num_ctx": 2048, "num_predict": 512}})
    b = budget_for(models, "m")
    assert b.num_ctx == 2048
    assert b.reserved_output == 512
    assert b.max_chars == (2048 - 512) * 3 - 200
    # Senza num_ctx esplicito si usa un default deterministico, non infinito.
    b_def = budget_for(object(), "missing")
    assert b_def.num_ctx == 4096
    assert b_def.source == "default"
    # Il max_tokens esplicito maggiore di num_predict aumenta la riserva.
    b_out = budget_for(models, "m", output_tokens=900)
    assert b_out.reserved_output == 900
    assert b_out.max_chars < b.max_chars


def test_fit_prompt_preserva_testa_coda_e_rispetta_budget():
    models = _FakeModels({"m": {"num_ctx": 2048, "num_predict": 512}})
    system = "S" * 500
    prompt = "TASK: crea file\n" + ("x" * 20000) + "\nRULES: non inventare\nTAIL:"
    governed = fit_prompt(prompt, system, models=models, model_key="m")
    assert governed.ok is True
    assert governed.truncated is True
    limit = budget_for(models, "m").max_chars
    assert len(governed.prompt) + len(governed.system) <= limit
    assert "TASK: crea file" in governed.prompt
    assert governed.prompt.endswith("TAIL:")
    assert "prompt trimmed" in governed.prompt


def test_fit_prompt_fail_closed_se_system_troppo_lungo():
    models = _FakeModels({"m": {"num_ctx": 1024, "num_predict": 256}})
    limit = budget_for(models, "m").max_chars
    governed = fit_prompt("prompt", "S" * (limit + 1),
                          models=models, model_key="m")
    assert governed.ok is False
    assert "system prompt" in governed.reason
    assert governed.prompt == ""


def test_fit_prompt_fail_closed_se_non_resta_spazio_utile():
    models = _FakeModels({"m": {"num_ctx": 1024, "num_predict": 256}})
    limit = budget_for(models, "m").max_chars
    governed = fit_prompt("x" * 2000, "S" * (limit - 20),
                          models=models, model_key="m")
    assert governed.ok is False
    assert "insufficient prompt budget" in governed.reason


def test_model_client_blocca_invio_oltre_budget_senza_rete(monkeypatch):
    cfg = {
        "ollama": {"host": "http://localhost:11434",
                   "request_timeout": 5, "first_token_timeout": 5},
        "models": {"m": {"name": "fake:1b", "num_ctx": 1024,
                         "num_predict": 256}},
    }
    client = ModelClient(cfg, _Log())
    called = []

    def _boom(*a, **k):
        called.append(1)
        raise AssertionError("la rete non deve essere chiamata")

    monkeypatch.setattr(client, "_post", _boom)
    with pytest.raises(RuntimeError, match="context budget exceeded"):
        client.call("m", "prompt", system="S" * 5000)
    with pytest.raises(RuntimeError, match="context budget exceeded"):
        list(client.call_streaming("m", "prompt", system="S" * 5000))
    assert called == []


def test_call_model_step_blocca_prompt_oltre_budget(tmp_path):
    models = _FakeModels()
    models.call_streaming = lambda **kw: (_ for _ in ()).throw(
        AssertionError("modello non deve essere invocato"))
    w = _worker(tmp_path, models)
    limit = budget_for(models, "worker_coder").max_chars
    w._system_for_step = lambda task, step: "S" * (limit - 10)
    task = {"id": "t", "title": "x", "description": "y"}
    raw, err = w._call_model_step(task, 0, "worker_coder",
                                  "prompt utente", 256)
    assert raw == ""
    assert err.startswith("ERROR: context budget exceeded")
    assert "insufficient prompt budget" in err or "system prompt" in err


def test_fast_lane_prompt_entro_budget_e_coda_preservata(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    w = _worker(tmp_path)
    (w.tools.project_root / "main.py").write_text(
        "print('old')\n" + ("x" * 20000), encoding="utf-8")
    cfg = SimpleNamespace(enabled=True, max_attempts=1, max_tokens=128,
                          max_task_chars=2000)
    task = {"id": "f1", "title": "Correggi main.py",
            "description": "Sostituisci il contenuto", "best_of": 1}
    out = w._execute_fast_lane(task, "main.py", cfg)
    assert out.startswith("File scritto")
    assert len(w.models.calls) == 1
    call = w.models.calls[0]
    limit = budget_for(w.models, "worker_coder").max_chars
    assert len(call["prompt"]) + len(call["system"]) <= limit
    assert call["prompt"].endswith("NEW CONTENT:")
    assert "prompt trimmed" in call["prompt"]
    assert "Correggi main.py" in call["prompt"]


def test_single_shot_prompt_entro_budget_e_coda_preservata(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    w = _worker(tmp_path)
    (w.tools.project_root / "gui.py").write_text(
        "old = 1\n" + ("y" * 20000), encoding="utf-8")
    cfg = SimpleNamespace(max_attempts=1, max_tokens=128)
    task = {"id": "s1", "title": "Crea GUI", "description": "finestra"}
    out = w._execute_skill_single_shot(
        task, "gui.py", "## SKILL\n" + ("z" * 5000), cfg)
    assert out.startswith("File scritto")
    assert len(w.models.calls) == 1
    call = w.models.calls[0]
    limit = budget_for(w.models, "worker_coder").max_chars
    assert len(call["prompt"]) + len(call["system"]) <= limit
    assert call["prompt"].endswith("NEW CONTENT:")
    assert "prompt trimmed" in call["prompt"]


def test_direct_prompt_entro_budget(tmp_path):
    captured = []

    class _Client:
        models_cfg = {"m": {"num_ctx": 2048, "num_predict": 512}}

        def call(self, model_key, prompt, system=None, max_tokens=None):
            captured.append({"prompt": prompt, "system": system})
            return "print('ok')\n"

    from CORE.skill_executor import run_direct
    task = {"title": "Crea script " + ("t" * 20000),
            "description": "Dettagli: " + ("d" * 5000)}
    res = run_direct(task, str(tmp_path / "proj"), model_key="m",
                     client=_Client(), max_retries=1,
                     enable_routing=False)
    assert captured
    call = captured[0]
    limit = budget_for(_Client(), "m").max_chars
    assert len(call["prompt"]) + len(call["system"]) <= limit
    assert "OUTPUT RULES" in call["prompt"]
    assert "prompt trimmed" in call["prompt"]
    assert res["ok"] is True


def test_correction_prompt_max_chars_preserva_tail():
    prompt = build_correction_prompt(
        original_task="task " * 1000,
        previous_code="code " * 2000,
        stderr="errore " * 1000,
        max_chars=1000,
    )
    assert len(prompt) <= 1000
    assert prompt.startswith("Fix the following error")
    assert prompt.endswith(_DIRECTIVE_TAIL)
    assert "prompt trimmed" in prompt


def _subagent_cfg(tmp_path, num_ctx=2048, num_predict=512):
    (tmp_path / "project").mkdir(exist_ok=True)
    return {
        "paths": {"project_root": str(tmp_path / "project"),
                  "state_dir": str(tmp_path / "state")},
        "models": {"worker_coder": {
            "name": "fake-coder", "num_ctx": num_ctx,
            "num_predict": num_predict, "think": False}},
        "security": {},
    }


def test_subagent_prompt_entro_budget(tmp_path):
    models = _FakeModels(
        {"worker_coder": {"name": "fake-coder", "num_ctx": 2048,
                          "num_predict": 512, "think": False}},
        reply=json.dumps({"thought": "ok", "action": "none", "args": [],
                          "done": True, "result": "fatto"}),
    )
    log = logging.getLogger("test-subagent-gov")
    log.addHandler(logging.NullHandler())
    reg = SubagentRegistry(_subagent_cfg(tmp_path), models, log,
                           temp_fn=lambda: 35.0)
    out = reg.spawn("parent", "worker_coder",
                    "analizza il modulo " + ("q" * 3500))
    aid = re.search(r"'([^']+)'", out).group(1)
    res = reg.run(aid, timeout=10)
    assert not res.startswith("ERROR")
    assert models.calls
    limit = budget_for(models, "worker_coder").max_chars
    for call in models.calls:
        assert len(call["prompt"]) + len(call["system"]) <= limit


def test_subagent_fail_closed_su_budget_impossibile(tmp_path):
    models = _FakeModels(
        {"worker_coder": {"name": "fake-coder", "num_ctx": 512,
                          "num_predict": 128, "think": False}},
    )
    log = logging.getLogger("test-subagent-gov2")
    log.addHandler(logging.NullHandler())
    reg = SubagentRegistry(_subagent_cfg(tmp_path, num_ctx=512,
                                         num_predict=128),
                           models, log, temp_fn=lambda: 35.0)
    out = reg.spawn("parent", "worker_coder", "analizza " + ("q" * 3000))
    aid = re.search(r"'([^']+)'", out).group(1)
    res = reg.run(aid, timeout=10)
    assert res.startswith("ERROR: context budget exceeded")
    assert models.calls == []


def test_initial_prompt_estremo_preserva_task_regole_e_memoria_recente(tmp_path):
    w = _worker(tmp_path)
    system_len = 1200
    w._system_for_step = lambda task, step: "S" * system_len
    w._project_state = lambda: "(empty project)"
    w._build_ctx = lambda task, model_key=None: (
        "RUN-START " + ("m" * 20000) + " RUN-RECENT-TAIL")
    task = {"id": "t1", "title": "TASK-UNICA",
            "description": "DESC-START " + ("d" * 20000) + " DESC-END"}
    prompt = w._build_initial_prompt(task, model_key="worker_coder")
    limit = budget_for(w.models, "worker_coder").max_chars
    assert len(prompt) + system_len <= limit
    assert "TASK-UNICA" in prompt
    assert "RULES:" in prompt
    assert "PLAN:" in prompt
    assert prompt.endswith("First step (JSON only):")
    assert "RUN-RECENT-TAIL" in prompt
    assert "context trimmed" in prompt
    assert "RUN-START" not in prompt
    assert "DESC-START" in prompt


def test_orchestrator_correction_prompt_entro_budget():
    from CORE.orchestrator import Orchestrator

    captured = {}

    class _Queue:
        STATUS_FINAL = "failed_definitively"

        def fail_with_correction(self, task_id, reason, correction,
                                 cooldown_sec=0):
            captured["correction"] = correction
            return "pending"

    class _WorkerStub:
        model_key = "m"
        models = SimpleNamespace(models_cfg={
            "m": {"num_ctx": 512, "num_predict": 128}})

    orch = Orchestrator.__new__(Orchestrator)
    orch.queue = _Queue()
    orch.log = logging.getLogger("test-orch-corr-budget")
    orch.retry_cooldown_sec = 0
    task = {"id": "t1", "title": "fix", "description": "d" * 8000}
    status = orch._process_worker_failure(
        task, "errore " * 1000, "codice " * 1000, _WorkerStub())
    assert status == "pending"
    limit = budget_for(_WorkerStub.models, "m").max_chars
    correction = captured["correction"]
    assert len(correction) <= min(4000, limit)
    assert correction.endswith(_DIRECTIVE_TAIL)
    assert "prompt trimmed" in correction
