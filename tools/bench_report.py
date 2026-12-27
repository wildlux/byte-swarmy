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


def compare_summaries(base: dict, cand: dict) -> dict:
    b = {c["case_id"]: c for c in base.get("cases", [])}
    c = {c["case_id"]: c for c in cand.get("cases", [])}
    ids = sorted(set(b) | set(c))
    rows = []
    for cid in ids:
        bb, cc = b.get(cid, {}), c.get(cid, {})
        br, cr = bb.get("rate"), cc.get("rate")
        br_d = 0.0 if br is None else br
        cr_d = 0.0 if cr is None else cr
        delta = round(cr_d - br_d, 4)
        rows.append({
            "case_id": cid,
            "base_pass": f"{bb.get('passed',0)}/{bb.get('total',0)}" if bb else None,
            "cand_pass": f"{cc.get('passed',0)}/{cc.get('total',0)}" if cc else None,
            "base_rate": br,
            "cand_rate": cr,
            "delta_rate": delta,
            "base_mean_s": bb.get("mean_elapsed_s"),
            "cand_mean_s": cc.get("mean_elapsed_s"),
        })
    bt, ct = base.get("totals", {}), cand.get("totals", {})
    return {
        "base_totals": bt,
        "cand_totals": ct,
        "delta_rate": None if bt.get("rate") is None or ct.get("rate") is None else round(ct["rate"] - bt["rate"], 4),
        "rows": rows,
        "regressions": [r["case_id"] for r in rows if (r["delta_rate"] or 0) < 0],
        "improvements": [r["case_id"] for r in rows if (r["delta_rate"] or 0) > 0],
    }


def render_compare_markdown(comp: dict, base_name="base", cand_name="candidate") -> str:
    lines = [f"# Bench compare (offline): {base_name} vs {cand_name}", ""]
    bt, ct = comp.get("base_totals", {}), comp.get("cand_totals", {})
    lines.append(f"**Base:** {bt.get('passed')}/{bt.get('total')} = {bt.get('rate',0)*100:.1f}%  ")
    lines.append(f"**Candidate:** {ct.get('passed')}/{ct.get('total')} = {ct.get('rate',0)*100:.1f}%  ")
    dr = comp.get('delta_rate')
    lines.append(f"**Delta:** {'' if dr is None else f'{dr*100:+.1f} pp'}")
    lines += ["", "| Caso | Base | Cand | Base % | Cand % | Delta |", "|---|---:|---:|---:|---:|---:|"]
    for r in comp["rows"]:
        dr = r['delta_rate']
        lines.append(f"| {r['case_id']} | {r.get('base_pass') or '—'} | {r.get('cand_pass') or '—'} | {'' if r['base_rate'] is None else f'{r['base_rate']*100:.1f}%'} | {'' if r['cand_rate'] is None else f'{r['cand_rate']*100:.1f}%'} | {'' if dr is None else f'{dr*100:+.1f}pp'} |")
    lines += ["", f"Regressioni: {', '.join(comp['regressions']) or '—'}", f"Miglioramenti: {', '.join(comp['improvements']) or '—'}", ""]
    return "\n".join(lines)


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


def _load_many(paths, globpat):
    items = list(paths)
    if globpat:
        items.extend(_glob.glob(globpat))
    dirs = [Path(p) for p in sorted(dict.fromkeys(items)) if Path(p).is_dir()]
    return [s for s in (load_series(p) for p in dirs) if s and s["runs"]]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("series", nargs="*", help="dirs full_d2_*")
    ap.add_argument("--glob", dest="globpat", help="glob per serie")
    ap.add_argument("--compare", nargs=2, metavar=("BASE", "CAND"), help="confronta due serie")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--out", help="scrive markdown su file")
    args = ap.parse_args()
    if args.compare:
        base = summarize(_load_many([args.compare[0]], None))
        cand = summarize(_load_many([args.compare[1]], None))
        comp = compare_summaries(base, cand)
        md = render_compare_markdown(comp, Path(args.compare[0]).name, Path(args.compare[1]).name)
        payload = comp
    else:
        series_list = _load_many(args.series, args.globpat)
        data = summarize(series_list)
        md = render_markdown(data)
        payload = data
    if args.out:
        Path(args.out).write_text(md, encoding="utf-8")
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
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
