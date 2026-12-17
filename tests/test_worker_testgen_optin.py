# -*- coding: utf-8 -*-
"""D — test generation opt-in: l'eval non deve chiamare il 3B dopo ogni write.

Offline, zero LLM: il worker usa un modello a risposte scriptate e un
generatore di test finto che registra le chiamate.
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

logger = logging.getLogger("test-worker-testgen-optin")
logger.addHandler(logging.NullHandler())


class _ScriptedModel:
    def __init__(self, replies):
        self.replies = list(replies)

    def call_streaming(self, **_kwargs):
        if self.replies:
            return self.replies.pop(0)
        return json.dumps({"thought": "fine", "action": "none", "args": [],
                           "done": True, "result": "fatto"})


def _reply(action, *args):
    return json.dumps({"thought": action, "action": action,
                       "args": list(args), "done": False})


def _done():
    return json.dumps({"thought": "fine", "action": "none", "args": [],
                       "done": True, "result": "fatto"})


def _make_worker(tmp_path, replies, **kwargs):
    project = tmp_path / "project"
    state = tmp_path / "state"
    project.mkdir()
    state.mkdir()
    cfg = {
        "paths": {"project_root": str(project), "state_dir": str(state)},
        "routing": {"max_file_size_readable": 50_000, "timeout_bash": 5},
        "security": {"enabled": True, "max_output_chars": 5_000,
                     "max_file_size_write": 200_000,
                     "max_file_size_bytes": 2_000_000,
                     "max_memory_mb": 256},
    }
    tools = ToolSet(cfg, logger)
    memory = AgentMemory("testgen-optin", state, None, logger)
    return Worker("testgen-optin", "worker_coder", tools, memory,
                  _ScriptedModel(replies), logger, **kwargs)


def test_flag_off_salta_il_generatore_dopo_write(tmp_path):
    calls: list[tuple] = []
    worker = _make_worker(
        tmp_path,
        [_reply("write_file", "calcolo.py",
                "def add(a, b):\n    return a + b\n"), _done()],
        enable_test_generation=False,
    )
    worker.test_generator = SimpleNamespace(
        generate_and_verify=lambda *a, **k: calls.append(a) or "ERROR: boom")

    result = worker.execute({
        "id": "optin-off",
        "title": "Crea add",
        "description": "Scrivi add in calcolo.py",
        "allow_unverified_done": True,
    })

    assert not result.startswith("ERROR"), result
    assert calls == []


def test_flag_off_toglie_il_nudge_a_creare_test(tmp_path):
    worker = _make_worker(tmp_path, [], enable_test_generation=False)
    task = {"id": "t", "title": "Crea add",
            "description": "Scrivi add in calcolo.py"}
    system = worker._build_system(task)
    assert "Do not create test files" in system
    assert "Run test" not in system
    msg = worker.tools.run_test_suite()
    assert msg.startswith("INFO:")
    assert "Create tests/" not in msg
    assert "Do not create test files" in msg


def test_default_mantiene_il_nudge_test(tmp_path):
    worker = _make_worker(tmp_path, [])
    task = {"id": "t", "title": "Crea add",
            "description": "Scrivi add in calcolo.py"}
    system = worker._build_system(task)
    assert worker._tests_rule() == "Run tests after writing."
    assert "Run tests after writing." in system
    assert worker.tools.test_generation_enabled is True
    msg = worker.tools.run_test_suite()
    assert "Create tests/" in msg


def test_default_attivo_chiama_il_generatore_una_volta(tmp_path):
    calls: list[tuple] = []
    worker = _make_worker(
        tmp_path,
        [_reply("write_file", "calcolo.py",
                "def add(a, b):\n    return a + b\n"), _done()],
    )
    worker.test_generator = SimpleNamespace(
        generate_and_verify=lambda *a, **k: calls.append(a) or "OK: skip")

    result = worker.execute({
        "id": "optin-default",
        "title": "Crea add",
        "description": "Scrivi add in calcolo.py",
        "allow_unverified_done": True,
    })

    assert not result.startswith("ERROR"), result
    assert len(calls) == 1
