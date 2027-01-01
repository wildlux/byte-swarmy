import json
import subprocess
import sys
import tempfile
from pathlib import Path

repo = Path('/home/wildlux/Desktop/byte-swarmy')
script = Path('/tmp/opencode/run_full_d2_simple.sh').read_text(encoding='utf-8')
marker = '.venv/bin/python - "$LOG_DIR" "$VERDICT_JSON" "$VERDICT_TXT" "$COMMIT" "$PROFILE" "$SERIES_ID" "$FULL_LOG" <<\'PY\'\n'
start = script.index(marker) + len(marker)
end = script.index('\nPY', start)
code = script[start:end]
scratch = Path(tempfile.mkdtemp(prefix='verdict-check-', dir='/tmp/opencode'))
extracted = scratch / 'verdict_extracted.py'
extracted.write_text(code, encoding='utf-8')
import ast as _ast; _ast.parse(code, filename=str(extracted), mode='exec')
commit = subprocess.check_output(['git','rev-parse','HEAD'], cwd=repo, text=True).strip()

def run_case(name, passed, gui, run_log='', full_log=''):
    d = scratch / name
    d.mkdir()
    records = []
    widget_passed = min(gui, 3)
    other_passed = passed - widget_passed
    assert other_passed >= 0
    for i in range(3):
        records.append({
            'case_id': f'w{i}', 'slot_kind': 'widget', 'passed': i < widget_passed,
            'marker_found': i < widget_passed, 'attempts': 1 if i < widget_passed else 3,
            'error': None,
        })
    for i in range(8):
        is_passed = i < other_passed
        records.append({
            'case_id': f'n{i}', 'slot_kind': 'case', 'passed': is_passed,
            'marker_found': is_passed, 'attempts': 1 if is_passed else 3,
            'error': None,
        })
    assert len(records) == 11
    assert sum(r['passed'] for r in records) == passed
    assert sum(r['passed'] and r['slot_kind'] == 'widget' for r in records) == gui
    for i in range(1,4):
        result = {
            'records': records,
            'excluded_cases': [{'case_id':'x1'},{'case_id':'x2'}],
            'executed_cases': 11,
            'total_cases': 13,
            'aborted': False,
            'source': 'live',
            'model_key': 'worker_coder',
            'thermal': {'temp_c': 50.0, 'temp_max_c': 55.0},
        }
        (d / f'run{i}.json').write_text(json.dumps(result), encoding='utf-8')
        (d / f'run{i}.log').write_text(run_log if i == 1 else '', encoding='utf-8')
    full = d / 'full_suite.log'
    full.write_text(full_log, encoding='utf-8')
    verdict_json = d / 'verdict.json'
    verdict_txt = d / 'verdict.txt'
    result = subprocess.run([
        sys.executable, str(extracted), str(d), str(verdict_json), str(verdict_txt),
        commit, 'power-saver', name, str(full),
    ], cwd=repo, check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if result.returncode != 0:
        print('SCRATCH STDOUT:', result.stdout)
        print('SCRATCH STDERR:', result.stderr)
        raise SystemExit(result.returncode)
    return json.loads(verdict_json.read_text(encoding='utf-8'))

cases = []
v = run_case('d2_only_failed_case_gate', 6, 2, 'WRITE FIRST\nUNVERIFIED\nmax-steps')
cases.append(('D2 sì / D4 no per case fallito con gate', v['D2'] is True and v['D4'] is False))
v = run_case('d2_only_more_failed_case_gate', 10, 2, 'WRITE FIRST\nUNVERIFIED\nmax steps reached')
cases.append(('D2 non bloccato da WRITE FIRST/UNVERIFIED/max-steps', v['D2'] is True))
v = run_case('d4_clean', 8, 3, full_log='1 passed, 0 warnings')
cases.append(('D4 pieno con 0 warnings', v['D2'] is True and v['D4'] is True))
v = run_case('d4_warning', 8, 3, full_log='1 warning')
cases.append(('D4 bloccato da warning', v['D2'] is True and v['D4'] is False and v['warning_count'] == 1))
v = run_case('d4_api', 8, 3, run_log='API inesistente')
cases.append(('D4 bloccato da API inesistente', v['D2'] is True and v['D4'] is False and v['violations']['invented_api'] >= 1))

for label, ok in cases:
    print(('PASS' if ok else 'FAIL') + ' — ' + label)
if not all(ok for _, ok in cases):
    print(json.dumps(v, ensure_ascii=False, indent=2))
    raise SystemExit(1)
