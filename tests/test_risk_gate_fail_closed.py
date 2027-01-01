# -*- coding: utf-8 -*-
import logging
from CORE.orchestrator import Orchestrator

class Q:
    def __init__(self):
        self.awaited = []
        self.failed = []
    def mark_awaiting_human(self, task_id, reason=""):
        self.awaited.append((task_id, reason))
    def mark_failed(self, task_id, error=""):
        self.failed.append((task_id, error))

class Tools:
    class runtime:
        @staticmethod
        def verify_boot(*a, **k):
            return "OK"

def _make():
    o = Orchestrator.__new__(Orchestrator)
    o.log = logging.getLogger("test-risk-gate")
    o.log.addHandler(logging.NullHandler())
    o.queue = Q()
    o.tools = Tools()
    o.boot_timeout = 1
    return o


def test_risk_gate_fail_closed_on_classifier_error(monkeypatch):
    o = _make()
    import CORE.orchestrator as orch

    def boom(task):
        raise RuntimeError("boom")

    monkeypatch.setattr(orch, "classify_risk", boom)
    task = {"id": 7, "title": "GUI tweak", "description": "touch core"}
    ok = o._passes_risk_and_boot_gates(task)
    assert ok is False
    assert o.queue.awaited and o.queue.awaited[0][0] == 7
    assert "classifier_error" in o.queue.awaited[0][1]

def test_boot_smoke_fail_closed_blocks_task(monkeypatch):
    o = _make()
    import CORE.orchestrator as orch

    monkeypatch.setattr(orch, "classify_risk", lambda task: {"level": "L0", "reasons": []})
    o.tools.runtime.verify_boot = staticmethod(lambda *a, **k: "ERROR: boom")
    task = {"id": 9, "title": "fix GUI", "description": "touch core"}
    ok = o._passes_risk_and_boot_gates(task)
    assert ok is False
    assert o.queue.failed and o.queue.failed[0][0] == 9
