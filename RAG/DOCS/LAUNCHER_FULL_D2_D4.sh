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

# Riutilizza una Full Suite già verificata senza ricopiarla né
# sovrascriverla. Attivazione esplicita e minima:
#   FULL_SUITE_EXIT=0 FULL_SUITE_LOG=<file-esistente> ...
REUSE_FULL_SUITE=0
if [ "${FULL_SUITE_EXIT:-}" = "0" ] \
    && [ -n "${FULL_SUITE_LOG:-}" ] \
    && [ -f "${FULL_SUITE_LOG}" ]; then
    FULL_LOG="${FULL_SUITE_LOG}"
    REUSE_FULL_SUITE=1
fi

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

# Attendere test/repo già occupati, con timeout e diagnostica. Nessun
# processo viene terminato; tutte le verifiche successive restano intatte.
WAIT_TEST_TIMEOUT_SEC="${WAIT_TEST_TIMEOUT_SEC:-900}"
WAIT_REPO_TIMEOUT_SEC="${WAIT_REPO_TIMEOUT_SEC:-300}"
WAIT_SLEEP_SEC=10

list_active_tests() {
    # `ps args + grep` matcherebbe anche shell di diagnostica che contengono
    # la parola pytest/run_eval. Filtrare comm + argv riduce falsi positivi.
    ps -eo pid=,stat=,comm=,args= | awk '
        {
            pid=$1; stat=$2; comm=$3; args=""
            for (i=4; i <= NF; i++) args = args $i " "
        }
        comm == "pytest" || comm == "run_eval" { print; next }
        comm ~ /^python/ {
            if (args ~ /(^|[[:space:]])-m[[:space:]]+(pytest|run_eval|tools\.run_eval)([[:space:]]|$)/ ||
                args ~ /(^|[[:space:]])-m[[:space:]]+pytest([[:space:]]|$)/ ||
                args ~ /(^|[[:space:]])[^[:space:]]*run_eval\.py([[:space:]]|$)/) print
        }
    '
}

test_already_active() {
    [ -n "$(list_active_tests)" ]
}

if test_already_active; then
    echo "WAIT test_already_active timeout=${WAIT_TEST_TIMEOUT_SEC}s"
    list_active_tests | head -8 || true
fi
waited=0
while test_already_active; do
    if [ "$waited" -ge "$WAIT_TEST_TIMEOUT_SEC" ]; then
        echo "STOP test_already_active_timeout after=${waited}s"
        list_active_tests | head -8 || true
        exit 1
    fi
    sleep "$WAIT_SLEEP_SEC"
    waited=$((waited + WAIT_SLEEP_SEC))
done

if [ -n "$(git status --porcelain)" ]; then
    echo "WAIT repo_not_clean_after_tests timeout=${WAIT_REPO_TIMEOUT_SEC}s"
    git status --short
fi
waited=0
while [ -n "$(git status --porcelain)" ]; do
    if [ "$waited" -ge "$WAIT_REPO_TIMEOUT_SEC" ]; then
        echo "STOP repo_not_clean_after_tests_timeout after=${waited}s"
        git status --short
        exit 1
    fi
    sleep "$WAIT_SLEEP_SEC"
    waited=$((waited + WAIT_SLEEP_SEC))
done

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

if [ "$REUSE_FULL_SUITE" -eq 1 ]; then
    FULL_EXIT=0
    echo "FULL_SUITE_REUSED=1"
    echo "FULL_SUITE_EXIT=$FULL_EXIT"
    echo "FULL_SUITE_LOG=$FULL_LOG"
else
    .venv/bin/python -m pytest -q --tb=short \
        tests/ --ignore=tests/archiviati \
        > "$FULL_LOG" 2>&1
    FULL_EXIT=$?
    echo "FULL_SUITE_EXIT=$FULL_EXIT"
    echo "FULL_SUITE_LOG=$FULL_LOG"
fi
echo "$FULL_EXIT" > "$FULL_STATUS"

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
import subprocess
import sys
from pathlib import Path

log_dir = Path(sys.argv[1])
verdict_json = Path(sys.argv[2])
verdict_txt = Path(sys.argv[3])
commit = sys.argv[4]
profile = sys.argv[5]
series_id = sys.argv[6]
full_log = Path(sys.argv[7])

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

# Verdetto separato: D2 soglie base; D4 soglie più severe + zero
# violazioni gate/API + zero warning. Un case fallito con WRITE FIRST,
# UNVERIFIED o max-steps non invalida D2 se i PASS reali sono puliti.
violations['passed_with_error'] = sum(
    1
    for p in results
    for r in (json.loads(p.read_text(encoding='utf-8')).get('records') or [])
    if r.get('passed') and r.get('error') is not None
)

