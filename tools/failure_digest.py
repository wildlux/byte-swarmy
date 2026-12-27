#!/usr/bin/env python3
"""Digest offline dei fallimenti da memory_event_store.db.

Nessun LLM, nessuna rete. Estrae pattern utili per diagnosi:
- undefined name / unresolved identifier
- circuit breaker / write first
- test_report loop
- fallback_done
- repeated_tool_failure

Uso:
  .venv/bin/python tools/failure_digest.py --agent-id eval-eval-api-02
  .venv/bin/python tools/failure_digest.py --db data/state/memory_event_store.db --limit 200 --json
"""
from __future__ import annotations

import argparse
import json
import sqlite3
PATTERNS = {
    "unresolved_identifier": ("identificatori non risolti", "unresolved identifier", "undefined name", "nome non definito", "nomi non definiti"),
    "circuit_breaker": ("circuit breaker",),
    "write_first": ("write first",),
    "test_report_loop": ("test_report",),
    "fallback_done": ("fallback_done",),
    "import_check": ("import-check", "import check"),
    "repeated_tool_failure": ("repeated_tool_failure", "failed 3 times"),
}


def digest_rows(rows: list[tuple]) -> dict:
    counts = {k: 0 for k in PATTERNS}
    examples: dict[str, list[str]] = {k: [] for k in PATTERNS}
    type_counts: dict[str, int] = {}
    for ts, etype, content in rows:
        type_counts[etype] = type_counts.get(etype, 0) + 1
        hay = f"{etype}\n{content or ''}".lower()
        for name, needles in PATTERNS.items():
            if any(n.lower() in hay for n in needles):
                counts[name] += 1
                if len(examples[name]) < 3:
                    examples[name].append((content or "")[:220])
    return {
        "total_events": len(rows),
        "type_counts": dict(sorted(type_counts.items(), key=lambda kv: -kv[1])),
        "pattern_counts": counts,
        "examples": {k: v for k, v in examples.items() if v},
    }


def render_md(data: dict, *, agent_id: str | None = None) -> str:
    lines = ["# Failure digest (offline)", ""]
    if agent_id:
        lines.append(f"- agent_id: `{agent_id}`")
    lines.append(f"- eventi: {data['total_events']}")
    lines += ["", "## Pattern", "", "| Pattern | Count |", "|---|---:|"]
    for k, v in data["pattern_counts"].items():
        lines.append(f"| {k} | {v} |")
    lines += ["", "## Tipi evento", ""]
    for k, v in data["type_counts"].items():
        lines.append(f"- {k}: {v}")
    if data["examples"]:
        lines += ["", "## Esempi", ""]
        for k, exs in data["examples"].items():
            lines.append(f"### {k}")
            for ex in exs:
                lines.append(f"- {ex}")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="data/state/memory_event_store.db")
    ap.add_argument("--agent-id")
    ap.add_argument("--limit", type=int, default=200)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    con = sqlite3.connect(args.db)
    if args.agent_id:
        rows = con.execute(
            "SELECT datetime(ts,'unixepoch','localtime'), type, content FROM events WHERE agent_id=? ORDER BY id DESC LIMIT ?",
            (args.agent_id, args.limit),
        ).fetchall()
    else:
        rows = con.execute(
            "SELECT datetime(ts,'unixepoch','localtime'), type, content FROM events ORDER BY id DESC LIMIT ?",
            (args.limit,),
        ).fetchall()
    data = digest_rows(list(reversed(rows)))
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(render_md(data, agent_id=args.agent_id))
    return 0


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
