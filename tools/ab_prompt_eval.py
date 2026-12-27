#!/usr/bin/env python3
"""A/B harness per prompt/config (B5).

Modalità sicura (offline): confronta due risultati JSON già prodotti da
`tools/run_eval.py --live` e decide promuovi/non promuovere.

Regola: promuovi B solo se delta >= +10% (pass rate) e nessuna regressione grave
(casi che passavano in A e falliscono in B tra quelli stabili, o calo GUI).

Uso:
  .venv/bin/python tools/ab_prompt_eval.py --base a.json --cand b.json
  .venv/bin/python tools/ab_prompt_eval.py --base a.json --cand b.json --json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def load_result(path: Path) -> dict:
    d = json.loads(path.read_text(encoding="utf-8"))
    if d.get("source") != "live":
        raise ValueError(f"{path}: source non live")
    return d


def summarize_run(d: dict) -> dict:
    recs = d.get("records", [])
    passed = [r["case_id"] for r in recs if r.get("passed")]
    failed = [r["case_id"] for r in recs if not r.get("passed")]
    gui = [r for r in recs if r.get("slot_kind") == "widget"]
    return {
        "source_file": None,
        "passed": len(passed),
        "total": len(recs),
        "rate": (len(passed) / len(recs)) if recs else 0.0,
        "passed_cases": passed,
        "failed_cases": failed,
        "gui_passed": sum(1 for r in gui if r.get("passed")),
        "gui_total": len(gui),
        "aborted": d.get("aborted"),
        "model_key": d.get("model_key"),
    }


def compare(base: dict, cand: dict, min_delta: float = 0.10) -> dict:
    a, b = summarize_run(base), summarize_run(cand)
    a_pass = set(a["passed_cases"])
    b_pass = set(b["passed_cases"])
    regressions = sorted(a_pass - b_pass)
    improvements = sorted(b_pass - a_pass)
    delta = b["rate"] - a["rate"]
    gui_regression = b["gui_passed"] < a["gui_passed"]
    grave = bool(regressions) or gui_regression
    promote = (delta >= min_delta) and not grave
    return {
        "base": a,
        "candidate": b,
        "delta_rate": round(delta, 4),
        "delta_pp": round(delta * 100, 2),
        "regressions": regressions,
        "improvements": improvements,
        "gui_regression": gui_regression,
        "promote": promote,
        "reason": (
            f"promuovi: delta {delta*100:+.1f}pp >= {min_delta*100:.0f}pp e nessuna regressione grave"
            if promote else
            ("non promuovere: regressioni gravi " + ",".join(regressions) if regressions else
             "non promuovere: regressione GUI" if gui_regression else
             f"non promuovere: delta {delta*100:+.1f}pp < {min_delta*100:.0f}pp")
        ),
    }


def render_md(comp: dict) -> str:
    a, b = comp["base"], comp["candidate"]
    lines = [
        "# A/B prompt eval (B5)",
        "",
        f"- Base: {a['passed']}/{a['total']} ({a['rate']*100:.1f}%) GUI {a['gui_passed']}/{a['gui_total']}",
        f"- Candidate: {b['passed']}/{b['total']} ({b['rate']*100:.1f}%) GUI {b['gui_passed']}/{b['gui_total']}",
        f"- Delta: {comp['delta_pp']:+.1f} pp",
        f"- Regressioni: {', '.join(comp['regressions']) or '—'}",
        f"- Miglioramenti: {', '.join(comp['improvements']) or '—'}",
        f"- Regressione GUI: {'sì' if comp['gui_regression'] else 'no'}",
        f"- **Verdetto: {'PROMUOVI' if comp['promote'] else 'NON PROMUOVERE'}** ({comp['reason']})",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--cand", required=True)
    ap.add_argument("--min-delta", type=float, default=0.10)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--out")
    args = ap.parse_args()
    comp = compare(load_result(Path(args.base)), load_result(Path(args.cand)), min_delta=args.min_delta)
    md = render_md(comp)
    if args.out:
        Path(args.out).write_text(md, encoding="utf-8")
    if args.json:
        print(json.dumps(comp, ensure_ascii=False, indent=2))
    else:
        print(md)
    return 0


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
