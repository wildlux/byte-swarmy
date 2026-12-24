"""
preferences_db.py — Database SQLite per preferenze utente ricorrenti.

Complementa ``CORE/persistent_memory.py`` (JSON, ultime 30 preferenze)
con uno store strutturato e persistente: chiave univoca, valore JSON,
categoria, contatore di ricorrenza e timestamp.

DB: ``state/preferences.db`` (symlink a ``data/state/preferences.db``,
stessa convenzione di ``debt_ledger.db`` / ``memory_event_store.db``).
Fail-open, WAL, schema idempotente a ogni connessione.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parent.parent
DB_NAME = "state/preferences.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS user_preferences (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'general',
    occurrences INTEGER NOT NULL DEFAULT 1,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_category ON user_preferences(category);
"""


def _root(project_root: Optional[str | Path] = None) -> Path:
    return Path(project_root).resolve() if project_root else ROOT


def _migrate(conn: sqlite3.Connection) -> None:
    """Aggiunge colonne mancanti a DB creati con schema precedente (5 colonne)."""
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(user_preferences)")}
    if "occurrences" not in cols:
        conn.execute(
            "ALTER TABLE user_preferences ADD COLUMN occurrences INTEGER NOT NULL DEFAULT 1"
        )


def _conn(project_root: Optional[str | Path] = None,
          db_path: Optional[str | Path] = None) -> sqlite3.Connection:
    db = Path(db_path).resolve() if db_path else _root(project_root) / DB_NAME
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db), timeout=2)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(_SCHEMA)
    _migrate(conn)
    return conn


def _row_to_dict(row: sqlite3.Row) -> dict:
    d = dict(row)
    try:
        d["value"] = json.loads(d["value"])
    except (TypeError, ValueError):
        pass
    return d


def init(project_root: Optional[str | Path] = None) -> None:
    with _conn(project_root) as conn:
        conn.executescript(_SCHEMA)


def set_pref(project_root: Optional[str | Path], key: str, value: Any,
             category: str = "general",
             db_path: Optional[str | Path] = None) -> dict:
    """Crea o aggiorna una preferenza; incrementa `occurrences` se già nota."""
    if not key or not str(key).strip():
        raise ValueError("key obbligatoria")
    now = time.time()
    raw = json.dumps(value, ensure_ascii=False)
    with _conn(project_root, db_path) as conn:
        conn.execute(
            """INSERT INTO user_preferences (key, value, category, occurrences, created_at, updated_at)
               VALUES (?, ?, ?, 1, ?, ?)
               ON CONFLICT(key) DO UPDATE SET
                 value=excluded.value,
                 category=excluded.category,
                 occurrences=user_preferences.occurrences + 1,
                 updated_at=excluded.updated_at""",
            (key, raw, category or "general", now, now),
        )
        row = conn.execute("SELECT * FROM user_preferences WHERE key=?", (key,)).fetchone()
    return _row_to_dict(row)


def get_pref(project_root: Optional[str | Path], key: str,
             db_path: Optional[str | Path] = None) -> Optional[dict]:
    with _conn(project_root, db_path) as conn:
        row = conn.execute("SELECT * FROM user_preferences WHERE key=?", (key,)).fetchone()
    return _row_to_dict(row) if row else None


def list_prefs(project_root: Optional[str | Path] = None,
               category: Optional[str] = None,
               min_occurrences: int = 1,
               limit: int = 100,
               db_path: Optional[str | Path] = None) -> list[dict]:
    sql = "SELECT * FROM user_preferences WHERE occurrences >= ?"
    args: list[Any] = [min_occurrences]
    if category:
        sql += " AND category = ?"
        args.append(category)
    sql += " ORDER BY occurrences DESC, updated_at DESC LIMIT ?"
    args.append(int(limit))
    with _conn(project_root, db_path) as conn:
        rows = conn.execute(sql, args).fetchall()
    return [_row_to_dict(r) for r in rows]


def delete_pref(project_root: Optional[str | Path], key: str,
                db_path: Optional[str | Path] = None) -> bool:
    with _conn(project_root, db_path) as conn:
        cur = conn.execute("DELETE FROM user_preferences WHERE key=?", (key,))
    return cur.rowcount > 0


def format_context_block(project_root: Optional[str | Path] = None,
                         min_occurrences: int = 2,
                         limit: int = 5,
                         db_path: Optional[str | Path] = None) -> str:
    """Blocco compatto per il prompt worker: solo preferenze ricorrenti."""
    rows = list_prefs(project_root, min_occurrences=min_occurrences,
                      limit=limit, db_path=db_path)
    if not rows:
        return ""
    lines = ["## USER PREFERENCES (recurring)"]
    for r in rows:
        val = r["value"]
        if isinstance(val, str):
            val = val[:160]
        else:
            val = json.dumps(val, ensure_ascii=False)[:160]
        lines.append(f"- {str(r['key'])[:80]} (x{r['occurrences']}): {val}")
    return "\n".join(lines)


def import_from_persistent_memory(project_root: Optional[str | Path] = None) -> int:
    """Importa `user_profile.clarification_preferences` dal JSON legacy (idempotente)."""
    root = _root(project_root)
    path = root / "state" / "persistent_memory.json"
    if not path.exists():
        return 0
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    prefs = data.get("user_profile", {}).get("clarification_preferences", {})
    count = 0
    for key, value in prefs.items():
        if not get_pref(root, key):
            set_pref(root, key, value, category="clarification")
            count += 1
    return count


def main() -> int:
    ap = argparse.ArgumentParser(description="DB preferenze utente ricorrenti")
    ap.add_argument("--root", default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_set = sub.add_parser("set")
    p_set.add_argument("key")
    p_set.add_argument("value")
    p_set.add_argument("--category", default="general")
    p_get = sub.add_parser("get")
    p_get.add_argument("key")
    p_list = sub.add_parser("list")
    p_list.add_argument("--category", default=None)
    p_list.add_argument("--min-occurrences", type=int, default=1)
    p_del = sub.add_parser("delete")
    p_del.add_argument("key")
    sub.add_parser("import-json")
    args = ap.parse_args()

    try:
        if args.cmd == "set":
            print(json.dumps(set_pref(args.root, args.key, args.value, args.category),
                             ensure_ascii=False, indent=2))
        elif args.cmd == "get":
            rec = get_pref(args.root, args.key)
            print(json.dumps(rec, ensure_ascii=False, indent=2) if rec else "NOT_FOUND")
            return 0 if rec else 1
        elif args.cmd == "list":
            print(json.dumps(list_prefs(args.root, args.category, args.min_occurrences),
                             ensure_ascii=False, indent=2))
        elif args.cmd == "delete":
            print("OK" if delete_pref(args.root, args.key) else "NOT_FOUND")
        elif args.cmd == "import-json":
            print(f"IMPORTED {import_from_persistent_memory(args.root)}")
        return 0
    except ValueError as e:
        print(f"ERRORE: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
