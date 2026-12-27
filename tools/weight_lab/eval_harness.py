#!/usr/bin/env python3
"""Valutazione standalone dei 6 problemi di weight_space_harness via Ollama.

Usa gli stessi prompt/check di `CORE/weight_space_harness.py` e salva output
completi e metadati in JSON per il confronto before/after.
"""

import argparse
import json
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE import weight_lab as wl  # noqa: E402
from CORE.constants import OLLAMA_HOST  # noqa: E402
from CORE.weight_space_harness import PROBLEMS, repetition_metrics  # noqa: E402


def number_after_label(text: str, label: str):
    matches = re.findall(
        rf"{re.escape(label)}\s*[:=]\s*\**\s*(-?\d+(?:\.\d+)?)", text or "")
    if not matches:
        return None
    val = float(matches[-1])
    return int(val) if val.is_integer() else val


def last_number(text: str):
    nums = re.findall(r"-?\d+(?:\.\d+)?", text or "")
    if not nums:
        return None
    val = float(nums[-1])
    return int(val) if val.is_integer() else val


def expected_number(text: str, expected: int) -> bool:
    val = number_after_label(text, "RESULT")
    if val is not None:
        return val == expected
    return last_number(text) == expected


def expected_word(text: str, expected: str) -> bool:
    matches = re.findall(r"RESULT\s*[:=]\s*(.+)", text or "")
    if matches:
        val = matches[-1].strip().strip("`'\"").strip()
        return val.lower() == expected
    return bool(re.search(rf"\b{re.escape(expected)}\b", (text or "").lower()))


def ollama_generate(model: str, prompt: str, host: str = OLLAMA_HOST,
                    num_predict: int = 512, timeout: int = 180):
    """Chiama /api/generate e ritorna (response, meta)."""
    payload = json.dumps({
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": 0.1,
            "num_predict": num_predict,
            "num_ctx": 3072,
            "repeat_penalty": 1.1,
        },
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{host}/api/generate", data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    meta = {k: data.get(k) for k in
            ("model", "done_reason", "eval_count", "total_duration")}
    return data.get("response", ""), meta


def _generation(generate_fn, model, prompt, host, num_predict):
    if generate_fn is None:
        return ollama_generate(model, prompt, host=host,
                               num_predict=num_predict)
    result = generate_fn(prompt)
    if isinstance(result, tuple):
        return result[0], (result[1] if len(result) > 1 else {})
    return result, {}


def run_harness(model: str, host: str = OLLAMA_HOST,
                generate_fn=None, progress_cb=None,
                num_predict: int = 512) -> dict:
    """Esegue i 6 problemi e ritorna il report (senza scrivere su disco)."""
    t0 = time.time()
    rows = []
    for problem in PROBLEMS:
        if progress_cb:
            progress_cb(problem["id"])
        try:
            out, meta = _generation(
                generate_fn, model, problem["prompt"], host, num_predict)
            metrics = repetition_metrics(out)
            passed = bool(problem["check"](out))
            err = ""
        except Exception as exc:  # rete/ollama non disponibili
            out, meta = "", {}
            metrics = repetition_metrics("")
            passed, err = False, str(exc)[:200]
        rows.append({
            "id": problem["id"],
            "title": problem["title"],
            "passed": passed,
            "hint": problem["hint"],
            "loop": metrics,
            "meta": meta,
            "output": out,
            "error": err,
        })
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


def safe_model_name(model: str) -> str:
    return model.replace("/", "_").replace(":", "_")


def report_path(out_dir: Path, prefix: str, model: str, tag: str) -> Path:
    suffix = f"_{tag}" if tag else ""
    return Path(out_dir) / f"{prefix}_{safe_model_name(model)}{suffix}.json"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", required=True)
    ap.add_argument("--tag", default="")
    ap.add_argument("--host", default=OLLAMA_HOST)
    ap.add_argument("--num-predict", type=int, default=512)
    ap.add_argument("--workspace", default=None)
    ap.add_argument("--out-dir", default=None,
                    help="cartella risultati (default: <workspace>/results)")
    args = ap.parse_args(argv)
    paths = wl.lab_paths(args.workspace)
    out_dir = Path(args.out_dir) if args.out_dir else paths["results"]
    out_dir.mkdir(parents=True, exist_ok=True)

    def _progress(problem_id):
        print(f"[{args.model}] {problem_id} ...", flush=True)

    report = run_harness(
        args.model, host=args.host, progress_cb=_progress,
        num_predict=args.num_predict,
    )
    report["tag"] = args.tag
    for row in report["results"]:
        mark = "PASS" if row["passed"] else "FAIL"
        loop = row["loop"]["loops_like"]
        print(f"  -> {mark} loop={loop} chars={len(row['output'])}", flush=True)
    out_path = report_path(out_dir, "eval", args.model, args.tag)
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False),
                        encoding="utf-8")
    print(f"SCORE {report['passed']}/{report['total']}  "
          f"loops={report['loops_detected']}  saved={out_path}")
    return 0


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
