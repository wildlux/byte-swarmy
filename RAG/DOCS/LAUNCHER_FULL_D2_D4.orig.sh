#!/usr/bin/env bash
set -u

ROOT=/home/wildlux/Desktop/byte-swarmy
cd "$ROOT" || exit 1
export QT_QPA_PLATFORM=offscreen

COMMIT=$(git rev-parse HEAD)
SHORT=$(git rev-parse --short HEAD)
SERIES_ID="$(date -u +%Y%m%dT%H%M%SZ)_${SHORT}"
LOG_DIR="$ROOT/data/state/full_d2_${SERIES_ID}"
mkdir -p "$LOG_DIR/eval_by_slot"

CONSOLE="$LOG_DIR/chain.log"
FULL_LOG="$LOG_DIR/full_suite.log"
FULL_STATUS="$LOG_DIR/full_suite.exit"
CASES_BEFORE="$LOG_DIR/evals_cases.sha256"
CASES_AFTER="$LOG_DIR/evals_cases_after.sha256"

# Tee solo il log catena; i log suite/run sono file persistenti.
exec > >(tee -a "$CONSOLE") 2>&1

echo "SERIES_ID=$SERIES_ID"
echo "COMMIT=$COMMIT"
echo "STARTED_LOCAL=$(date -Is)"
echo "STARTED_UTC=$(date -u +%FT%TZ)"
echo "MODEL=worker_coder"
echo "PROFILE=$(powerprofilesctl get 2>/dev/null || echo unknown)"
echo "LOG_DIR=$LOG_DIR"
echo "RESULTS_DIR=$LOG_DIR"

# Condizioni iniziali
if [ -n "$(git status --porcelain)" ]; then
    echo "STOP repo_not_clean"
    git status --short
    exit 1
fi

REMOTE=$(git ls-remote origin refs/heads/main 2>/dev/null | cut -f1)
if [ -n "$REMOTE" ] && [ "$REMOTE" != "$COMMIT" ]; then
    echo "STOP remote_mismatch local=$COMMIT remote=$REMOTE"
    exit 1
fi

if ps -eo args | grep -E 'pytest|run_eval' | grep -v grep | head -1 | grep -q .; then
    echo "STOP test_already_active"
    ps -eo pid=,stat=,args | grep -E 'pytest|run_eval' | grep -v grep | head -8
    exit 1
fi

powerprofilesctl set power-saver 2>/dev/null || true
PROFILE=$(powerprofilesctl get 2>/dev/null || echo unknown)
echo "PROFILE_EFFECTIVE=$PROFILE"
if [ "$PROFILE" != "power-saver" ]; then
    echo "STOP profile_not_power_saver profile=$PROFILE"
    exit 1
fi

sha256sum evals/cases.json > "$CASES_BEFORE"
git diff --check || exit 1

# ---------------- FULL SUITE ----------------
.venv/bin/python -m pyflakes \
    CORE/worker.py \
    tests/test_worker_verification.py \
    tests/test_docs_consistency.py \
    > "$LOG_DIR/pyflakes_targeted.log" 2>&1
PYFLAKES_EXIT=$?
echo "PYFLAKES_TARGETED_EXIT=$PYFLAKES_EXIT"

.venv/bin/python -m pytest -q --tb=short \
    tests/ --ignore=tests/archiviati \
    > "$FULL_LOG" 2>&1
FULL_EXIT=$?
echo "$FULL_EXIT" > "$FULL_STATUS"
echo "FULL_SUITE_EXIT=$FULL_EXIT"
echo "FULL_SUITE_LOG=$FULL_LOG"

echo '=== FULL SUITE SUMMARY ==='
grep -aE '[0-9]+ passed|[0-9]+ failed|[0-9]+ error|warning|subtests' \
    "$FULL_LOG" | tail -5 | sed -n '1,5p' || true

if [ "$FULL_EXIT" -ne 0 ] || [ "$PYFLAKES_EXIT" -ne 0 ]; then
    echo "STOP full_suite_or_targeted_pyflakes_not_green"
    echo "FINISHED_UTC=$(date -u +%FT%TZ)"
    exit 1
