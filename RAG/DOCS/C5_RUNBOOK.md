# C5 — Planner A/B runbook

## Vincolo
`tools/run_eval.py` esegue il worker direttamente (nessun orchestrator/planner). Quindi C5 **non** si misura con run_eval.

## Come misurare
- Set: >=10 task complessi che attivano decomposizione (multi-step / multi-file).
- A: `generic_planner.enabled=true` (baseline config).
- B: `generic_planner.enabled=false` (planner off) — stessa config/modello/profilo.
- Metrica: pass@1, attempts, tempo, fallback, regressioni. Nessuna regressione = ok.

## Toggle (config)
`CONFIG/config.toml` -> sezione planner/generic_planner `enabled`. (1 variabile).

## Nota
I 11 casi D2 sono single-task; il planner può non attivarsi. C5 richiede task orchestrati reali o harness dedicato.
