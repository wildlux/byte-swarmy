"""Test loop guard orchestratore: niente fallback su task definitivi."""
from __future__ import annotations

import logging
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.orchestrator import Orchestrator  # noqa: E402


class _Queue:
    RETRY_LIMIT = 3

    def __init__(self, status: str, attempts: int):
        self.row = {"id": "t1", "status": status, "attempts": attempts}
        self.mark_pending_calls = 0

    def get_by_id(self, task_id: str):
        return dict(self.row)

    def mark_pending(self, task_id: str):
        self.mark_pending_calls += 1
        self.row["status"] = "pending"


def _orchestrator(queue):
    obj = Orchestrator.__new__(Orchestrator)
    obj.queue = queue
    obj.log = logging.getLogger("test-loop-guard")
    obj.calls = []

    def execute_task(task, worker):
        obj.calls.append(worker.model_key)
        return False

    obj._execute_task_with_worker = execute_task
    obj._build_worker = lambda task_id, model_key: SimpleNamespace(model_key=model_key)
    return obj


def test_task_definitivo_non_viene_rieseguito_da_fallback():
    q = _Queue("failed_definitively", attempts=4)
    orch = _orchestrator(q)
    worker = SimpleNamespace(model_key="worker_coder")

    orch._execute_with_model_fallback({"id": "t1"}, worker)

    assert q.mark_pending_calls == 0
    assert orch.calls == ["worker_coder"]
    assert q.row["status"] == "failed_definitively"


def test_task_pending_entro_limite_fa_fallback():
    q = _Queue("pending", attempts=1)
    orch = _orchestrator(q)
    worker = SimpleNamespace(model_key="worker_coder")

    orch._execute_with_model_fallback({"id": "t1"}, worker)

    assert q.mark_pending_calls == 1
    assert orch.calls == ["worker_coder", "worker_coder_big"]
