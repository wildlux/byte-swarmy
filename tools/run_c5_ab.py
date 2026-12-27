#!/usr/bin/env python3
"""C5 A/B reale: planner ON vs OFF su task orchestrati.

Esegue lo stesso set due volte:
- A/ON: generic_planner.decompose() se abilitabile, poi esecuzione worker dei subtask
- B/OFF: nessuna decomposizione, task diretto al worker

Misura pass/fail per marker, tempo, n_subtasks, errori. Nessun claim senza output.
Uso:
  .venv/bin/python tools/run_c5_ab.py --mode on  --out data/state/c5_on.json
  .venv/bin/python tools/run_c5_ab.py --mode off --out data/state/c5_off.json
  .venv/bin/python tools/ab_planner_eval.py --base data/state/c5_off.json --cand data/state/c5_on.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.orchestrator import load_config, setup_logger  # noqa: E402
from CORE.ollama_client import ModelClient  # noqa: E402
from CORE.tools import ToolSet  # noqa: E402
from CORE.worker import Worker  # noqa: E402
from CORE.generic_planner import GenericTaskPlanner  # noqa: E402
from CORE.memory import AgentMemory  # noqa: E402
from tools.run_eval import require_gate, prepare_case_workspace, sample_thermal, MAX_TEMP_C  # noqa: E402


def _utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _marker_found(workspace: Path, marker: str) -> bool:
    for p in workspace.rglob("*.py"):
        try:
            if marker in p.read_text(encoding="utf-8", errors="ignore"):
                return True
        except Exception:
            pass
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["on", "off"], required=True)
    ap.add_argument("--cases", default="evals/c5_tasks.json")
    ap.add_argument("--model-key", default="worker_coder")
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    cases = json.loads(Path(args.cases).read_text(encoding="utf-8"))
    if args.limit and args.limit > 0:
        cases = cases[:args.limit]

    require_gate()  # preflight
    config = load_config("CONFIG/config.toml")
    cfg = json.loads(json.dumps(config))
    cfg.setdefault("planner", {})
    cfg["planner"]["enabled"] = (args.mode == "on")
    logger = setup_logger(cfg)
    models = ModelClient(cfg, logger)
    planner = GenericTaskPlanner(cfg, models, logger)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    records = []
    aborted = False
    abort_reason = None
    started = _utc()
    for case in cases:
        # cooldown/wait gate (come run_eval): aspetta che rientri
        gate_ok = False
        for _ in range(90):
            thermal = sample_thermal()
            if thermal["temp_c"] <= MAX_TEMP_C and thermal.get("temp_max_c", thermal["temp_c"]) <= MAX_TEMP_C:
                gate_ok = True
                break
            time.sleep(10)
        if not gate_ok:
            aborted = True
            abort_reason = f"temp gate timeout {thermal}"
            break
        ws = prepare_case_workspace(f"c5_{args.mode}_{case['id']}")
        # isolate tool root per case workspace
        case_cfg = json.loads(json.dumps(cfg))
        case_cfg.setdefault("paths", {})["project_root"] = str(ws)
        tools = ToolSet(case_cfg, logger)
        memory = AgentMemory(agent_id=f"c5-{args.mode}-{case['id']}",
                             state_dir=Path(case_cfg.get("paths", {}).get("state_dir", "data/state")),
                             model_client=models, logger=logger)
        task = {"id": case["id"], "title": case["title"], "description": case["description"]}
        subtasks = [task]
        n_subtasks = 1
        if args.mode == "on" and planner.is_enabled():
            try:
                subs = planner.decompose(task)
                if subs:
                    subtasks = subs
                    n_subtasks = len(subs)
            except Exception:
                subtasks = [task]
                n_subtasks = 1
        t0 = time.time()
        err = None
        try:
            for i, st in enumerate(subtasks, 1):
                wk = Worker(f"c5-{args.mode}-{case['id']}-{i}", args.model_key, tools, memory, models, logger)
                wk.execute(st)
        except Exception as e:
            err = str(e)
        elapsed = round(time.time() - t0, 3)
        passed = _marker_found(ws, case["expected_marker"])
        records.append({
            "case_id": case["id"],
            "slot_kind": "function",
            "passed": passed,
            "marker": case["expected_marker"],
            "marker_found": passed,
            "attempts": 1,
            "error": err,
            "elapsed_s": elapsed,
            "n_subtasks": n_subtasks,
            "mode": args.mode,
        })
        print(f"{case['id']} {'PASS' if passed else 'FAIL'} subtasks={n_subtasks} {elapsed}s")
    data = {
        "source": "live",
        "model_key": args.model_key,
        "mode": args.mode,
        "started_at": started,
        "finished_at": _utc(),
        "thermal": sample_thermal(),
        "records": records,
        "excluded_cases": [],
        "aborted": aborted,
        "abort_reason": abort_reason,
    }
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"saved {out}")
    return 3 if aborted else 0


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