fi

if [ -n "$(git status --porcelain)" ]; then
    echo "STOP repo_changed_during_full_suite"
    git status --short
    exit 1
fi

if [ "$(git rev-parse HEAD)" != "$COMMIT" ]; then
    echo "STOP commit_changed"
    exit 1
fi

# ---------------- D2 ----------------

wait_gate() {
    local n="$1"
    local i
    for i in $(seq 1 90); do
        if .venv/bin/python -c \
            'from tools.run_eval import require_gate; require_gate(samples=3, interval=0.1)' \
            >/dev/null 2>&1; then
            echo "GATE_OK before=D2-$n attempts=$i"
            return 0
        fi
        sleep 10
    done
    echo "STOP thermal_gate_timeout before=D2-$n"
    return 1
}

check_conditions() {
    local n="$1"
    if [ "$(git rev-parse HEAD)" != "$COMMIT" ]; then
        echo "STOP commit_changed before=D2-$n"
        return 1
    fi
    if [ -n "$(git status --porcelain)" ]; then
        echo "STOP repo_changed before=D2-$n"
        git status --short
        return 1
    fi
    if [ "$(powerprofilesctl get 2>/dev/null || echo unknown)" != "power-saver" ]; then
        echo "STOP profile_changed before=D2-$n"
        return 1
    fi
    return 0
}

check_valid_run() {
    local result="$1"
    .venv/bin/python - "$result" <<'PY'
import json
import sys
from pathlib import Path

p = Path(sys.argv[1])
if not p.is_file():
    print('output assente')
    raise SystemExit(1)
try:
    d = json.loads(p.read_text(encoding='utf-8'))
except Exception as e:
    print(f'json invalido: {e}')
    raise SystemExit(1)

records = d.get('records') or []
excluded = d.get('excluded_cases') or []
thermal = d.get('thermal') or {}
passed = sum(1 for r in records if r.get('passed'))
gui_passed = sum(1 for r in records if r.get('passed') and r.get('slot_kind') == 'widget')
gui_total = sum(1 for r in records if r.get('slot_kind') == 'widget')
failed = [r.get('case_id') for r in records if not r.get('passed')]
temp_c = float(thermal.get('temp_c', 0) or 0)
temp_max_c = float(thermal.get('temp_max_c', 0) or 0)

print(f"passed={passed}/{len(records)} GUI={gui_passed}/{gui_total}")
print(f"aborted={d.get('aborted')} source={d.get('source')} model={d.get('model_key')}")
print(f"temp_c={temp_c} temp_max_c={temp_max_c}")
print(f"failed={failed}")
print(f"excluded={[x.get('case_id') for x in excluded]}")

ok = (
    d.get('aborted') is False
    and d.get('source') == 'live'
    and d.get('model_key') == 'worker_coder'
    and len(records) == 11
    and len(excluded) == 2
    and d.get('executed_cases') == 11
    and d.get('total_cases') == 13
    and 0.0 < temp_c <= 60.0
    and 0.0 < temp_max_c <= 60.0
    and all(r.get('marker_found') for r in records if r.get('passed'))
    and all(r.get('attempts') == 1 for r in records if r.get('passed'))
    and all(r.get('error') is None for r in records if r.get('passed'))
)
raise SystemExit(0 if ok else 1)
PY
}

