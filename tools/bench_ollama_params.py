#!/usr/bin/env python3
"""Benchmark parametri Ollama (think/temp/ctx/num_predict) con tempi.

Uso:
  python3 tools/bench_ollama_params.py --model mimo-v2.6-24k --prompt "Rispondi solo: OK"
  python3 tools/bench_ollama_params.py --model worker_mimo_v2_6_24k --use-config

Salva JSON in data/state/benchmarks/params_<ts>.json.
"""
from __future__ import annotations

import argparse, json, time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]


def post(base, payload, timeout=300):
    data = json.dumps(payload).encode('utf-8')
    req = Request(base.rstrip('/') + '/api/generate', data=data, headers={'Content-Type': 'application/json'})
    t0 = time.time()
    with urlopen(req, timeout=timeout) as r:
        res = json.loads(r.read().decode('utf-8', errors='replace'))
    res['_wall_s'] = round(time.time() - t0, 3)
    return res


def one(base, model, prompt, options, think=None):
    payload = {'model': model, 'prompt': prompt, 'stream': False, 'options': options}
    if think is not None:
        payload['think'] = bool(think)
    try:
        r = post(base, payload)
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
            'response_preview': (r.get('response') or '')[:120],
        }
    except Exception as e:
        return {'ok': False, 'error': str(e)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', required=True)
    ap.add_argument('--base-url', default='http://127.0.0.1:11434')
    ap.add_argument('--prompt', default='Rispondi solo con: OK')
    ap.add_argument('--num-ctx', type=int, default=8192)
    ap.add_argument('--out', default='')
    args = ap.parse_args()

    tests = []
    # matrix piccola e utile
    matrix = [
        {'name': 'baseline', 'think': None, 'temperature': 0.2, 'num_predict': 64},
        {'name': 'think_false', 'think': False, 'temperature': 0.2, 'num_predict': 64},
        {'name': 'think_true', 'think': True, 'temperature': 0.2, 'num_predict': 64},
        {'name': 'temp_0', 'think': False, 'temperature': 0.0, 'num_predict': 64},
        {'name': 'temp_02', 'think': False, 'temperature': 0.2, 'num_predict': 64},
        {'name': 'temp_06', 'think': False, 'temperature': 0.6, 'num_predict': 64},
        {'name': 'predict_32', 'think': False, 'temperature': 0.2, 'num_predict': 32},
        {'name': 'predict_128', 'think': False, 'temperature': 0.2, 'num_predict': 128},
    ]
    for t in matrix:
        opts = {'num_ctx': args.num_ctx, 'temperature': t['temperature'], 'num_predict': t['num_predict'], 'seed': 42}
        print(f"[bench] {t['name']} think={t['think']} temp={t['temperature']} pred={t['num_predict']}")
        res = one(args.base_url, args.model, args.prompt, opts, think=t['think'])
        print(f"  -> ok={res.get('ok')} wall={res.get('wall_s')} eval_tok_s={res.get('eval_tok_s')} err={res.get('error')}")
        tests.append({**t, 'options': opts, 'result': res})

    report = {
        'benchmark': 'ollama_param_sweep',
        'timestamp_utc': datetime.now(timezone.utc).isoformat(),
        'model': args.model,
        'num_ctx': args.num_ctx,
        'prompt': args.prompt[:200],
        'tests': tests,
    }
    out = Path(args.out) if args.out else ROOT / 'data' / 'state' / 'benchmarks' / f"params_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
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
