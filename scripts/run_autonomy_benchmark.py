#!/usr/bin/env python3
"""TEST-02: protocollo benchmark autonomia ripetibile (3 run).

Esegue CORE.external_benchmark più volte, salva un JSON aggregato in
state/benchmarks/. Non parte senza --run (sicurezza/termico).

Esempio (smoke, 1 task, modello piccolo):
  .venv/bin/python scripts/run_autonomy_benchmark.py --run --runs 3 --task ext-01 --model worker_coder

Esempio (benchmark completo, termico prudente):
  .venv/bin/python scripts/run_autonomy_benchmark.py --run --runs 3 --thermal-limit 75 --cooldown 60
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "state" / "benchmarks"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", action="store_true", help="Esegue davvero (default: dry-run)")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--config", default="CONFIG/config.toml")
    ap.add_argument("--model", default=None)
    ap.add_argument("--task", default=None, help="Singolo task (es. ext-01)")
    ap.add_argument("--max-retries", type=int, default=3)
    ap.add_argument("--cooldown", type=int, default=30)
    ap.add_argument("--thermal-limit", type=float, default=75.0)
    ap.add_argument("--resume-offset", type=float, default=14.0)
    ap.add_argument("--num-thread", type=int, default=0)
    args = ap.parse_args()

    runs = max(1, min(args.runs, 10))
    cmd = [
        sys.executable, "-m", "CORE.external_benchmark", "--run",
        "--config", args.config,
        "--max-retries", str(args.max_retries),
        "--cooldown", str(args.cooldown),
        "--thermal-limit", str(args.thermal_limit),
        "--resume-offset", str(args.resume_offset),
        "--num-thread", str(args.num_thread),
    ]
    if args.model:
        cmd += ["--model", args.model]
    if args.task:
        cmd += ["--task", args.task]

    print("TEST-02 autonomy benchmark protocol")
    print(f"runs={runs} thermal_limit={args.thermal_limit} cooldown={args.cooldown}")
    print("cmd=", " ".join(cmd))
    if not args.run:
        print("DRY-RUN: aggiungi --run per eseguire. Nessun carico avviato.")
        return 0

    OUT.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    summary = {
        "protocol": "TEST-02",
        "timestamp": stamp,
        "runs_requested": runs,
        "command": cmd,
        "results": [],
    }

    for i in range(1, runs + 1):
        print(f"\n=== RUN {i}/{runs} ===")
        t0 = time.time()
        proc = subprocess.run(cmd, cwd=str(ROOT), text=True)
        dur = round(time.time() - t0, 2)
        entry = {"run": i, "exit_code": proc.returncode, "duration_s": dur}
        summary["results"].append(entry)
        print(f"run={i} exit={proc.returncode} duration_s={dur}")
        if i < runs:
            pause = max(10, args.cooldown)
            print(f"cooldown tra run: {pause}s")
            time.sleep(pause)

    # Raccogli gli ultimi file report per riferimento.
    reports = sorted(OUT.glob("*.json"))[-runs:]
    summary["report_files"] = [str(p.relative_to(ROOT)) for p in reports]
    out = OUT / f"autonomy_protocol_{stamp}.json"
    out.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved: {out}")
    return 0 if all(r["exit_code"] == 0 for r in summary["results"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
