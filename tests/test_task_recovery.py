# -*- coding: utf-8 -*-
"""REL-01: recovery automatico task running orfani (stale)."""
from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.task_queue import TaskQueue  # noqa: E402


def _q(tmp_path):
    return TaskQueue(tmp_path / "state", logging.getLogger("test-recovery"))


def _add_running(q: TaskQueue, title: str, started_at: float, attempts: int = 0) -> str:
    task_id = q.add({"title": title, "description": "d", "type": "code"})
    with q._get_conn() as conn:
        conn.execute(
            "UPDATE tasks SET status='running', started_at=?, attempts=? WHERE id=?",
            (started_at, attempts, task_id),
        )
        conn.commit()
    return task_id


def test_recover_stale_running_marks_pending(tmp_path):
    q = _q(tmp_path)
    old = _add_running(q, "old", started_at=time.time() - 7200)
    fresh = _add_running(q, "fresh", started_at=time.time() - 10)

    n = q.recover_stale_running(stale_minutes=30)

    assert n == 1
    old_row = q.get_by_id(old)
    fresh_row = q.get_by_id(fresh)
    assert old_row["status"] == "pending"
    assert old_row["started_at"] is None
    assert old_row["attempts"] == 1
    assert "stale_running" in (old_row.get("last_error") or "")
    assert fresh_row["status"] == "running"


def test_recover_stale_running_is_idempotent(tmp_path):
    q = _q(tmp_path)
    _add_running(q, "old", started_at=time.time() - 7200)

    assert q.recover_stale_running(stale_minutes=30) == 1
    assert q.recover_stale_running(stale_minutes=30) == 0


def test_recover_stale_running_respects_retry_limit(tmp_path):
    q = _q(tmp_path)
    # già oltre il limite: recovery deve marcare definitivo, non pending
    old = _add_running(q, "old", started_at=time.time() - 7200,
                       attempts=TaskQueue.RETRY_LIMIT)

    n = q.recover_stale_running(stale_minutes=30)

    assert n == 1
    row = q.get_by_id(old)
    assert row["status"] == TaskQueue.STATUS_FINAL
    assert row["started_at"] is None
    assert "stale_running" in (row.get("failure_reason") or "")
