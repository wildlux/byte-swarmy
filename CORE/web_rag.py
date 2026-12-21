# -*- coding: utf-8 -*-
"""Mini DB locale per fonti web (RAG): fonte, data, contenuto, ricerca."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from pathlib import Path
from urllib.parse import urlparse


def db_path(state_dir: str | Path) -> Path:
    return Path(state_dir) / "web_sources.db"


def _connect(state_dir: str | Path) -> sqlite3.Connection:
    p = db_path(state_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db(state_dir: str | Path) -> None:
    with _connect(state_dir) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT NOT NULL,
                domain TEXT,
                title TEXT,
                query TEXT,
                fetched_at REAL NOT NULL,
                content_hash TEXT NOT NULL,
                content_text TEXT NOT NULL,
                content_len INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'ok'
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sources_url ON sources(url)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sources_hash ON sources(content_hash)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sources_fetched ON sources(fetched_at DESC)")
        try:
            conn.execute(
                "CREATE VIRTUAL TABLE IF NOT EXISTS sources_fts USING fts5(url, title, query, content_text, content='sources', content_rowid='id')"
            )
        except Exception:
            pass
        conn.commit()


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()[:16]


def upsert_source(state_dir: str | Path, *, url: str, title: str = "", query: str = "", content_text: str = "", status: str = "ok") -> dict:
    init_db(state_dir)
    content_text = str(content_text or "")
    h = _hash(content_text)
    domain = urlparse(url).netloc.lower()
    now = time.time()
    with _connect(state_dir) as conn:
        row = conn.execute("SELECT id FROM sources WHERE url=? AND content_hash=?", (url, h)).fetchone()
        if row:
            return {"ok": True, "id": int(row["id"]), "dedup": True, "url": url, "hash": h}
        cur = conn.execute(
            """INSERT INTO sources(url,domain,title,query,fetched_at,content_hash,content_text,content_len,status)
               VALUES(?,?,?,?,?,?,?,?,?)""",
            (url, domain, title[:300], query[:500], now, h, content_text, len(content_text), status),
        )
        sid = int(cur.lastrowid)
        try:
            conn.execute("INSERT INTO sources_fts(rowid,url,title,query,content_text) VALUES(?,?,?,?,?)",
                         (sid, url, title[:300], query[:500], content_text))
        except Exception:
            pass
        conn.commit()
        return {"ok": True, "id": sid, "dedup": False, "url": url, "hash": h, "fetched_at": now}


def list_sources(state_dir: str | Path, limit: int = 20) -> list[dict]:
    init_db(state_dir)
    with _connect(state_dir) as conn:
        rows = conn.execute(
            "SELECT id,url,domain,title,query,fetched_at,content_hash,content_len,status FROM sources ORDER BY fetched_at DESC LIMIT ?",
            (max(1, min(int(limit or 20), 100)),),
        ).fetchall()
    return [dict(r) for r in rows]


def search_sources(state_dir: str | Path, query: str, limit: int = 5) -> list[dict]:
    init_db(state_dir)
    q = str(query or "").strip()
    if not q:
        return []
    with _connect(state_dir) as conn:
        rows = None
        try:
            rows = conn.execute(
                """SELECT s.id,s.url,s.title,s.query,s.fetched_at,s.content_hash,s.content_len,
                          snippet(sources_fts, 3, '[', ']', '...', 20) AS snippet
                   FROM sources_fts
                   JOIN sources s ON s.id = sources_fts.rowid
                   WHERE sources_fts MATCH ?
                   ORDER BY rank LIMIT ?""",
                (q, max(1, min(int(limit or 5), 20))),
            ).fetchall()
        except Exception:
            like = f"%{q}%"
            rows = conn.execute(
                """SELECT id,url,title,query,fetched_at,content_hash,content_len,
                          substr(content_text,1,240) AS snippet
                   FROM sources WHERE content_text LIKE ? OR title LIKE ? OR url LIKE ?
                   ORDER BY fetched_at DESC LIMIT ?""",
                (like, like, like, max(1, min(int(limit or 5), 20))),
            ).fetchall()
    return [dict(r) for r in rows]


def get_source(state_dir: str | Path, source_id: int) -> dict | None:
    init_db(state_dir)
    with _connect(state_dir) as conn:
        row = conn.execute("SELECT * FROM sources WHERE id=?", (int(source_id),)).fetchone()
    return dict(row) if row else None
