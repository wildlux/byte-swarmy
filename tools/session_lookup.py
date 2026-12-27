#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Risolvi un nome modello/agente in un sessionID OpenCode (sola lettura).

Non invia nulla: recupera solo le sessioni da ``opencode.db`` e restituisce
il match migliore. L'invio avviene con ``tools.opencode.session.prompt``.

Uso:
    .venv/bin/python tools/session_lookup.py Iceman
    .venv/bin/python tools/session_lookup.py --json Nemotron
    .venv/bin/python tools/session_lookup.py --db /path/opencode.db --dir . Iceman
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
import unicodedata
from pathlib import Path

DEFAULT_DB = Path.home() / ".local" / "share" / "opencode" / "opencode.db"
SESSION_COLUMNS = "id, title, directory, agent, model, time_updated"


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def _model_parts(raw) -> tuple[str, str]:
    """Estrae (model_id, provider) da JSON o stringa."""
    if isinstance(raw, dict):
        return str(raw.get("id", "")), str(raw.get("providerID", ""))
    text = str(raw or "")
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return str(data.get("id", "")), str(data.get("providerID", ""))
    except (TypeError, ValueError):
        pass
    return text, ""


def _score(row: sqlite3.Row | dict, query: str, cwd: Path) -> int:
    q = _normalize(query)
    if not q:
        return 0
    sid = str(row["id"] or "")
    if q == sid.lower() or query.strip() == sid:
        return 1000
    model_id, provider = _model_parts(row["model"])
    model_norm = _normalize(model_id)
    provider_norm = _normalize(provider)
    title_norm = _normalize(row["title"])
    agent_norm = _normalize(row["agent"])
    score = 0
    q_tokens = q.split()
    if q == model_norm:
        score += 200
    elif q in model_norm:
        score += 150
    elif any(q in part for part in model_norm.split() if part):
        score += 120
    elif q in provider_norm:
        score += 80
    if q in title_norm:
        score += 100
    if q in agent_norm:
        score += 40
    if score and q_tokens and all(tok in f"{model_norm} {title_norm} {agent_norm} {provider_norm}" for tok in q_tokens):
        score += 10
    if score > 0:
        try:
            row_dir = Path(str(row["directory"] or "")).resolve()
            if row_dir == cwd.resolve():
                score += 50
        except (OSError, RuntimeError, ValueError):
            pass
    return score


def find_sessions(db_path: str | Path = DEFAULT_DB, query: str = "",
                  directory: str | Path | None = None,
                  limit: int = 5) -> list[dict]:
    """Ritorna le sessioni che matchano ``query``, ordinate per rilevanza.

    Ordine: punteggio match decrescente, poi ``time_updated`` decrescente.
    """
    path = Path(db_path).expanduser()
    if not path.is_file() or not _normalize(query):
        return []
    cwd = Path(directory).expanduser().resolve() if directory else Path.cwd()
    uri = f"file:{path}?mode=ro"
    try:
        con = sqlite3.connect(uri, uri=True)
    except sqlite3.Error:
        return []
    con.row_factory = sqlite3.Row
    try:
        rows = con.execute(
            f"SELECT {SESSION_COLUMNS} FROM session_v2 "
            "ORDER BY time_updated DESC LIMIT 300"
        ).fetchall()
    except sqlite3.Error:
        return []
    finally:
        con.close()
    hits = []
    for row in rows:
        score = _score(row, query, cwd)
        if score <= 0:
            continue
        model_id, provider = _model_parts(row["model"])
        hits.append({
            "id": row["id"],
            "title": row["title"],
            "directory": row["directory"],
            "agent": row["agent"],
            "model_id": model_id,
            "provider": provider,
            "time_updated": row["time_updated"],
            "score": score,
        })
    hits.sort(key=lambda item: (-item["score"], -int(item["time_updated"] or 0)))
    return hits[:max(1, int(limit))]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("query", help="nome modello/agente o sessionID ses_...")
    ap.add_argument("--db", default=str(DEFAULT_DB), help="path opencode.db")
    ap.add_argument("--dir", default=None, help="directory preferita (default: cwd)")
    ap.add_argument("--limit", type=int, default=5)
    ap.add_argument("--json", action="store_true", help="output JSON")
    args = ap.parse_args(argv)

    hits = find_sessions(args.db, args.query, directory=args.dir, limit=args.limit)
    if args.json:
        print(json.dumps({
            "query": args.query,
            "best": hits[0] if hits else None,
            "candidates": hits,
        }, ensure_ascii=False, indent=2))
    else:
        if not hits:
            print(f"Nessuna sessione trovata per {args.query!r}", file=sys.stderr)
        else:
            for h in hits:
                mark = "*" if h is hits[0] else " "
                print(f"{mark} {h['id']} | {h['model_id']} | {h['title']} | {h['directory']}")
    return 0 if hits else 2


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