run_one() {
    local n="$1"
    local result="$LOG_DIR/run${n}.json"
    local run_log="$LOG_DIR/run${n}.log"

    if ! check_conditions "$n"; then return 1; fi
    if ! wait_gate "$n"; then
        echo "STOP run_not_started; restart from D2-1 for consecutive valid series"
        return 1
    fi

    echo "=== D2-$n START $(date -u +%FT%TZ) ==="
    .venv/bin/python tools/run_eval.py \
        --live \
        --model-key worker_coder \
        --limit 0 \
        --results "$result" \
        > "$run_log" 2>&1
    local code=$?
    echo "D2-$n exit=$code result=$result log=$run_log"
    echo '=== run summary ==='
    tail -16 "$run_log" | grep -aE 'Caso|✅|❌|Risultati|INTERROTTO' || true

    if [ "$code" -ne 0 ] && [ "$code" -ne 3 ]; then
        echo "STOP D2-$n process_or_preflight_not_completed; restart from D2-1"
        return 1
    fi
    if ! check_valid_run "$result"; then
        echo "STOP D2-$n invalid_run; restart from D2-1"
        return 1
    fi
    return 0
}

if ! run_one 1; then echo ALL_DONE_WITH_INVALID_D2; echo "FINISHED_UTC=$(date -u +%FT%TZ)"; exit 1; fi
if ! run_one 2; then echo ALL_DONE_WITH_INVALID_D2; echo "FINISHED_UTC=$(date -u +%FT%TZ)"; exit 1; fi
if ! run_one 3; then echo ALL_DONE_WITH_INVALID_D2; echo "FINISHED_UTC=$(date -u +%FT%TZ)"; exit 1; fi

# eval_by_slot per run
for n in 1 2 3; do
    .venv/bin/python tools/eval_by_slot.py \
        --results "$LOG_DIR/run${n}.json" --json \
        > "$LOG_DIR/eval_by_slot/run${n}.json" 2>&1 || true
done

# check evals unchanged + repo unchanged
sha256sum evals/cases.json > "$CASES_AFTER"
if ! cmp -s "$CASES_BEFORE" "$CASES_AFTER"; then
    echo "STOP evals_cases_changed"
    diff -u "$CASES_BEFORE" "$CASES_AFTER" || true
    exit 1
fi

if [ -n "$(git status --porcelain)" ]; then
    echo "STOP repo_changed_during_runs"
    git status --short
    exit 1
fi

if [ "$(git rev-parse HEAD)" != "$COMMIT" ]; then
    echo "STOP commit_changed_before_verdict"
    exit 1
fi

VERDICT_JSON="$LOG_DIR/verdict.json"
VERDICT_TXT="$LOG_DIR/verdict.txt"

.venv/bin/python - "$LOG_DIR" "$VERDICT_JSON" "$VERDICT_TXT" "$COMMIT" "$PROFILE" "$SERIES_ID" "$FULL_LOG" <<'PY'
import json
import re
import sys
from pathlib import Path

log_dir = Path(sys.argv[1])
verdict_json = Path(sys.argv[2])
verdict_txt = Path(sys.argv[3])
commit = sys.argv[4]
profile = sys.argv[5]
series_id = sys.argv[6]
full_log = sys.argv[7]

results = [log_dir / f'run{n}.json' for n in (1, 2, 3)]
logs = [log_dir / f'run{n}.log' for n in (1, 2, 3)]

runs = []
for p in results:
    d = json.loads(p.read_text(encoding='utf-8'))
    records = d.get('records') or []
    thermal = d.get('thermal') or {}
    runs.append({
        'path': str(p),
        'passed': sum(1 for r in records if r.get('passed')),
        'total': len(records),
        'gui_passed': sum(1 for r in records if r.get('passed') and r.get('slot_kind') == 'widget'),
        'gui_total': sum(1 for r in records if r.get('slot_kind') == 'widget'),
        'failed': [r.get('case_id') for r in records if not r.get('passed')],
        'aborted': d.get('aborted'),
        'source': d.get('source'),
        'model_key': d.get('model_key'),
        'temp_c': thermal.get('temp_c'),
        'temp_max_c': thermal.get('temp_max_c'),
        'fan_rpm_checked': thermal.get('fan_rpm_checked'),
    })

