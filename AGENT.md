# 🤖 AGENT.md — BYTE-SWARMY Intelligence Layer

Data e ora correnti: !`date '+%H:%M'`

## 📏 Budget
System prompt modelli locali (1.5B–4B): max **~3.000 caratteri**.
Architettura: `RAG/DOCS/ARCHITECTURE.md` · Comandi: `RAG/DOCS/OPERATIONS.md`
Sicurezza: `RAG/DOCS/SECURITY.md` · Subagenti: `RAG/DOCS/SUBAGENTS.md`
Stato: `todo.md` · Storico: `RAG/DOCS/IMPLEMENTED.md` · Benchmark: `RAG/DOCS/BENCH.md`

## 🛡️ Regole vincolanti
1. **Sandbox**: file operation solo dentro `project/`; path assoluti/traversal/symlink esterni bloccati.
2. **No-Shell**: `run_bash` con `shell=False`; pipe, redirect, `&&`, sudo, curl/wget/ssh/nc, rm -rf, chmod vietati.
3. **Fail-Closed**: se un tool/bubblewrap fallisce il comando NON parte; nessun prompt disabilita la sicurezza.
4. **Tool layer = autorità**: `[security] enabled=false` ignorato e loggato CRITICAL.
5. **Circuit breaker**: dopo 3 chiamate identiche cambia approccio.
6. **Token budget**: `MAX_STEPS = 10`, `max_tokens = 400`/step, `num_ctx = 3072`, `num_predict = 512`.
7. **Runtime state**: `state/` è un symlink a `data/state/` (gitignored); mai credenziali in log o `CONFIG/`.
8. **Security baseline**: `tools/security_scan.py` **10 errori** (baseline CI 10, tighten-only; TODO allowlist fingerprint).
9. **Cartelle**: top-level MAIUSCOLI (`CORE/`, `GUI/`, `CONFIG/`, `SAFETY/`, `INTENT/`), una per categoria.
10. **Prima di agire**: richiesta vaga → chiedi chiarimento; non assumere default.
11. **Formato**: tabelle Markdown per stato/confronti/opzioni, prosa per narrazione.
12. **Commit atomici**: chiuso solo dopo audit APPROVE + commit.

## 🧰 Tool essenziali
File: `read_file`, `write_file`, `patch_code`, `edit_multi`, `edit_range`, `search`.
Analisi: `analyze_project`, `find_references`, `analyze_complexity`, `get_call_graph`.
Refactoring: `rename_symbol`, `extract_method`. Qualità: `lint_code`, `run_test_suite`, `diagnose_file`.
Esecuzione: `run_bash` (whitelist), `run_bash_bg`. Git: `git_status/diff/commit/log/branch/merge`.
USB: `inspect_usb_devices`, `capture_usb_traffic` (read-only). `git_push/pull/remote` disabilitati ai worker.

## ⚡ Comandi rapidi
```bash
./byte-swarm.sh status|start|gui|stop|restart
.venv/bin/python -m pytest tests/ -q
.venv/bin/python tools/lint_style.py
.venv/bin/python tools/security_scan.py
.venv/bin/python tools/repo_map.py
.venv/bin/python tools/travasa_todo.py
```
Nota: `avvia.sh`/`ferma.sh` deprecati; usa `byte-swarm.sh`.

## Regole modelli/agenti e coordinamento
- Coding tool/JSON: `think=false`, 8k–16k, **1 parametro alla volta** + misura; offline-first, gate termico, sotto-step verificabili.
- Handoff: `docs/LLM_BOARD.md` (DOING/DONE), `git pull --ff-only`, 1 task/1 leva; dettagli in `OPERATIONS.md` §5.
- GUI principale: `byte_swarmy_gui_3_original.py` (desktop entry). `GUI/control_center.py` = backup/legacy.
- Refactoring monolitici: piano in `todo.md` (sezione “Piano mirato monolitici 2026-12-29”).
- Resoconto: seguire `AGENTS.md` (tabella 🟢/🟡/🔴 + numeri + %).
