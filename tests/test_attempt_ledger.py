# -*- coding: utf-8 -*-
"""P1-3 — budget globale di retry per task + attempt ledger."""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.attempt_ledger import (  # noqa: E402
    AttemptLedger,
    MAX_TASK_RETRIES,
)
from CORE.memory import AgentMemory  # noqa: E402
from CORE.tools import ToolSet  # noqa: E402
from CORE.worker import Worker  # noqa: E402

logger = logging.getLogger("test-attempt-ledger")
logger.addHandler(logging.NullHandler())


class _FakeLog:
    def warning(self, *a, **k):
        pass

    def info(self, *a, **k):
        pass

    def debug(self, *a, **k):
        pass


class _FakeMemory:
    def __init__(self):
        self.events = []

    def add_event(self, event):
        self.events.append(event)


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


def _worker(tmp_path, replies):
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
    memory = AgentMemory("ledger-test", state, None, logger)
    model = _ScriptedModel(replies)
    worker = Worker("ledger-test", "worker_coder", tools, memory, model,
                    logger)
    worker.test_generator = SimpleNamespace(
        generate_and_verify=lambda *a, **k: "OK: skip")
    return worker, model


def _done(text):
    return json.dumps({"thought": "chiudo", "action": "none", "args": [],
                       "done": True, "result": text})


def _write(path, content):
    return json.dumps({"thought": "scrivo", "action": "write_file",
                       "args": [path, content], "done": False})


def test_ledger_budget_globale_e_limite_per_gate():
    ledger = AttemptLedger(max_retries=3)
    assert ledger.max_retries == 3
    assert AttemptLedger().max_retries == MAX_TASK_RETRIES == 6
    assert ledger.allow("marker", 0, limit=2, detail="m1") is True
    assert ledger.allow("marker", 1, limit=2, detail="m2") is True
    # Limite locale del gate raggiunto.
    assert ledger.allow("marker", 2, limit=2) is False
    assert ledger.used == 2 and ledger.remaining == 1
    # Il budget globale è condiviso tra gate diversi.
    assert ledger.allow("plan", 3, limit=2, detail="p1") is True
    assert ledger.exhausted is True
    assert ledger.allow("test", 4, limit=2) is False
    assert ledger.count("marker") == 2
    assert ledger.count("plan") == 1
    summary = ledger.summary()
    assert summary["used"] == 3
    assert summary["remaining"] == 0
    assert summary["per_gate"] == {"marker": 2, "plan": 1}
    assert [r["gate"] for r in summary["records"]] == [
        "marker", "marker", "plan"]


def test_try_task_retry_fail_closed_e_un_solo_evento_di_esaurimento():
    w = Worker.__new__(Worker)
    w.agent_id = "ledger-unit"
    w.log = _FakeLog()
    w.memory = _FakeMemory()
    w.attempt_ledger = AttemptLedger(max_retries=1)
    w.last_attempt_ledger = w.attempt_ledger.summary()
    w._retry_budget_warned = False
    assert w._try_task_retry("marker", 0, 0, 2, detail="missing") is True
    assert w.attempt_ledger.used == 1
    # Secondo retry (anche di un gate diverso) bloccato dal budget globale.
    assert w._try_task_retry("test", 1, 0, 2, detail="failed") is False
    assert w._try_task_retry("contract", 2, 0, 2, detail="bad") is False
    events = [e for e in w.memory.events
              if e.get("type") == "retry_budget_exhausted"]
    assert len(events) == 1
    assert "retry 1/1" in events[0]["content"]
    assert w.last_attempt_ledger["exhausted"] is True


def test_worker_global_budget_cap_anche_se_il_gate_locale_avrebbe_retry(tmp_path):
    senza = (
        "from PyQt6.QtWidgets import QApplication, QWidget\n\n"
        "class MainWindow(QWidget):\n    pass\n\n"
        "app = QApplication([])\n"
    )
    task = {
        "id": "ledger-1",
        "title": "Finestra con segnali e slot",
        "description": ("Crea una finestra PyQt6 con segnali custom e "
                        "slot collegati."),
        "allow_unverified_done": True,
    }
    worker, model = _worker(tmp_path, [
        _write("main.py", senza),
        _done("primo"),
        _done("secondo"),
    ])
    # Con budget 1 il primo done consuma il retry marker; il secondo done
    # non può consumare il secondo retry locale (2/2) perché il ledger è
    # esaurito: viene accettato con warning e senza ulteriore chiamata LLM.
    worker.MAX_TASK_RETRIES = 1

    result = worker.execute(task)

    assert result == "secondo"
    assert len(model.calls) == 3
    assert worker.attempt_ledger.used == 1
    assert worker.attempt_ledger.exhausted is True
    assert worker.attempt_ledger.count("marker") == 1
    assert worker.last_attempts == 2
    assert worker.last_attempt_ledger["per_gate"] == {"marker": 1}
    history = worker.memory.get_history()
    assert any(e.get("type") == "retry_budget_exhausted" for e in history)
    assert any(e.get("type") == "attempt_ledger" for e in history)
