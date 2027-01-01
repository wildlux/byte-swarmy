#!/usr/bin/env python3
"""Report rapido metriche task (misura prima di ottimizzare)."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "state" / "tasks.db"


def main() -> int:
    db = DB
    if not db.exists() or db.stat().st_size == 0:
        # fallback: cerca queue.db
        cand = list((ROOT / "state").glob("**/queue.db"))
        db = cand[0] if cand else db
    if not db.exists() or db.stat().st_size == 0:
        print(json.dumps({"ok": False, "reason": "no task db with data", "checked": str(DB)}, indent=2))
        return 0
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    try:
        rows = con.execute(
            "SELECT status, attempts, first_try FROM tasks"
        ).fetchall()
    except Exception as e:
        print(json.dumps({"ok": False, "reason": str(e), "db": str(db)}, indent=2))
        return 0
    finally:
        con.close()
    total = len(rows)
    by_status = {}
    attempts = []
    first_try = {"yes": 0, "no": 0, "unknown": 0}
    for r in rows:
        st = r["status"] or "unknown"
        by_status[st] = by_status.get(st, 0) + 1
        a = int(r["attempts"] or 0)
        attempts.append(a)
        ft = r["first_try"]
        if ft == 1:
            first_try["yes"] += 1
        elif ft == 0:
            first_try["no"] += 1
        else:
            first_try["unknown"] += 1
    avg_attempts = round(sum(attempts) / total, 2) if total else 0.0
    done = by_status.get("done", 0)
    failed = by_status.get("failed_definitively", 0) + by_status.get("failed", 0) + by_status.get("stuck", 0)
    report = {
        "total": total,
        "by_status": dict(sorted(by_status.items())),
        "avg_attempts": avg_attempts,
        "max_attempts": max(attempts) if attempts else 0,
        "first_try": first_try,
        "done": done,
        "failed_terminal": failed,
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
