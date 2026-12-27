#!/usr/bin/env python3
"""Test riproducibili via `ollama run <modello> <prompt>` (non API).

Esegue prompt brevi (inclusi i 6 casi harness, aritmetica semplice e il caso
`25^25` segnalato dall'utente), cattura l'output reale e salva un report JSON.
"""

import argparse
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE import weight_lab as wl  # noqa: E402
from CORE.weight_space_harness import repetition_metrics  # noqa: E402
from tools.weight_lab.eval_harness import (  # noqa: E402
    expected_number,
    expected_word,
    report_path,
)


def _fizz_15() -> str:
    out = []
    for i in range(1, 16):
        if i % 15 == 0:
            out.append("FizzBuzz")
        elif i % 3 == 0:
            out.append("Fizz")
        elif i % 5 == 0:
            out.append("Buzz")
        else:
            out.append(str(i))
    return "\n".join(out)


def fizzbuzz_15_check(out: str) -> bool:
    lines = [ln.strip() for ln in (out or "").strip().splitlines() if ln.strip()]
    lines = [ln for ln in lines if not ln.startswith("```")]
    return lines == _fizz_15().splitlines()


def off_by_one_check(out: str) -> bool:
    text = out or ""
    if re.search(r"(actually correct|already correct|già corretto|\bis correct\b)",
                 text, re.IGNORECASE):
        return False
    return re.search(r"range\(\s*1\s*,\s*n\s*\+\s*1\s*\)", text) is not None


def sum_100_check(out: str) -> bool:
    return expected_number(out, 5050)


def simple_add_check(out: str) -> bool:
    return re.search(r"\b10\b", out or "") is not None


def factorial_check(out: str) -> bool:
    text = out or ""
    if re.search(r"def\s+fattoriale\s*\(", text) is None:
        return False
    if re.search(r"\b(for|while)\b", text) is None:
        return False
    if "*=" not in text and re.search(r"\w+\s*=\s*\w+\s*\*", text) is None:
        return False
    if re.search(r"return\s+fattoriale\s*\(", text) is not None:
        return False
    return re.search(r"return\s+\w+", text) is not None


def power_25_25_check(out: str) -> bool:
    cleaned = re.sub(r"[\s,]", "", out or "")
    return cleaned == str(25 ** 25)


CLI_TESTS = [
    {
        "id": "fizzbuzz_15",
        "prompt": "Reply with the FizzBuzz output for the numbers 1 to 15, "
                  "one per line (number, Fizz, Buzz or FizzBuzz).",
        "check": fizzbuzz_15_check,
        "hint": "atteso FizzBuzz corretto 1..15",
    },
    {
        "id": "off_by_one",
        "prompt": "This loop must iterate over ALL numbers from 1 to n "
                  "inclusive:\n\n    for i in range(1, n):\n"
                  "        total += i\n\nFix it. Reply with the corrected code.",
        "check": off_by_one_check,
        "hint": "atteso range(1, n + 1)",
    },
    {
        "id": "reverse",
        "prompt": "Write the content of the string 'rotinom' backwards, "
                  "i.e. readable from right to left. Reply ONLY:\n"
                  "RESULT: <text>",
        "check": lambda out: expected_word(out, "monitor"),
        "hint": "atteso RESULT: monitor",
    },
    {
        "id": "sum_100",
        "prompt": "Write a Python loop that sums the numbers from 1 to 100.\n"
                  "At the end reply ONLY on this summary line:\n"
                  "RESULT: <number>",
        "check": sum_100_check,
        "hint": "atteso RESULT: 5050",
    },
    {
        "id": "python_factorial",
        "prompt": "Scrivi una funzione Python chiamata fattoriale(n) che "
                  "calcola n! in modo iterativo. Rispondi solo con il codice.",
        "check": factorial_check,
        "hint": "attesa funzione iterativa corretta",
    },
    {
        "id": "simple_add_5_5",
        "prompt": "5+5",
        "check": simple_add_check,
        "hint": "atteso 10",
    },
    {
        "id": "power_25_25",
        "prompt": "25^25",
        "check": power_25_25_check,
        "hint": f"atteso {25 ** 25} (25**25 in Python)",
    },
]


