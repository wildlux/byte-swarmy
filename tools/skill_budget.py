#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Audit del budget delle skill operative (SKILLS/*.md).

Zero LLM: carica le skill con CORE.skills e misura il corpo che il Worker
inietta davvero nel prompt (frontmatter escluso, cap MAX_SKILL_BODY_CHARS).
Una skill sopra il cap viene troncata e il modello riceve un template
incompleto: il gate deve restare rosso finché non viene compressa.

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


def budget_rows() -> list[dict]:
    """Una riga per skill: caratteri del corpo, cap e superamento."""
    skills_module._reload()
    cap = skills_module.MAX_SKILL_BODY_CHARS
    rows = []
    for skill in skills_module.list_skills():
        chars = len(skill.get("body", ""))
        rows.append({
            "id": skill["id"],
            "file": skill["file"],
            "chars": chars,
            "cap": cap,
            "over": max(0, chars - cap),
            "truncated": chars > cap,
        })
    return sorted(rows, key=lambda row: (-row["chars"], row["id"]))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Misura il corpo delle skill rispetto al cap del prompt.")
    parser.add_argument("--check", action="store_true",
                        help="exit 1 se almeno una skill supera il cap")
    parser.add_argument("--json", action="store_true",
                        help="output JSON")
    parser.add_argument("--over", action="store_true",
                        help="mostra solo le skill sopra il cap")
    args = parser.parse_args(argv)

    rows = budget_rows()
    over = [row for row in rows if row["truncated"]]
    shown = over if args.over else rows

    if args.json:
        print(json.dumps({
            "cap": skills_module.MAX_SKILL_BODY_CHARS,
            "total": len(rows),
            "over_cap": len(over),
            "skills": shown,
        }, indent=2, ensure_ascii=False))
    else:
        print(f"cap={skills_module.MAX_SKILL_BODY_CHARS} chars "
              f"({len(rows)} skill, {len(over)} sopra il cap)")
        for row in shown:
            flag = "OVER" if row["truncated"] else "ok"
            extra = f" +{row['over']}" if row["over"] else ""
            print(f"{row['chars']:5} {flag:4}{extra:>7}  "
                  f"{row['id']:26} ({row['file']})")
        if not shown and args.over:
            print("Nessuna skill sopra il cap.")

    if args.check and over:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
