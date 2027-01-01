# -*- coding: utf-8 -*-
"""REL-03: coerenza transizioni stato queue."""
from __future__ import annotations

import logging
from pathlib import Path

from CORE.task_queue import TaskQueue


class _Log:
    def info(self, *a, **k): pass
    def warning(self, *a, **k): pass
    def error(self, *a, **k): pass
    def debug(self, *a, **k): pass


def _q(tmp_path):
    return TaskQueue(tmp_path / "tasks", _Log())


def test_mark_done_does_not_override_terminal_or_blocked(tmp_path):
    q = _q(tmp_path)
    t1 = q.add({"title": "def"})
    t2 = q.add({"title": "human"})
    t3 = q.add({"title": "await"})
    q.set_status(t1, TaskQueue.STATUS_FINAL)
    q.needs_human(t2, "need")
    q.mark_awaiting_human(t3, "risk")

    q.mark_done(t1, "ok")
    q.mark_done(t2, "ok")
    q.mark_done(t3, "ok")

    assert q.get_by_id(t1)["status"] == TaskQueue.STATUS_FINAL
    assert q.get_by_id(t2)["status"] == "needs_human"
    assert q.get_by_id(t3)["status"] == "awaiting_human_approval"


def test_fail_with_correction_respects_limit(tmp_path):
    q = _q(tmp_path)
    tid = q.add({"title": "t"})
    q.next_pending()
    s1 = q.fail_with_correction(tid, "e1", "fix1", retry_limit=2)
    s2 = q.fail_with_correction(tid, "e2", "fix2", retry_limit=2)
    s3 = q.fail_with_correction(tid, "e3", "fix3", retry_limit=2)
    assert s1 == "pending"
    assert s2 == "pending"
    assert s3 == TaskQueue.STATUS_FINAL
    row = q.get_by_id(tid)
    assert row["status"] == TaskQueue.STATUS_FINAL
    assert row["attempts"] == 3