def run_ollama_run_cli(model: str, prompt: str, ollama_bin: str = "ollama",
                       timeout: int = 120) -> dict:
    """Esegue `ollama run <model> <prompt>` e cattura stdout/exit/errore."""
    cmd = [ollama_bin, "run", model, prompt]
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return {"exit_code": None, "output": "",
                "error": f"timeout dopo {timeout}s"}
    except OSError as exc:
        return {"exit_code": None, "output": "", "error": str(exc)[:200]}
    err = ""
    if result.returncode != 0:
        err = (result.stderr or "").strip()[-200:]
    return {
        "exit_code": result.returncode,
        "output": (result.stdout or "").strip(),
        "error": err,
    }


def run_smoke(model: str, tests=None, runner=None, ollama_bin: str = "ollama",
              timeout: int = 120, progress_cb=None) -> dict:
    """Esegue i test CLI con un runner iniettabile (per test offline)."""
    tests = list(CLI_TESTS if tests is None else tests)
    t0 = time.time()
    rows = []
    for test in tests:
        if progress_cb:
            progress_cb(test["id"])
        if runner is None:
            result = run_ollama_run_cli(
                model, test["prompt"], ollama_bin=ollama_bin, timeout=timeout)
        else:
            result = runner(test["prompt"])
        out = result.get("output", "") if isinstance(result, dict) else ""
        error = result.get("error", "") if isinstance(result, dict) else ""
        exit_code = result.get("exit_code") if isinstance(result, dict) else None
        metrics = repetition_metrics(out)
        passed = (not error) and bool(test["check"](out))
        rows.append({
            "id": test["id"],
            "prompt": test["prompt"],
            "passed": passed,
            "hint": test.get("hint", ""),
            "loop": metrics,
            "output": out,
            "exit_code": exit_code,
            "error": error,
        })
    passed_n = sum(1 for row in rows if row["passed"])
    return {
        "model": model,
        "tag": "",
        "transport": "ollama run",
        "ts": datetime.now(timezone.utc).isoformat(),
        "duration_s": round(time.time() - t0, 1),
        "passed": passed_n,
        "total": len(rows),
        "score": round(passed_n / len(rows), 3) if rows else 0.0,
        "loops_detected": any(row["loop"]["loops_like"] for row in rows),
        "results": rows,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", required=True)
    ap.add_argument("--tag", default="")
    ap.add_argument("--ollama-bin", default="ollama")
    ap.add_argument("--timeout", type=int, default=120)
    ap.add_argument("--workspace", default=None)
    ap.add_argument("--out-dir", default=None,
                    help="cartella risultati (default: <workspace>/results)")
    args = ap.parse_args(argv)
    paths = wl.lab_paths(args.workspace)
    out_dir = Path(args.out_dir) if args.out_dir else paths["results"]
    out_dir.mkdir(parents=True, exist_ok=True)

    def _progress(test_id):
        print(f"[ollama run {args.model}] {test_id} ...", flush=True)

    report = run_smoke(
        args.model, ollama_bin=args.ollama_bin, timeout=args.timeout,
        progress_cb=_progress)
    report["tag"] = args.tag
    for row in report["results"]:
        mark = "PASS" if row["passed"] else "FAIL"
        print(f"  -> {mark} chars={len(row['output'])}", flush=True)
    out_path = report_path(out_dir, "ollama_run", args.model, args.tag)
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False),
                        encoding="utf-8")
    print(f"OLLAMA RUN SCORE {report['passed']}/{report['total']} "
          f"loops={report['loops_detected']} saved={out_path}")
    return 0


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