log_text = '\n'.join(
    p.read_text(encoding='utf-8', errors='replace') if p.is_file() else ''
    for p in logs
)
patterns = {
    'circuit_breaker': r'CIRCUIT BREAKER',
    'write_first': r'WRITE FIRST',
    'unverified': r'UNVERIFIED',
    'fallback_done': r'fallback_done|COMPLETED \(fallback\)',
    'max_steps': r'max steps reached|MAX_STEPS|max-steps',
    'verification_required': r'VERIFICATION REQUIRED',
    'api_not_allowed': r'not in the allow-list|non è nella allow-list',
    'invented_api': r'undefined name|nome/i indefinito|API inesistente',
}
violations = {name: len(re.findall(pattern, log_text, re.I)) for name, pattern in patterns.items()}
violations['passed_without_marker'] = sum(
    1
    for p in results
    for r in (json.loads(p.read_text(encoding='utf-8')).get('records') or [])
    if r.get('passed') and not r.get('marker_found')
)
violations['passed_with_attempts_gt_1'] = sum(
    1
    for p in results
    for r in (json.loads(p.read_text(encoding='utf-8')).get('records') or [])
    if r.get('passed') and int(r.get('attempts') or 1) > 1
)

full_log_text = full_log.read_text(encoding='utf-8', errors='replace') if full_log.is_file() else ''
full_warning_lines = [ln for ln in full_log_text.splitlines() if 'warning' in ln.lower()][:30]

checks = {
    'full_suite_green_checked_before_d2': True,
    'three_consecutive_valid_runs': len(runs) == 3,
    'all_aborted_false': all(r['aborted'] is False for r in runs),
    'all_source_live': all(r['source'] == 'live' for r in runs),
    'all_worker_coder': all(r['model_key'] == 'worker_coder' for r in runs),
    'all_temperature_gate_ok': all(
        0.0 < float(r['temp_c'] or 0) <= 60.0
        and 0.0 < float(r['temp_max_c'] or 0) <= 60.0
        for r in runs
    ),
    'all_runs_min_6_11': all(r['passed'] >= 6 for r in runs),
    'all_runs_gui_min_2_3': all(r['gui_passed'] >= 2 for r in runs),
    'same_commit': commit,
    'same_profile': profile,
    'same_model': 'worker_coder',
    'same_case_set': 'evals/cases.json unchanged',
    'same_granularity': True,
    'no_fallback_or_gate_violation_scanned': not any(violations.values()),
}

d2 = all(bool(v) for k, v in checks.items() if k != 'same_commit' and k != 'same_profile' and k != 'same_model' and k != 'same_case_set')
# Boolean checks only; string evidence fields don't affect verdict.
bool_checks = [v for v in checks.values() if isinstance(v, bool)]
d2 = all(bool_checks) and not any(violations.values())

summary = {
    'series_id': series_id,
    'commit': commit,
    'profile': profile,
    'model': 'worker_coder',
    'source': 'live',
    'full_suite_log': str(full_log),
    'full_suite_green': True,
    'runs': runs,
    'violations': violations,
    'checks': checks,
    'full_log_warning_lines_diagnostic': full_warning_lines,
    'D2': d2,
}
verdict_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

lines = [
    f'SERIES_ID={series_id}',
    f'COMMIT={commit}',
    f'PROFILE={profile}',
    'MODEL=worker_coder',
    f'D2={d2}',
    '',
]
for i, run in enumerate(runs, 1):
    lines.append(
        f"D2-{i}: {run['passed']}/{run['total']}, GUI {run['gui_passed']}/{run['gui_total']}, "
        f"aborted={run['aborted']}, failed={','.join(run['failed']) or '-'}"
    )
lines += ['', 'VIOLATIONS=' + json.dumps(violations, ensure_ascii=False)]
lines += ['', 'CHECKS=' + json.dumps(checks, ensure_ascii=False, indent=2)]
verdict_txt.write_text('\n'.join(lines) + '\n', encoding='utf-8')
print('\n'.join(lines))
PY

echo "SUMMARY_JSON=$VERDICT_JSON"
echo "SUMMARY_TXT=$VERDICT_TXT"
echo "FINISHED_UTC=$(date -u +%FT%TZ)"
echo "ALL_FULL_SUITE_D2_DONE"
