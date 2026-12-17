#!/usr/bin/env python3
"""Report offline da serie full_d2_* (nessun LLM, nessun run).

Legge verdict.json + run*.json e produce:
- tabella per serie (D2/D4, run, GUI, violazioni, temp)
- tabella per caso aggregata (pass, rate, Wilson 95%, tempi)
- frontiera Pareto semplice (pass_rate desc, mean_elapsed asc)

Uso:
  .venv/bin/python tools/bench_report.py data/state/full_d2_* --json
  .venv/bin/python tools/bench_report.py --glob 'data/state/full_d2_20261217*'
"""
from __future__ import annotations

import argparse
import glob as _glob
import json
import math
from pathlib import Path


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float, float]:
    if n == 0:
        return (0.0, 0.0, 0.0)
    ph = k / n
    den = 1 + z * z / n
    cen = (ph + z * z / (2 * n)) / den
    half = z * math.sqrt((ph * (1 - ph) + z * z / (4 * n)) / n) / den
    return ph, max(0.0, cen - half), min(1.0, cen + half)


def load_series(series_dir: Path) -> dict | None:
    vp = series_dir / "verdict.json"
    if not vp.exists():
        return None
    v = json.loads(vp.read_text(encoding="utf-8"))
    runs = []
    for i, r in enumerate(v.get("runs", []), 1):
        rp = series_dir / f"run{i}.json"
        if not rp.exists():
            # fallback to path in verdict
            cand = Path(r.get("path", ""))
            rp = cand if cand.exists() else rp
        if not rp.exists():
            continue
        rd = json.loads(rp.read_text(encoding="utf-8"))
        runs.append(rd)
    return {"dir": str(series_dir), "verdict": v, "runs": runs}


def summarize(series_list: list[dict]) -> dict:
    series_rows = []
    case_stats: dict[str, dict] = {}
    for s in series_list:
        v = s["verdict"]
        runs = s["runs"]
        viol = v.get("d4_violations") or v.get("violations") or {}
        series_rows.append({
            "series": Path(s["dir"]).name,
            "commit": (v.get("commit") or "")[:7],
            "D2": v.get("D2"),
            "D4": v.get("D4"),
            "runs": [f"{sum(1 for r in rd.get('records',[]) if r.get('passed'))}/{len(rd.get('records',[]))}" for rd in runs],
            "gui": [f"{sum(1 for r in rd.get('records',[]) if r.get('passed') and r.get('slot_kind')=='widget')}/{sum(1 for r in rd.get('records',[]) if r.get('slot_kind')=='widget')}" for rd in runs],
            "violations": {k: val for k, val in viol.items() if val},
            "temps": [(rd.get("thermal", {}).get("temp_c"), rd.get("thermal", {}).get("temp_max_c")) for rd in runs],
        })
        for rd in runs:
            for rec in rd.get("records", []):
                cid = rec.get("case_id")
                if not cid:
                    continue
                cs = case_stats.setdefault(cid, {"passed": 0, "total": 0, "times": [], "attempts": [], "slot": rec.get("slot_kind")})
                cs["total"] += 1
                if rec.get("passed"):
                    cs["passed"] += 1
                if rec.get("elapsed_s") is not None:
                    cs["times"].append(float(rec["elapsed_s"]))
                cs["attempts"].append(int(rec.get("attempts") or 1))
                cs["slot"] = rec.get("slot_kind") or cs["slot"]

    cases = []
    for cid, cs in sorted(case_stats.items()):
        k, n = cs["passed"], cs["total"]
        ph, lo, hi = wilson(k, n)
        times = cs["times"]
        mean_s = sum(times) / len(times) if times else 0.0
        cases.append({
            "case_id": cid,
            "slot_kind": cs.get("slot"),
            "passed": k,
            "total": n,
            "rate": round(ph, 4),
            "wilson95_lo": round(lo, 4),
            "wilson95_hi": round(hi, 4),
            "mean_elapsed_s": round(mean_s, 2),
            "min_elapsed_s": round(min(times), 2) if times else None,
            "max_elapsed_s": round(max(times), 2) if times else None,
            "max_attempts": max(cs["attempts"]) if cs["attempts"] else None,
        })
    # Pareto: non dominated on (rate desc, mean_elapsed asc)
    pareto = []
    for a in cases:
        dominated = False
        for b in cases:
            if a is b:
                continue
            better_or_equal = (b["rate"] >= a["rate"] and b["mean_elapsed_s"] <= a["mean_elapsed_s"])
            strictly_better = (b["rate"] > a["rate"] or b["mean_elapsed_s"] < a["mean_elapsed_s"])
            if better_or_equal and strictly_better:
                dominated = True
                break
        if not dominated:
            pareto.append(a["case_id"])

    total_k = sum(c["passed"] for c in cases)
    total_n = sum(c["total"] for c in cases)
    tph, tlo, thi = wilson(total_k, total_n)
    return {
        "series": series_rows,
        "cases": cases,
        "pareto_non_dominated": pareto,
        "totals": {
            "passed": total_k,
            "total": total_n,
            "rate": round(tph, 4),
            "wilson95_lo": round(tlo, 4),
            "wilson95_hi": round(thi, 4),
        },
    }


