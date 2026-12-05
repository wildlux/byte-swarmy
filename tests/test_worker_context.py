# -*- coding: utf-8 -*-
"""B2 (P0 1.2–1.3) — una sola sorgente CTX e memoria per-case isolata.

- ``_build_initial_prompt`` non deve avere il parametro morto ``context``;
- il blocco CTX si costruisce in un solo punto (``_build_ctx``);
- history/errori di un caso non devono comparire nel CTX di un altro caso.

Offline: nessun LLM, nessuna rete.
"""
from __future__ import annotations

import inspect
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import CORE.persistent_memory as pm
from CORE.worker import Worker


class _FakeModels:
    models_cfg = {}


class _FakeMemory:
    def __init__(self, text: str = ""):
        self.text = text
        self.calls: list[int] = []

    def build_context(self, max_tokens: int = 0) -> str:
        self.calls.append(max_tokens)
        return self.text


class _FakeTools:
    def __init__(self, root: Path):
        self.project_root = root


@pytest.fixture
def worker(tmp_path, monkeypatch):
    monkeypatch.setattr(pm, "MEMORY_FILE", tmp_path / "persistent_memory.json")
    w = Worker.__new__(Worker)
    w.agent_id = "b2-test"
    w.model_key = "qwen2.5-coder:3b"
    w.models = _FakeModels()
    w.memory = _FakeMemory("RUN-CTX")
    w.tools = _FakeTools(tmp_path)
    Worker._system_prompt_cache = {}
    return w


def test_build_initial_prompt_non_ha_context_morto():
    params = inspect.signature(Worker._build_initial_prompt).parameters
    assert "context" not in params
    assert "model_key" in params


def test_initial_prompt_usa_una_sola_sorgente_ctx(worker):
    source = inspect.getsource(Worker._build_initial_prompt)
    assert "build_context_for_prompt" not in source
    assert "_build_ctx" in source


def test_ctx_unisce_memoria_run_e_persistente_per_case(worker):
    pm.record_task_completed(
        "case-a", "Task del caso A", "ok", case_id="case-a")
    pm.record_task_completed(
        "case-b", "Task del caso B", "ok", case_id="case-b")

    task = {
        "id": "case-a",
        "case_id": "case-a",
        "title": "Crea main.py",
        "description": "script Python",
    }
    prompt = worker._build_initial_prompt(task, model_key="qwen2.5-coder:3b")

    assert "RUN-CTX" in prompt
    assert "Task del caso A" in prompt
    assert "Task del caso B" not in prompt
    assert worker.memory.calls


def test_history_e_errori_isolati_per_case(tmp_path, monkeypatch):
    monkeypatch.setattr(pm, "MEMORY_FILE", tmp_path / "persistent_memory.json")

    pm.record_task_completed("case-a", "Task A", "ok", case_id="case-a")
    pm.record_task_completed("case-b", "Task B", "ok", case_id="case-b")
    for _ in range(2):
        pm.record_error(
            "SyntaxError", "errore ricorrente del caso A", case_id="case-a")
        pm.record_error(
            "NameError", "errore ricorrente del caso B", case_id="case-b")

    ctx_a = pm.build_context_for_prompt(case_id="case-a")
    ctx_b = pm.build_context_for_prompt(case_id="case-b")

    assert "Task A" in ctx_a
    assert "Task B" not in ctx_a
    assert "caso A" in ctx_a
    assert "caso B" not in ctx_a

    assert "Task B" in ctx_b
    assert "Task A" not in ctx_b
    assert "caso B" in ctx_b
    assert "caso A" not in ctx_b


def test_senza_case_id_il_comportamento_resta_globale(tmp_path, monkeypatch):
    monkeypatch.setattr(pm, "MEMORY_FILE", tmp_path / "persistent_memory.json")
    pm.record_task_completed("legacy", "Task legacy", "ok")

    ctx = pm.build_context_for_prompt()
    assert "Task legacy" in ctx
