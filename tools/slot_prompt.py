#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SLOT-4 — prompt per-slot, senza LLM e senza toccare il motore.

Trasforma un `SlotPlan` (già prodotto da `CORE/slot_planner.py`) in **uno
prompt per chiamata**: ogni prompt contiene solo le refs dello slot corrente,
l'anchor reale del template e regole di output piccolo. I piani rifiutati
non generano prompt: il builder è fail-closed come il planner.

Nessun modello, rete o scrittura di progetto (solo `--out` opzionale).

Uso:
    .venv/bin/python tools/slot_prompt.py --task "finestra con titolo"
    .venv/bin/python tools/slot_prompt.py --task "..." --json
    .venv/bin/python tools/slot_prompt.py --task "..." --out RAG/DOCS/SLOT4_PROMPTS.md

Il benchmark di SLOT-4 (3 task reali con pass@1) resta 🔒 termico: qui si
blocca solo la struttura dei prompt, non si misura alcuna qualità del modello.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.slot_planner import SlotPlan, plan_slots  # noqa: E402

MAX_OUTPUT_LINES = 40


def _refs_block(refs: tuple[str, ...]) -> str:
    if not refs:
        return "- (no extra refs; only the implicit names of the slot kind)"
    return "\n".join(f"- `{ref}`" for ref in refs)


def build_slot_prompt(plan: SlotPlan, index: int) -> str:
    """Uno slot per chiamata: refs e anchor solo dello slot richiesto."""
    if plan.rejected or not plan.ok:
        raise ValueError(f"plan rejected: {plan.reason}")
    if not 0 <= index < len(plan.slots):
        raise ValueError(f"slot index {index} out of range (0..{len(plan.slots)-1})")
    slot = plan.slots[index]
    lines = [
        f"# SLOT {index + 1}/{len(plan.slots)} — {slot.kind}",
        "",
        f"Task: {plan.task}",
        f"Template: `{plan.template}`",
        "",
        "## REFS FOR THIS SLOT ONLY",
        _refs_block(slot.refs),
        "",
        "## INSTRUCTION",
        slot.instruction,
        "",
        "## ANCHOR (do not modify)",
        f"`# SLOT: {slot.marker}`",
        "",
        "## OUTPUT RULES",
        f"- Reply ONLY with the code for this slot ({slot.kind}).",
        f"- At most {MAX_OUTPUT_LINES} lines, no explanation.",
        "- Use ONLY the REFS above and the implicit names of the slot kind.",
        "- Do not rewrite other slots or add undeclared APIs.",
        "- Refs of other slots are not included in this prompt.",
    ]
    return "\n".join(lines) + "\n"


def build_all_prompts(plan: SlotPlan) -> list[str]:
    return [build_slot_prompt(plan, i) for i in range(len(plan.slots))]


def report(plan: SlotPlan) -> dict:
    return {
        "task": plan.task,
        "template": plan.template,
        "rejected": plan.rejected,
        "reason": plan.reason,
        "slot_count": len(plan.slots),
        "prompts": [
            {"index": i, "kind": s.kind, "anchor": s.anchor,
             "refs": list(s.refs), "text": build_slot_prompt(plan, i)}
            for i, s in enumerate(plan.slots)
        ],
    }


def markdown(data: dict) -> str:
    lines = [
        "# SLOT-4 — per-slot prompts",
        "",
        f"Task: {data['task']}",
        f"Template: `{data['template']}` — slot: {data['slot_count']}",
        "",
        "> Deterministic prompt structure. **No model was called**: "
        "the benchmark with 3 real tasks stays 🔒 thermal.",
        "",
    ]
    for item in data["prompts"]:
        lines += [f"## Prompt {item['index'] + 1} — `{item['kind']}`", "",
                  "```text", item["text"].rstrip(), "```", ""]
    return "\n".join(lines)


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--task", required=True, help="task dichiarativo")
    p.add_argument("--json", action="store_true")
    p.add_argument("--out", type=Path, help="scrive i prompt qui")
    args = p.parse_args(argv)

    plan = plan_slots(args.task)
    if not plan.ok:
        print(f"REJECTED: {plan.reason}", file=sys.stderr)
        return 1
    data = report(plan)
    text = json.dumps(data, indent=2, ensure_ascii=False) if args.json \
        else markdown(data)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8")
        print(f"Prompt scritti: {args.out}", file=sys.stderr)
    else:
        print(text)
    return 0


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