def render_markdown(data: dict) -> str:
    lines = ["# Bench report (offline)", ""]
    lines += ["## Serie", "", "| Serie | Commit | D2 | D4 | Run | GUI | Violazioni |", "|---|---|:---:|:---:|---|---|---|"]
    for s in data["series"]:
        viol = ", ".join(f"{k}={v}" for k, v in s["violations"].items()) or "—"
        lines.append(f"| {s['series']} | {s['commit']} | {'✅' if s['D2'] else '❌'} | {'✅' if s['D4'] else '❌'} | {' '.join(s['runs'])} | {' '.join(s['gui'])} | {viol} |")
    lines += ["", "## Per caso (aggregato)", "", "| Caso | Slot | Pass | Rate | Wilson95 | Mean s | Min | Max | Max att |", "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for c in sorted(data["cases"], key=lambda x: (x["rate"], -x["mean_elapsed_s"])):
        lines.append(
            f"| {c['case_id']} | {c.get('slot_kind') or '—'} | {c['passed']}/{c['total']} | {c['rate']*100:.1f}% | "
            f"[{c['wilson95_lo']*100:.1f},{c['wilson95_hi']*100:.1f}] | {c['mean_elapsed_s']:.1f} | "
            f"{'' if c['min_elapsed_s'] is None else f'{c['min_elapsed_s']:.1f}'} | "
            f"{'' if c['max_elapsed_s'] is None else f'{c['max_elapsed_s']:.1f}'} | {c.get('max_attempts') or ''} |"
        )
    t = data["totals"]
    lines += ["", f"**Totale:** {t['passed']}/{t['total']} = {t['rate']*100:.1f}% (Wilson95 [{t['wilson95_lo']*100:.1f}%, {t['wilson95_hi']*100:.1f}%])", ""]
    lines += ["## Pareto (non dominati: rate alto, tempo basso)", ""]
    for cid in data["pareto_non_dominated"]:
        lines.append(f"- {cid}")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("series", nargs="*", help="dirs full_d2_*")
    ap.add_argument("--glob", dest="globpat", help="glob per serie")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--out", help="scrive markdown su file")
    args = ap.parse_args()
    paths = list(args.series)
    if args.globpat:
        paths.extend(_glob.glob(args.globpat))
    series_dirs = [Path(p) for p in sorted(dict.fromkeys(paths)) if Path(p).is_dir()]
    series_list = [s for s in (load_series(p) for p in series_dirs) if s and s["runs"]]
    data = summarize(series_list)
    md = render_markdown(data)
    if args.out:
        Path(args.out).write_text(md, encoding="utf-8")
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
