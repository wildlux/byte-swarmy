#!/usr/bin/env python3
"""Esegue eval case-by-case con cooldown termico e aggrega in un unico report JSON.

Non indebolisce il gate: ogni caso passa da run_eval.py --live (gate interno).
Utile quando la suite completa fallisce al preflight per picchi termici.
"""
from __future__ import annotations
import argparse, glob, json, subprocess, time
from pathlib import Path

def max_temp() -> float:
    mx = 0.0
    for p in glob.glob('/sys/class/thermal/thermal_zone*/temp'):
        try:
            mx = max(mx, int(Path(p).read_text().strip()) / 1000)
        except Exception:
            pass
    return mx

def wait_cool(target: float, timeout_s: int) -> float:
    deadline = time.time() + timeout_s
    while True:
        t = max_temp()
        if t <= target:
            return t
        if time.time() > deadline:
            raise SystemExit(f'TIMEOUT cooldown: {t}C > {target}C')
        time.sleep(20)

def run_verify(py: str, case_id: str) -> dict:
    """Esegue verify_command deterministico (non cambia il pass/fail del case)."""
    cmd = [py, 'tools/sysadmin_verify.py', '--case', case_id]
    try:
        r = subprocess.run(cmd, text=True, capture_output=True, timeout=60,
                           cwd=str(Path(__file__).resolve().parents[1]))
        out = (r.stdout or '') + (('\n' + r.stderr) if r.stderr else '')
        return {'verify_rc': r.returncode, 'verify_ok': r.returncode == 0, 'verify_output_tail': out.strip()[-400:]}
    except Exception as e:
        return {'verify_rc': -1, 'verify_ok': False, 'verify_error': str(e)}


def run_one(py: str, cases: str, case_id: str, log: Path, do_verify: bool = False) -> dict:
    cmd = [py, 'tools/run_eval.py', '--live', '--cases', cases, '--only-case', case_id]
    with open(log, 'w') as fh:
        r = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, cwd=str(Path(__file__).resolve().parents[1]))
    out = {'case_id': case_id, 'exit': r.returncode, 'log': str(log)}
    # read single-case result
    res = Path('data/state/eval_live_results.json')
    if res.exists():
        try:
            d = json.loads(res.read_text())
            recs = d.get('records', [])
            if recs:
                out['record'] = recs[0]
                out['passed'] = bool(recs[0].get('passed'))
            out['thermal'] = d.get('thermal')
            out['source'] = d.get('source')
        except Exception:
            pass
    if do_verify:
        out.update(run_verify(py, case_id))
    out['max_temp_after'] = max_temp()
    return out

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--cases', default='evals/sysadmin_cases.json')
    ap.add_argument('--out', default='data/state/sysadmin_suite_safe.json')
    ap.add_argument('--cool-below', type=float, default=52.0)
    ap.add_argument('--timeout', type=int, default=1200)
    ap.add_argument('--python', default='.venv/bin/python')
    ap.add_argument('--verify', action='store_true', help='Esegue verify_command post-case (non cambia passed)')
    args = ap.parse_args()

    case_defs = json.loads(Path(args.cases).read_text())
    ids = [c['id'] for c in case_defs]
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    summary = {'source': 'live', 'cases_file': args.cases, 'cool_below': args.cool_below, 'results': []}
    for cid in ids:
        t = wait_cool(args.cool_below, args.timeout)
        print(f'RUN {cid} temp={t}', flush=True)
        log = Path(f'/tmp/opencode/suite_{Path(args.cases).stem}_{cid}.log')
        rec = run_one(args.python, args.cases, cid, log, do_verify=args.verify)
        rec['temp_before'] = t
        summary['results'].append(rec)
        print(f"EXIT {cid} {rec.get('exit')} passed={rec.get('passed')}", flush=True)
        out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    passed = sum(1 for r in summary['results'] if r.get('passed'))
    summary['passed'] = passed
    summary['total'] = len(summary['results'])
    summary['pass_rate'] = round(passed / max(1, len(summary['results'])), 4)
    out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(json.dumps({'passed': passed, 'total': summary['total'], 'out': str(out_path)}, ensure_ascii=False))
    return 0

if __name__ == '__main__':
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
