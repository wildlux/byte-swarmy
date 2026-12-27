#!/usr/bin/env python3
"""Benchmark matrix parametri per più modelli Ollama (1 run alla volta).

ATTENZIONE: può essere lungo/caldo. Usa --dry-run, --limit e monitora sensori.

Uso:
  python3 tools/bench_ollama_matrix.py --models mimo-v2.6-24k --dry-run
  python3 tools/bench_ollama_matrix.py --models mimo-v2.6-24k,MIO_qwen3-coder:30bn-32k --limit 6

Output: data/state/benchmarks/matrix_<ts>.json
"""
from __future__ import annotations

import argparse, json, time, subprocess, shutil
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]


def temp_c():
    if not shutil.which("sensors"):
        return None
    try:
        out = subprocess.run(["sensors"], capture_output=True, text=True, timeout=10).stdout
        vals = []
        for line in out.splitlines():
            if "Package id 0:" in line or "Core 0:" in line:
                # +52.0°C
                import re
                m = re.search(r"\+([0-9]+\.?[0-9]*)°C", line)
                if m:
                    vals.append(float(m.group(1)))
        return max(vals) if vals else None
    except Exception:
        return None


def wait_cool(max_c=60.0):
    while True:
        t = temp_c()
        if t is None or t <= max_c:
            return t
        print(f"[bench] hot {t}C > {max_c}C, waiting 30s...")
        time.sleep(30)


def post(base, payload, timeout=300):
    data = json.dumps(payload).encode('utf-8')
    req = Request(base.rstrip('/') + '/api/generate', data=data, headers={'Content-Type': 'application/json'})
    t0 = time.time()
    with urlopen(req, timeout=timeout) as r:
        res = json.loads(r.read().decode('utf-8', errors='replace'))
    res['_wall_s'] = round(time.time() - t0, 3)
    return res


def run_one(base, model, prompt, options, think=None):
    payload = {'model': model, 'prompt': prompt, 'stream': False, 'options': options}
    if think is not None:
        payload['think'] = bool(think)
    try:
        r = post(base, payload, timeout=600)
        pe = r.get('prompt_eval_count') or 0
        ped = (r.get('prompt_eval_duration') or 0) / 1e9
        ec = r.get('eval_count') or 0
        ed = (r.get('eval_duration') or 0) / 1e9
        return {
            'ok': not bool(r.get('error')),
            'error': r.get('error'),
            'wall_s': r.get('_wall_s'),
            'prompt_eval_count': pe,
            'eval_count': ec,
            'prompt_eval_tok_s': round(pe / ped, 3) if ped > 0 else None,
            'eval_tok_s': round(ec / ed, 3) if ed > 0 else None,
            'load_s': round((r.get('load_duration') or 0) / 1e9, 3),
            'total_s': round((r.get('total_duration') or 0) / 1e9, 3),
            'response_len': len(r.get('response') or ''),
        }
    except Exception as e:
        return {'ok': False, 'error': str(e)}


def build_matrix():
    # matrice per livelli: minimo / medio / massimo (più interpretabile)
    levels = {
        "min":    {"temperature": 0.0, "top_p": 0.8, "top_k": 20, "repeat_penalty": 1.05, "num_predict": 64},
        "medio":  {"temperature": 0.2, "top_p": 0.9, "top_k": 40, "repeat_penalty": 1.10, "num_predict": 256},
        "max":    {"temperature": 0.6, "top_p": 0.95,"top_k": 80, "repeat_penalty": 1.20, "num_predict": 512},
    }
    out = []
    for think in [False, True]:
        for name, vals in levels.items():
            out.append({"profile": name, "think": think, **vals})
    # più un baseline esplicito (consigliato)
    out.insert(0, {"profile": "baseline_agent", "think": False, "temperature": 0.2, "top_p": 0.9, "top_k": 40, "repeat_penalty": 1.1, "num_predict": 256})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--models', required=True, help='comma-separated model names')
    ap.add_argument('--base-url', default='http://127.0.0.1:11434')
    ap.add_argument('--num-ctx', type=int, default=8192)
    ap.add_argument('--prompt', default='Scrivi una funzione Python che somma due numeri e restituisce il risultato. Rispondi solo con codice.')
    ap.add_argument('--max-temp', type=float, default=60.0)
    ap.add_argument('--limit', type=int, default=0, help='max test totali (0=tutti)')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--out', default='')
    args = ap.parse_args()

    models = [m.strip() for m in args.models.split(',') if m.strip()]
    matrix = build_matrix()
    plan = []
    for model in models:
        for cfg in matrix:
            plan.append({'model': model, **cfg})
    if args.limit and args.limit > 0:
        plan = plan[:args.limit]

    report = {
        'benchmark': 'ollama_param_matrix',
        'timestamp_utc': datetime.now(timezone.utc).isoformat(),
        'models': models,
        'num_ctx': args.num_ctx,
        'max_temp_c': args.max_temp,
        'total_planned': len(plan),
        'prompt': args.prompt[:300],
        'results': [],
    }

    if args.dry_run:
        print(json.dumps({'planned': len(plan), 'models': models, 'sample': plan[:3]}, indent=2))
        return 0

    for i, item in enumerate(plan, 1):
        t = wait_cool(args.max_temp)
        opts = {
            'num_ctx': args.num_ctx,
            'temperature': item['temperature'],
            'top_p': item['top_p'],
            'top_k': item['top_k'],
            'repeat_penalty': item['repeat_penalty'],
            'num_predict': item['num_predict'],
            'seed': 42,
        }
        print(f"[{i}/{len(plan)}] model={item['model']} profile={item.get('profile')} think={item['think']} temp={item['temperature']} top_p={item['top_p']} top_k={item['top_k']} rep={item['repeat_penalty']} pred={item['num_predict']} tempC={t}")
        res = run_one(args.base_url, item['model'], args.prompt, opts, think=item['think'])
        print(f"  -> ok={res.get('ok')} wall={res.get('wall_s')} eval_tok_s={res.get('eval_tok_s')} err={res.get('error')}")
        report['results'].append({**item, 'temp_before_c': t, 'options': opts, 'result': res})
        # salva progressivo
        out = Path(args.out) if args.out else ROOT / 'data' / 'state' / 'benchmarks' / f"matrix_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')

    out = Path(args.out) if args.out else ROOT / 'data' / 'state' / 'benchmarks' / f"matrix_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"[bench] saved: {out}")
    return 0


if __name__ == '__main__':
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
