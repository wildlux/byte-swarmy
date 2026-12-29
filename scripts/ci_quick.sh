#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-.venv/bin/python}
PYF=${PYF:-.venv/bin/pyflakes}
PYT=${PYT:-.venv/bin/python -m pytest}

echo "== py_compile =="
$PY -m py_compile byte_swarmy_gui_3_original.py main.py CORE/task_queue.py CORE/config_model.py CORE/orchestrator.py
echo "== pyflakes =="
$PYF byte_swarmy_gui_3_original.py main.py CORE/task_queue.py CORE/config_model.py CORE/orchestrator.py
echo "== pytest mirati =="
$PYT -q tests/test_task_queue.py tests/test_config_model.py tests/test_sysadmin_route.py tests/test_model_fit.py tests/test_auto_skill.py
echo "== gui smoke offscreen =="
QT_QPA_PLATFORM=offscreen timeout 6 $PY byte_swarmy_gui_3_original.py >/tmp/opencode/gui3_ci_smoke.out 2>&1 || true
if grep -q Traceback /tmp/opencode/gui3_ci_smoke.out; then
  echo "GUI smoke: TRACEBACK"
  tail -40 /tmp/opencode/gui3_ci_smoke.out
  exit 1
fi
echo "GUI smoke: OK (no Traceback)"
echo "== DONE =="
