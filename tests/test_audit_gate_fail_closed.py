# -*- coding: utf-8 -*-
"""SEC-04: audit gate crash -> fail-closed in strict, fail-open in advisory."""
from __future__ import annotations

import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.orchestrator import Orchestrator  # noqa: E402
import CORE.audit_gate as audit_gate  # noqa: E402


class _FakeQueue:
    def __init__(self):
        self.failed = []

    def mark_failed(self, task_id, reason):
        self.failed.append((task_id, reason))


def _fake_orch():
    obj = Orchestrator.__new__(Orchestrator)
    obj.log = logging.getLogger("test-audit-gate")
    obj.queue = _FakeQueue()
    return obj


def test_audit_gate_crash_fail_closed_in_strict(monkeypatch):
    orch = _fake_orch()
    monkeypatch.setattr(audit_gate, "load_gate_config",
                        lambda: {"enabled": True, "mode": "strict", "target": "auto", "categories": []})
    monkeypatch.setattr(audit_gate, "check_audit_gate",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))

    blocked = orch._audit_gate_blocks({"id": "t1", "title": "x", "description": "y"})

    assert blocked is True
    assert orch.queue.failed and orch.queue.failed[0][0] == "t1"
    assert "audit_gate_error" in orch.queue.failed[0][1]


def test_audit_gate_crash_fail_open_in_advisory(monkeypatch):
    orch = _fake_orch()
    monkeypatch.setattr(audit_gate, "load_gate_config",
                        lambda: {"enabled": True, "mode": "advisory", "target": "auto", "categories": []})
    monkeypatch.setattr(audit_gate, "check_audit_gate",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))

    blocked = orch._audit_gate_blocks({"id": "t2", "title": "x", "description": "y"})

    assert blocked is False
    assert orch.queue.failed == []
