# P0 Status (enterprise hardening)

## CI / gate
- Quick gate riproducibile: `bash scripts/ci_quick.sh`
- Copre: `py_compile`, `pyflakes`, pytest mirati, smoke GUI3 offscreen (no Traceback).
- Baseline 2026-12-30: PASS.

## Test (evidenza)
- Mirati refactor: verdi (task_queue/config_model/sysadmin_route/model_fit/auto_skill/re_tools/code_map/skill_executor/tool_readwrite).
- Batch non-GUI (174 file, no import Qt): **1357 passed, 16 failed, 3 skipped, 1 xfailed, 17 subtests**.
- Crasher/hang isolato: `tests/test_refactoring_live.py` (skip in batch headless).
- Suite completa `tests/`: **non verde** (segfault Qt/headless misto). Non usare come gate unico.

## Crash/hang triage
- `tests/test_refactoring_live.py`: integrazione pesante, hang/crash in batch headless → isolato con `pytest.mark.skip` (run manuale dedicato).
- Batch non-GUI 3 (file 101-120): crash senza summary durante run monolitico; bisect eseguito, crasher isolato.

## Osservabilità/logging (in corso)
- Micro-slice fatte (fail-open + debug log): `config_model`, `path_utils`, `model_fit`, `auto_skill`, `resilience`, `orchestrator`, `memory`.
- Da fare: slice mirate in `CORE/tools.py`, `CORE/worker.py` (solo punti critici), GUI callback.

## SLO / evidence minima (target P0)
- CI quick: 100% PASS su commit main.
- Smoke GUI3 offscreen: 0 traceback.
- Test mirati toccati da refactor: 100% PASS.
- Nessun hang in batch non-GUI standard (o test hang esplicitamente marcati/isolati).
- Ogni fix: hash commit + comando + risultato.
