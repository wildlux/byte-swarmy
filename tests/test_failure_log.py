from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.failure_log import record_failure, list_failures  # noqa: E402


def test_record_and_list_failures(tmp_path):
    db = tmp_path / "failure_log.db"
    rid = record_failure(
        kind="repeated_action",
        reason="patch_code repeated 3x",
        task_id="t1",
        task_title="demo",
        agent_id="w1",
        attempts=3,
        context={"tool": "patch_code"},
        db_path=db,
    )
    assert rid == 1
    rows = list_failures(db_path=db)
    assert len(rows) == 1
    r = rows[0]
    assert r["kind"] == "repeated_action"
    assert r["task_id"] == "t1"
    assert r["attempts"] == 3
    assert "patch_code" in r["reason"]
