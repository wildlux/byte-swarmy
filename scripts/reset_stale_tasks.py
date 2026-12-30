#!/usr/bin/env python3
"""Ripristina task bloccati in 'running' (recovery manuale).

Uso:
  python scripts/reset_stale_tasks.py --db state/tasks.db --older-min 30
  python scripts/reset_stale_tasks.py --db state/tasks.db --older-min 30 --apply
"""
from __future__ import annotations

import argparse
import sqlite3
import time


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="state/tasks.db")
    ap.add_argument("--older-min", type=int, default=30)
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    cutoff = time.time() - (args.older_min * 60)
    con = sqlite3.connect(args.db)
    con.row_factory = sqlite3.Row
    try:
        rows = con.execute(
            "SELECT id,title,status,started_at FROM tasks WHERE status='running'"
        ).fetchall()
    except Exception as e:
        print(f"ERROR: cannot read tasks ({e})")
        con.close()
        return 1
    stale = [r for r in rows if (r["started_at"] or 0) > 0 and float(r["started_at"]) < cutoff]
    print(f"running={len(rows)} stale={len(stale)} older_min={args.older_min} apply={args.apply}")
    for r in stale:
        age = int((time.time() - float(r["started_at"] or 0)) / 60)
        print(f"- {r['id']} age_min={age} title={str(r['title'] or '')[:80]}")
    if args.apply and stale:
        ids = [r["id"] for r in stale]
        q = f"UPDATE tasks SET status='pending', started_at=NULL WHERE id IN ({','.join('?' for _ in ids)})"
        con.execute(q, ids)
        con.commit()
        print(f"reset={len(ids)}")
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
