#!/usr/bin/env python3
"""A/B harness per planner on/off (C5).

Stessa logica di ab_prompt_eval: confronta due risultati live JSON
(es. baseline planner-on vs candidate planner-off) e decide se promuovere.
Nessun run, nessun LLM.

Uso:
  .venv/bin/python tools/ab_planner_eval.py --base planner_on.json --cand planner_off.json
"""
from __future__ import annotations

from tools.ab_prompt_eval import main

if __name__ == "__main__":
    raise SystemExit(main())
