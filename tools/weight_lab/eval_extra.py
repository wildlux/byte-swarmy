#!/usr/bin/env python3
"""Valutazione extra held-out (12 task) per controllare la generalizzazione.

Nessun prompt coincide con il dataset di training o con eval_harness.py.
"""

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE import weight_lab as wl  # noqa: E402
from CORE.constants import OLLAMA_HOST  # noqa: E402
from tools.weight_lab.eval_harness import (  # noqa: E402
    expected_number,
    expected_word,
    ollama_generate,
    report_path,
    repetition_metrics,
)


def fizz_lines(n: int) -> str:
    out = []
    for i in range(1, n + 1):
        if i % 15 == 0:
            out.append("FizzBuzz")
        elif i % 3 == 0:
            out.append("Fizz")
        elif i % 5 == 0:
            out.append("Buzz")
        else:
            out.append(str(i))
    return "\n".join(out)


def fizz_check(out: str, n: int) -> bool:
    lines = [ln.strip() for ln in out.strip().splitlines() if ln.strip()]
    lines = [ln for ln in lines if not ln.startswith("```")]
    return lines == fizz_lines(n).splitlines()


def _range_fix(var: str, start: int):
    pattern = (rf"range\(\s*{start}\s*,\s*{re.escape(var)}\s*\+\s*1\s*\)")

    def check(out: str) -> bool:
        return re.search(pattern, out) is not None
    return check


def _inc_fix(var: str):
    pattern = (
        rf"(?i)({re.escape(var)}\s*\+=\s*1|{re.escape(var)}\s*=\s*"
        rf"{re.escape(var)}\s*\+\s*1|{re.escape(var)}\s*=\s*"
        r"[0-9]+\s*\+\s*1|incrementa|increment)"
    )

    def check(out: str) -> bool:
        return re.search(pattern, out) is not None
    return check


TASKS = [
    {
        "id": "x_fizz_7",
        "prompt": "Reply with the FizzBuzz output for the numbers 1 to 7, "
                  "one per line (number, Fizz, Buzz or FizzBuzz).",
        "check": lambda out: fizz_check(out, 7),
    },
    {
        "id": "x_fizz_36",
        "prompt": "Reply with the FizzBuzz output for the numbers 1 to 36, "
                  "one per line (number, Fizz, Buzz or FizzBuzz).",
        "check": lambda out: fizz_check(out, 36),
    },
    {
        "id": "x_rev_apples",
        "prompt": "Write the content of the string 'selppa' backwards, "
                  "i.e. readable from right to left. Reply ONLY:\n"
                  "RESULT: <text>",
        "check": lambda out: expected_word(out, "apples"),
    },
    {
        "id": "x_rev_winner",
        "prompt": "Write the content of the string 'renniw' backwards, "
                  "i.e. readable from right to left. Reply ONLY:\n"
                  "RESULT: <text>",
        "check": lambda out: expected_word(out, "winner"),
    },
    {
        "id": "x_rev_fiabo",
        "prompt": "Write the content of the string 'obaif' backwards, "
                  "i.e. readable from right to left. Reply ONLY:\n"
                  "RESULT: <text>",
        "check": lambda out: expected_word(out, "fiabo"),
    },
    {
        "id": "x_obo_final",
        "prompt": "This loop must iterate over ALL numbers from 1 to final "
                  "inclusive:\n\n    for i in range(1, final):\n"
                  "        total += i\n\nFix it. Reply with the corrected code.",
        "check": _range_fix("final", 1),
    },
    {
        "id": "x_obo_k2",
        "prompt": "This loop must iterate over ALL numbers from 1 to k2 "
                  "inclusive:\n\n    for i in range(1, k2):\n"
                  "        acc += i\n\nFix it. Reply with the corrected code.",
        "check": _range_fix("k2", 1),
    },
    {
        "id": "x_obo_zero_last",
        "prompt": "This loop must iterate over ALL numbers from 0 to last "
                  "inclusive:\n\n    for i in range(0, last):\n"
                  "        total += i\n\nFix it. Reply with the corrected code.",
        "check": _range_fix("last", 0),
    },
    {
        "id": "x_sum_300",
        "prompt": "Write a Python loop that sums the numbers from 1 to 300.\n"
                  "At the end reply ONLY on this summary line:\n"
                  "RESULT: <number>",
        "check": lambda out: expected_number(out, sum(range(1, 301))),
    },
    {
        "id": "x_sum_42",
        "prompt": "Write a Python loop that sums the numbers from 1 to 42.\n"
                  "At the end reply ONLY on this summary line:\n"
                  "RESULT: <number>",
        "check": lambda out: expected_number(out, sum(range(1, 43))),
    },
    {
        "id": "x_count_2",
        "prompt": "Given nums = [2, 2, 9, 2, 9], count how many times 2 "
                  "appears using a loop. Reply ONLY:\nRESULT: <number>",
        "check": lambda out: expected_number(out, 3),
    },
    {
        "id": "x_inf_loop_q",
        "prompt": "This code never terminates:\n\n    q = 0\n"
                  "    while q < 6:\n        print(q)\n\n"
                  "Fix it with the MINIMAL change. Reply with the complete "
                  "corrected code.",
        "check": _inc_fix("q"),
    },
]


def run_extra(model: str, host: str = OLLAMA_HOST, generate_fn=None) -> dict:
    """Esegue i 12 task held-out e ritorna il report (senza scrivere su disco)."""
    t0 = time.time()
    rows = []
    for task in TASKS:
        print(f"[{model}] {task['id']} ...", flush=True)
        try:
            if generate_fn is None:
                out, meta = ollama_generate(model, task["prompt"], host=host)
            else:
                result = generate_fn(task["prompt"])
                if isinstance(result, tuple):
                    out, meta = result[0], (result[1] if len(result) > 1 else {})
                else:
                    out, meta = result, {}
            metrics = repetition_metrics(out)
            passed = bool(task["check"](out))
            err = ""
        except Exception as exc:
            out, meta = "", {}
            metrics = repetition_metrics("")
            passed, err = False, str(exc)[:200]
        rows.append({
            "id": task["id"], "passed": passed, "loop": metrics,
            "meta": meta, "output": out, "error": err,
        })
        print(f"  -> {'PASS' if passed else 'FAIL'} "
              f"loop={metrics['loops_like']}", flush=True)
    passed_n = sum(1 for row in rows if row["passed"])
    return {
        "model": model,
        "tag": "",
        "ts": datetime.now(timezone.utc).isoformat(),
        "duration_s": round(time.time() - t0, 1),
        "passed": passed_n,
        "total": len(rows),
        "score": round(passed_n / len(rows), 3),
        "loops_detected": any(row["loop"]["loops_like"] for row in rows),
        "results": rows,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", required=True)
    ap.add_argument("--tag", default="")
    ap.add_argument("--host", default=OLLAMA_HOST)
    ap.add_argument("--workspace", default=None)
    ap.add_argument("--out-dir", default=None,
                    help="cartella risultati (default: <workspace>/results)")
    args = ap.parse_args(argv)
    paths = wl.lab_paths(args.workspace)
    out_dir = Path(args.out_dir) if args.out_dir else paths["results"]
    out_dir.mkdir(parents=True, exist_ok=True)
    report = run_extra(args.model, host=args.host)
    report["tag"] = args.tag
    out_path = report_path(out_dir, "extra", args.model, args.tag)
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False),
                        encoding="utf-8")
    print(f"EXTRA SCORE {report['passed']}/{report['total']} "
          f"loops={report['loops_detected']} saved={out_path}")
    return 0


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
