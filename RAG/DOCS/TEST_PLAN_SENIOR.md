# Test plan — Senior pieno (evidenza)

## Regole
- 1 leva per volta, misura prima/dopo, registro in `RAG/DOCS/TEST_D2_ATTEMPTS.md`.
- No modifiche a `evals/cases.json`, scoring D2/D4, soglie termiche, MAX_STEPS, WRITE_FIRST_*, marker.
- Gate live: `0 < temp_c/temp_max_c <= 60 °C`, `aborted=false`, `source=live`.
- Un solo runner alla volta.

## S2 — Gate deterministico (già verde)
- `bash tools/ci_gate.sh` (py_compile/pyflakes, validate evals JSON, pytest harness mirato, smoke bench_report).

## S3 — Fallback silenziosi
- ` .venv/bin/python tools/failure_digest.py --agent-id <id> --limit 200`
- Confronto pattern prima/dopo su run falliti (test_report_loop, import_check, unresolved_identifier, fallback_done).

## S5 — C5 robustezza
- Ripetizione C5 ON/OFF (`tools/run_c5_ab.py`) con gate termico.
- Pass: ON non peggiora OFF (no regressioni gravi), preferibile delta >=0.

## S6 — Sysadmin verticale
- Baseline: `tools/run_eval.py --live --model-key worker_coder --cases evals/sysadmin_cases.json`
- Leve candidate (una per volta): ref/comandi corretti, prompt hint sysadmin, fixture/chiarimento caso fallito (solo se non tocca scoring/marker).
- Target: migliorare da 7/10 senza regressioni; poi 3 run stabili.

## D2/D4 regressione
- Solo dopo leva runtime: 1 passata 11 casi mirata; se ok 1 catena completa (max 1) con Full riusata verde.
- D4: 3 run consecutivi >=8/11, GUI 3/3, 0 invented_api, 0 violazioni, 0 warning.

## Report
- Tabella + albero decisionale ASCII; artefatti path; verdetto.
