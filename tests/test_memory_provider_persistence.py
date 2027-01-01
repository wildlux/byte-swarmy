"""Test persistenza SQLite: compact archiviazioni e limit eventi recenti."""
from __future__ import annotations

import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.memory_provider import SQLiteMemoryProvider  # noqa: E402


def _tmpdir() -> Path:
    return Path(tempfile.mkdtemp(prefix="bsw-memprov-"))


def test_get_events_limit_restituisce_i_piu_recenti():
    d = _tmpdir()
    prov = SQLiteMemoryProvider(d)
    for i in range(5):
        prov.save_event("a1", {"type": "t", "content": f"e{i}", "ts": i})
    ev = prov.get_events("a1", limit=2)
    assert [e["content"] for e in ev] == ["e3", "e4"]


def test_compact_memory_archivia_eventi_vecchi():
    d = _tmpdir()
    prov = SQLiteMemoryProvider(d)
    for i in range(3):
        prov.save_event("a2", {"type": "t", "content": f"old-{i}", "ts": i})
    prov.compact_memory("a2", "riassunto")
    assert prov.get_events("a2") == []
    # Nuovo provider (simula riavvio): gli eventi archiviati non tornano.
    prov2 = SQLiteMemoryProvider(d)
    assert prov2.get_events("a2") == []
    with sqlite3.connect(prov2.db_path) as conn:
        rows = conn.execute(
            "SELECT content, is_summary, archived FROM events WHERE agent_id = ?",
            ("a2",),
        ).fetchall()
    assert any(r[0] == "riassunto" and r[1] == 1 for r in rows)
    archived = [r for r in rows if r[0].startswith("old-")]
    assert len(archived) == 3 and all(r[2] == 1 for r in archived)


def test_migrazione_db_senza_colonna_archived():
    d = _tmpdir()
    db = d / "memory_event_store.db"
    with sqlite3.connect(db) as conn:
        conn.execute(
            "CREATE TABLE events (id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "agent_id TEXT NOT NULL, ts REAL NOT NULL, type TEXT, "
            "content TEXT, metadata TEXT, is_summary BOOLEAN DEFAULT 0)"
        )
        conn.execute(
            "INSERT INTO events (agent_id, ts, type, content, metadata) "
            "VALUES ('a3', 1, 't', 'legacy', '{}')"
        )
        conn.commit()
    prov = SQLiteMemoryProvider(d)
    assert [e["content"] for e in prov.get_events("a3")] == ["legacy"]



def test_diecimila_eventi_lettura_default_limitata_ai_recenti():
    d = _tmpdir()
    prov = SQLiteMemoryProvider(d)
    with sqlite3.connect(prov.db_path) as conn:
        conn.executemany(
            "INSERT INTO events (agent_id, ts, type, content, metadata) "
            "VALUES ('big', ?, 't', ?, '{}')",
            [(float(i), f"e{i}") for i in range(10000)],
        )
        conn.commit()
    ev = prov.get_events("big")
    assert len(ev) == 200
    assert ev[0]["content"] == "e9800"
    assert ev[-1]["content"] == "e9999"
    assert prov.get_events("big", limit=5)[0]["content"] == "e9995"
    assert prov.get_events("big", limit=0) == []


def test_clear_short_term_archivia_attivi_preserva_riassunti():
    d = _tmpdir()
    prov = SQLiteMemoryProvider(d)
    for i in range(3):
        prov.save_event("a4", {"type": "t", "content": f"vecchio-{i}", "ts": i})
    prov.compact_memory("a4", "riassunto-1")
    for i in range(2):
        prov.save_event("a4", {"type": "t", "content": f"attivo-{i}", "ts": 10 + i})

    prov.clear_short_term("a4")
    assert prov.get_events("a4") == []
    prov2 = SQLiteMemoryProvider(d)
    assert prov2.get_events("a4") == []
    with sqlite3.connect(prov2.db_path) as conn:
        rows = conn.execute(
            "SELECT content, is_summary, archived FROM events WHERE agent_id = ?",
            ("a4",),
        ).fetchall()
    active = [r[0] for r in rows if r[1] == 0 and r[2] == 0]
    archived = [r[0] for r in rows if r[1] == 0 and r[2] == 1]
    summaries = [r[0] for r in rows if r[1] == 1]
    assert active == []
    assert sorted(archived) == [
        "attivo-0", "attivo-1", "vecchio-0", "vecchio-1", "vecchio-2"]
    assert summaries == ["riassunto-1"]
