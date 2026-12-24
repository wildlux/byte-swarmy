# -*- coding: utf-8 -*-
"""Wiring automatico router sistemistico nel CTX del worker — offline/deterministico.

Verifica: task sysadmin -> blocco sysadmin nel CTX; task non sysadmin ->
nessun blocco; preferenze ricorrenti ancora presenti; fail-open.
"""
from __future__ import annotations

import inspect
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import CORE.persistent_memory as pm
from CORE.preferences_db import set_pref
from CORE.worker import Worker
from tools.sysadmin_route import format_context_block, route


class _FakeModels:
    models_cfg = {}


class _FakeMemory:
    def build_context(self, max_tokens: int = 0) -> str:
        return "RUN-CTX"


class _FakeTools:
    def __init__(self, root: Path):
        self.project_root = root


def _make_worker(tmp_path, monkeypatch):
    monkeypatch.setattr(pm, "MEMORY_FILE", tmp_path / "persistent_memory.json")
    w = Worker.__new__(Worker)
    w.agent_id = "sys-wiring-test"
    w.model_key = "qwen2.5-coder:3b"
    w.models = _FakeModels()
    w.memory = _FakeMemory()
    w.tools = _FakeTools(tmp_path)
    return w


def test_ctx_sysadmin_task_contains_router_block(tmp_path, monkeypatch):
    w = _make_worker(tmp_path, monkeypatch)
    task = {"title": "Diagnosi servizio systemd", "description": "Controlla journalctl e df -h"}
    text = task["title"] + " " + task["description"]
    r = route(text)
    assert r["sysadmin"] is True

    ctx = w._build_ctx(task)
    assert format_context_block(text) in ctx
    assert "## SYSADMIN (L0/L1) — anti-allucinazione comandi" in ctx
    assert r["prompt_hint"] in ctx
    assert f"Skill: {r['skill']}. Refs: {','.join(r['refs'])}" in ctx
    # Unica sorgente: il blocco non e' duplicato fuori dal CTX.
    assert "sysadmin_route" not in inspect.getsource(Worker._build_initial_prompt)


def test_ctx_non_sysadmin_task_has_no_sysadmin_block(tmp_path, monkeypatch):
    w = _make_worker(tmp_path, monkeypatch)
    task = {"title": "Crea main.py", "description": "funzione Python per sommare due numeri"}
    assert route(task["title"] + " " + task["description"])["sysadmin"] is False

    ctx = w._build_ctx(task)
    assert "RUN-CTX" in ctx
    assert "SYSADMIN" not in ctx
    assert "sysadmin-linux" not in ctx
    assert "Usa solo comandi Linux reali" not in ctx


def test_ctx_sysadmin_keeps_recurring_preferences(tmp_path, monkeypatch):
    w = _make_worker(tmp_path, monkeypatch)
    db = tmp_path / "preferences.db"
    set_pref(None, "stile", "conciso", "general", db_path=db)
    set_pref(None, "stile", "conciso", "general", db_path=db)

    task = {"title": "Verifica disco pieno", "description": "Controlla df -h"}
    ctx = w._build_ctx(task)

    assert "## USER PREFERENCES (recurring)" in ctx
    assert "stile (x2): conciso" in ctx
    assert "## SYSADMIN (L0/L1) — anti-allucinazione comandi" in ctx
    assert format_context_block(task["title"] + " " + task["description"]) in ctx


def test_initial_prompt_inherits_sysadmin_ctx(tmp_path, monkeypatch):
    w = _make_worker(tmp_path, monkeypatch)
    task = {"title": "Diagnosi journalctl", "description": "leggi gli ultimi log"}
    prompt = w._build_initial_prompt(task)
    assert "## SYSADMIN (L0/L1) — anti-allucinazione comandi" in prompt
    assert route(task["title"] + " " + task["description"])["prompt_hint"] in prompt


def test_build_ctx_fail_open_on_router_error(tmp_path, monkeypatch):
    w = _make_worker(tmp_path, monkeypatch)
    import tools.sysadmin_route as sr

    def _boom(_text):
        raise RuntimeError("router indisponibile")

    monkeypatch.setattr(sr, "format_context_block", _boom)
    ctx = w._build_ctx({"title": "systemctl status nginx", "description": ""})
    assert "RUN-CTX" in ctx
    assert "SYSADMIN" not in ctx
