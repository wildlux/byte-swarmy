#!/usr/bin/env bash
set -euo pipefail

# Uso: scripts/task_gate.sh <file1.py> [file2.py ...] -- <pytest args...>
# Esegue gate standard: py_compile + pyflakes + pytest mirato + git diff --check.
# Report compatto (evidence) per loop task->test->fix.

if [ "$#" -lt 1 ]; then
  echo "Uso: $0 <file.py> [file.py ...] -- <pytest-args...>" >&2
  exit 2
fi

FILES=()
PYTEST_ARGS=()
seen_dash=0
for arg in "$@"; do
  if [ "$arg" = "--" ]; then seen_dash=1; continue; fi
  if [ "$seen_dash" -eq 0 ]; then FILES+=("$arg"); else PYTEST_ARGS+=("$arg"); fi
done

if [ "${#FILES[@]}" -eq 0 ]; then
  echo "ERRORE: nessun file python indicato" >&2
  exit 2
fi
if [ "${#PYTEST_ARGS[@]}" -eq 0 ]; then
  echo "ERRORE: nessun argomento pytest (usa -- ...)" >&2
  exit 2
fi

echo "== TASK GATE =="
echo "FILES: ${FILES[*]}"
echo "PYTEST: ${PYTEST_ARGS[*]}"

echo "[1/4] py_compile"
python -m py_compile "${FILES[@]}"
echo "OK py_compile"

echo "[2/4] pyflakes"
.venv/bin/pyflakes "${FILES[@]}"
echo "OK pyflakes"

echo "[3/4] pytest"
.venv/bin/python -m pytest -q "${PYTEST_ARGS[@]}"

echo "[4/4] git diff --check"
git diff --check
echo "OK git diff --check"

echo "== GATE PASS =="
