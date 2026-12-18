---
name: update-baseline
description: "Aggiornare baseline/golden di eval o test in byte-swarmy solo quando il cambiamento è intenzionale e misurato. Usa quando risultati attesi cambiano per motivo noto."
---

# Update baseline (byte-swarmy)

## Regola
Aggiorna baseline **solo** se la differenza è spiegata da una leva intenzionale. Mai per nascondere regressioni.

## Workflow
1. Riproduci su baseline corrente (log/JSON).
2. Applica la leva (1 sola), riesegui stessa misura.
3. Confronta delta: cosa è migliorato/regredito.
4. Se update necessario (es. snapshot atteso): aggiorna file baseline/golden minimo e documenta in `RAG/DOCS/TEST_D2_ATTEMPTS.md` (prima/dopo, commit, comando).
5. Verifica test mirati e nessuna regressione correlata.

## Vietato
- Cambiare `evals/cases.json`, scoring D2/D4, soglie, marker, MAX_STEPS, WRITE_FIRST_* come "baseline update".
