"""CORE/failure_log.py — log persistente dei fallimenti ripetuti (sqlite).

Registra quando un task fallisce dopo 3 tentativi/pivot per analisi futura.
Stdlib only.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "data" / "state" / "failure_log.db"


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _conn(db_path: Path = DEFAULT_DB) -> sqlite3.Connection:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(db_path))
    con.execute(
        """CREATE TABLE IF NOT EXISTS failures (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT NOT NULL,
            task_id TEXT,
            task_title TEXT,
            agent_id TEXT,
            kind TEXT NOT NULL,
            reason TEXT,
            attempts INTEGER,
            context_json TEXT
        )"""
    )
    con.commit()
    return con


def record_failure(
    *,
    kind: str,
    reason: str,
    task_id: str | None = None,
    task_title: str | None = None,
    agent_id: str | None = None,
    attempts: int | None = None,
    context: dict[str, Any] | None = None,
    db_path: Path = DEFAULT_DB,
) -> int:
    con = _conn(db_path)
    try:
        cur = con.execute(
            """INSERT INTO failures(ts,task_id,task_title,agent_id,kind,reason,attempts,context_json)
               VALUES (?,?,?,?,?,?,?,?)""",
            (
                _now(),
                task_id,
                task_title,
                agent_id,
                kind,
                reason,
                attempts,
                json.dumps(context or {}, ensure_ascii=False),
            ),
        )
        con.commit()
        return int(cur.lastrowid)
    finally:
        con.close()


def list_failures(limit: int = 50, db_path: Path = DEFAULT_DB) -> list[dict]:
    con = _conn(db_path)
    con.row_factory = sqlite3.Row
    try:
        rows = con.execute(
            "SELECT * FROM failures ORDER BY id DESC LIMIT ?", (int(limit),)
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()
