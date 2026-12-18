---
name: eval-slice
description: "Creare/gestire una slice piccola di eval (subset casi) per test rapidi e riproducibili in byte-swarmy. Usa per smoke test mirati senza toccare evals/cases.json."
---

# Eval slice (byte-swarmy)

## Uso
- Slice = subset di casi esistenti per misura rapida (non nuovo benchmark ufficiale).
- Non modificare `evals/cases.json`. Crea file separato (es. `evals/<nome>_slice.json`) o usa `--only-case`.

## Workflow
1. Scegli casi con marker/obiettivo chiaro; registra perché.
2. Esegui con gate termico: `tools/run_eval.py --live --model-key <key> --cases <slice.json> --results data/state/<out>.json`.
3. Confronta prima/dopo stessa slice, stesso profilo; salva JSON/log.
4. Riporta: passed/total, attempts, errori, abort termico. Nessun pass sintetico.

## Regole
- 1 leva per volta.
- Non promuovere a D2/D4 se slice diversa dai criteri ufficiali.
