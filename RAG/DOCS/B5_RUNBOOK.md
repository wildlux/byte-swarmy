# B5 — Runbook A/B prompt (offline prep / esecuzione live)

## Obiettivo
Chiudere "Middle pieni": delta misurato su >=10 task reali, 1 variabile.

## Set
- `evals/b5_ab_set.json` (11 casi marker, esclusi gate/clarify).

## Variante
- **A (baseline)**: config/prompt corrente (`worker_coder=qwen2.5-coder:3b`, profilo power-saver), `BSWARM_B5_NOTESTREPORT` non settato.
- **B (1 variabile, preparata)**: `BSWARM_B5_NOTESTREPORT=1` (aggiunge regola: no `test_report` / no file fuori task). Default OFF; nessun effetto su A.
  - Evidenza: in P1 api-02 il modello entrava in loop `test_report` (event store).
  - Codice: `CORE/worker.py::_b5_prompt_variant()` (solo se env=1).

Regola: 1 sola variabile A->B. Nessun cambio a scoring/soglie/casi/marker.

## Esecuzione (a freddo, gate termico)
```bash
# preflight
.venv/bin/python -c "from tools.run_eval import require_gate; print(require_gate(samples=3, interval=0.1))"

# A (baseline)
.venv/bin/python tools/run_eval.py --live --model-key worker_coder \
  --cases evals/cases.json --only-case eval-gui-01 --only-case eval-gui-02 \
  --only-case eval-minimal-01 --only-case eval-minimal-02 --only-case eval-refactor-01 \
  --only-case eval-api-01 --only-case eval-api-02 --only-case eval-arch-01 \
  --only-case eval-memory-01 --only-case eval-gui-03 --only-case eval-slot-01 \
  --results data/state/b5_A.json

# applica SOLO la variabile B, poi:
BSWARM_B5_NOTESTREPORT=1 .venv/bin/python tools/run_eval.py --live --model-key worker_coder \
  (... stessi --only-case ...) --results data/state/b5_B.json

# confronto
.venv/bin/python tools/ab_prompt_eval.py --base data/state/b5_A.json --cand data/state/b5_B.json
```

## Criterio promozione
- promuovi B solo se `delta >= +10pp` E nessuna regressione grave (nessun caso A-passato diventa fail, nessuna regressione GUI).
- altrimenti ripristina B -> A.

## Output da salvare
- `data/state/b5_A.json`, `data/state/b5_B.json`, output `ab_prompt_eval.py`
- append in `RAG/DOCS/TEST_D2_ATTEMPTS.md` + `BENCH.md`