scan_text = log_text + '\n' + full_log_text

def warning_line(line: str) -> bool:
    s = line.strip().lower()
    if 'warning' not in s:
        return False
    if re.search(r'\b0\s+warnings?\b', s):
        return False
    if re.search(r'\bno\s+warnings?\b', s):
        return False
    return True

warning_lines = [ln for ln in scan_text.splitlines() if warning_line(ln)]
warning_count = len(warning_lines)

try:
    current_commit = subprocess.check_output(
        ['git', 'rev-parse', 'HEAD'], text=True).strip()
except Exception:
    current_commit = ''

shared_checks = {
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
    'same_commit': current_commit == commit,
    'same_profile': profile == 'power-saver',
    'same_model': True,
    'same_case_set': True,
    'same_granularity': True,
}

pass_quality_checks = {
    'passed_without_marker': violations.get('passed_without_marker', 0) == 0,
    'passed_with_attempts_gt_1': violations.get('passed_with_attempts_gt_1', 0) == 0,
    'passed_with_error': violations.get('passed_with_error', 0) == 0,
}

d2_threshold_checks = {
    'all_runs_min_6_11': all(r['passed'] >= 6 and r['total'] == 11 for r in runs),
    'all_runs_gui_min_2_3': all(r['gui_passed'] >= 2 and r['gui_total'] == 3 for r in runs),
}

gate_violation_names = [
    'circuit_breaker',
    'write_first',
    'unverified',
    'fallback_done',
    'max_steps',
    'verification_required',
    'passed_without_marker',
    'passed_with_attempts_gt_1',
    'passed_with_error',
]
api_violation_names = [
    'api_not_allowed',
    'invented_api',
]

d4_threshold_checks = {
    'all_runs_min_8_11': all(r['passed'] >= 8 and r['total'] == 11 for r in runs),
    'all_runs_gui_3_3': all(r['gui_passed'] == 3 and r['gui_total'] == 3 for r in runs),
    'no_api_invented': sum(violations.get(name, 0) for name in api_violation_names) == 0,
    'no_gate_violations': sum(
        violations.get(name, 0)
        for name in gate_violation_names
        if name not in {'passed_without_marker', 'passed_with_attempts_gt_1', 'passed_with_error'}
    ) == 0,
    'no_warnings': warning_count == 0,
}

# `pass_quality_checks` sono separati dai pattern gate; qui vengono
# riaggiunti per D4 senza duplicare i conteggi negli output checks D2.
d2_checks = {**shared_checks, **pass_quality_checks, **d2_threshold_checks}
d4_checks = {**shared_checks, **pass_quality_checks, **d4_threshold_checks}

d2 = all(d2_checks.values())
d4 = all(d4_checks.values())

d4_violations = {
    name: violations.get(name, 0)
    for name in gate_violation_names + api_violation_names
}
d4_violations['warnings'] = warning_count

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
    'd4_violations': d4_violations,
    'checks': d2_checks,
    'd2_checks': d2_checks,
    'd4_checks': d4_checks,
    'warning_count': warning_count,
    'warning_lines_diagnostic': warning_lines[:30],
    'full_log_warning_lines_diagnostic': full_warning_lines,
    'D2': d2,
    'D4': d4,
}
verdict_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

lines = [
    f'SERIES_ID={series_id}',
    f'COMMIT={commit}',
    f'PROFILE={profile}',
    'MODEL=worker_coder',
    f'D2={d2}',
    f'D4={d4}',
    '',
]
for i, run in enumerate(runs, 1):
    lines.append(
        f"D2-{i}: {run['passed']}/{run['total']}, GUI {run['gui_passed']}/{run['gui_total']}, "
        f"aborted={run['aborted']}, failed={','.join(run['failed']) or '-'}"
    )
lines += ['', 'VIOLATIONS=' + json.dumps(violations, ensure_ascii=False)]
lines += ['', 'D4_VIOLATIONS=' + json.dumps(d4_violations, ensure_ascii=False)]
lines += ['', 'WARNINGS=' + json.dumps(warning_count)]
lines += ['', 'CHECKS=' + json.dumps(d2_checks, ensure_ascii=False, indent=2)]
lines += ['', 'D4_CHECKS=' + json.dumps(d4_checks, ensure_ascii=False, indent=2)]
verdict_txt.write_text('\n'.join(lines) + '\n', encoding='utf-8')
print('\n'.join(lines))
PY

echo "SUMMARY_JSON=$VERDICT_JSON"
echo "SUMMARY_TXT=$VERDICT_TXT"
echo "FINISHED_UTC=$(date -u +%FT%TZ)"
echo "ALL_FULL_SUITE_D2_DONE"
