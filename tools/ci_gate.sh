#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
PY="${PY:-.venv/bin/python}"

echo "== CI GATE (offline) =="
echo "python: $PY"

echo "-- py_compile (tools/core touched) --"
$PY -m py_compile \
  tools/bench_report.py tools/ab_prompt_eval.py tools/ab_planner_eval.py \
  tools/failure_digest.py tools/run_c5_ab.py tools/run_eval.py

echo "-- pyflakes --"
$PY -m pyflakes \
  tools/bench_report.py tools/ab_prompt_eval.py tools/ab_planner_eval.py \
  tools/failure_digest.py tools/run_c5_ab.py tools/run_eval.py

echo "-- validate eval json --"
$PY - <<'PY'
import json, glob
for p in sorted(glob.glob('evals/*.json')):
    json.load(open(p))
    print('ok', p)
PY

echo "-- pytest harness tests --"
QT_QPA_PLATFORM=offscreen $PY -m pytest -q --tb=no \
  tests/test_bench_report.py tests/test_bench_report_compare.py \
  tests/test_ab_prompt_eval.py tests/test_failure_digest.py

echo "-- bench_report smoke --"
$PY tools/bench_report.py data/state/full_d2_20261217T203337Z_6a7eba9 --json > /tmp/ci_bench_smoke.json
$PY - <<'PY'
import json
d=json.load(open('/tmp/ci_bench_smoke.json'))
assert d['totals']['total'] > 0
print('bench totals', d['totals'])
PY

echo "== CI GATE OK =="
