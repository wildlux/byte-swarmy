from pathlib import Path
from CORE.task_queue import TaskQueue


class _Log:
    def info(self, *a, **k): pass
    def warning(self, *a, **k): pass
    def error(self, *a, **k): pass
    def debug(self, *a, **k): pass


def test_add_next_done(tmp_path: Path):
    q = TaskQueue(tmp_path / "tasks", _Log())
    tid = q.add({"title": "t1", "description": "d1"})
    t = q.next_pending()
    assert t is not None
    assert t["id"] == tid
    assert t["status"] == "running"
    q.mark_done(tid, "ok")
    t2 = q.get_by_id(tid)
    assert t2["status"] == "done"
    assert t2["result"] == "ok"


def test_fail_with_correction_sets_pending_retry(tmp_path: Path):
    q = TaskQueue(tmp_path / "tasks", _Log())
    tid = q.add({"title": "t2"})
    t = q.next_pending()
    assert t["id"] == tid
    status = q.fail_with_correction(tid, "boom", "fix it")
    assert status == "pending"
    t2 = q.get_by_id(tid)
    assert t2["status"] == "pending"
    assert t2["last_error"] == "boom"
def test_list_and_stats(tmp_path: Path):
    q = TaskQueue(tmp_path / "tasks", _Log())
    q.add({"title": "a"})
    q.add({"title": "b"})
    tasks = q.list_tasks()
    assert len(tasks) == 2
    stats = q.stats()
    assert stats.get("pending") == 2

def test_update_task_and_parent_close(tmp_path: Path):
    q = TaskQueue(tmp_path / "tasks", _Log())
    parent = q.add({"title": "parent"})
    c1 = q.add({"title": "c1", "parent": parent})
    c2 = q.add({"title": "c2", "parent": parent})
    q.update_task(c1, status="pending", result="x")
    t1 = q.get_by_id(c1)
    assert t1["result"] == "x"
    # complete children -> parent auto-closed
    q.next_pending(); q.next_pending(); q.next_pending()
    q.mark_done(c1, "ok")
    q.mark_done(c2, "ok")
    p = q.get_by_id(parent)
    assert p["status"] == "done"
