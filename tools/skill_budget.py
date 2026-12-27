#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Audit del budget delle skill operative (SKILLS/ e .opencode/skill).

Zero LLM: misura il corpo che viene davvero iniettato nel prompt.
Copre entrambi i root con i cap reali:
- worker: ``SKILLS/*.md`` (frontmatter escluso), cap
  ``CORE.skills.MAX_SKILL_BODY_CHARS`` (1500).
- chat/opencode: ``.opencode/skill/*/SKILL.md`` (frontmatter escluso), cap
  ``CORE.chat_context.MAX_SKILL_CHARS`` (2500); il totale di contesto è
  limitato da ``CORE.chat_context.MAX_TOTAL_CHARS`` (12000).

Una skill sopra il cap viene troncata: il gate deve restare rosso finché
l'overflow non viene risolto (nessun troncamento silenzioso non rilevato).

Uso:
    .venv/bin/python tools/skill_budget.py
    .venv/bin/python tools/skill_budget.py --check
    .venv/bin/python tools/skill_budget.py --over --json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE import skills as skills_module  # noqa: E402
from CORE import chat_context  # noqa: E402

OPENCODE_SKILLS_DIR = ROOT / ".opencode" / "skill"


def worker_rows() -> list[dict]:
    """Righe per le skill worker (SKILLS/*.md), cap reale 1500."""
    skills_module._reload()
    cap = skills_module.MAX_SKILL_BODY_CHARS
    rows = []
    for skill in skills_module.list_skills():
        chars = len(skill.get("body", ""))
        rows.append({
            "id": skill["id"],
            "file": skill["file"],
            "root": "worker",
            "chars": chars,
            "cap": cap,
            "over": max(0, chars - cap),
            "truncated": chars > cap,
        })
    return sorted(rows, key=lambda row: (-row["chars"], row["id"]))


def opencode_rows() -> list[dict]:
    """Righe per le skill chat/opencode (.opencode/skill/*/SKILL.md), cap 2500."""
    cap = chat_context.MAX_SKILL_CHARS
    rows = []
    if not OPENCODE_SKILLS_DIR.is_dir():
        return rows
    for path in sorted(OPENCODE_SKILLS_DIR.glob("*/SKILL.md")):
        try:
            text = path.read_text(encoding="utf-8")
        except Exception:
            continue
        _meta, body = chat_context._parse_frontmatter(text)
        body = body.strip()
        chars = len(body)
        rows.append({
            "id": path.parent.name,
            "file": str(path.relative_to(ROOT)),
            "root": "opencode",
            "chars": chars,
            "cap": cap,
            "over": max(0, chars - cap),
            "truncated": chars > cap,
        })
    return sorted(rows, key=lambda row: (-row["chars"], row["id"]))


def budget_rows() -> list[dict]:
    """Tutte le righe (worker + opencode) con i rispettivi cap reali."""
    return worker_rows() + opencode_rows()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Misura il corpo delle skill rispetto al cap reale del prompt.")
    parser.add_argument("--check", action="store_true",
                        help="exit 1 se almeno una skill supera il cap reale")
    parser.add_argument("--json", action="store_true",
                        help="output JSON")
    parser.add_argument("--over", action="store_true",
                        help="mostra solo le skill sopra il cap")
    args = parser.parse_args(argv)

    worker = worker_rows()
    opencode = opencode_rows()
    rows = worker + opencode
    over = [row for row in rows if row["truncated"]]
    shown = over if args.over else rows

    if args.json:
        print(json.dumps({
            "worker_cap": skills_module.MAX_SKILL_BODY_CHARS,
            "opencode_cap": chat_context.MAX_SKILL_CHARS,
            "opencode_total_cap": chat_context.MAX_TOTAL_CHARS,
            "total": len(rows),
            "worker_total": len(worker),
            "opencode_total": len(opencode),
            "over_cap": len(over),
            "skills": shown,
        }, indent=2, ensure_ascii=False))
    else:
        print(
            f"worker_cap={skills_module.MAX_SKILL_BODY_CHARS} "
            f"({len(worker)} skill, "
            f"{sum(1 for r in worker if r['truncated'])} sopra il cap)")
        print(
            f"opencode_cap={chat_context.MAX_SKILL_CHARS} "
            f"total_cap={chat_context.MAX_TOTAL_CHARS} "
            f"({len(opencode)} skill, "
            f"{sum(1 for r in opencode if r['truncated'])} sopra il cap)")
        for row in shown:
            flag = "OVER" if row["truncated"] else "ok"
            extra = f" +{row['over']}" if row["over"] else ""
            print(f"{row['chars']:5} {flag:4}{extra:>7}  "
                  f"[{row['root']:8}] {row['id']:26} ({row['file']})")
        if not shown and args.over:
            print("Nessuna skill sopra il cap.")

    if args.check and over:
        return 1
    return 0


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
