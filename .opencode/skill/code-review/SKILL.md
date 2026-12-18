---
name: code-review
description: "Review diff/PR byte-swarmy contro convenzioni progetto, gate e rischi comuni (safety, eval, GUI, test). Usalo prima di commit/PR."
---

# Code review (byte-swarmy)

## Scope
- Identifica diff: `git diff --stat` / `git diff master...HEAD`.
- Esegui sempre: Security/safety, Gate/test, Scope. Aggiungi checklist area toccata.

## Gate obbligatori (se toccati)
- Sicurezza: input/path/command controllati (`SAFETY/`, `run_bash` policy L0/L1/L2), no secret in log/commit.
- Eval/runner: non cambiare `evals/cases.json`, scoring D2/D4, soglie termiche, marker, MAX_STEPS, WRITE_FIRST_* senza misura esplicita.
- Test: `pytest -q --tb=no` mirato; non dichiarare PASS senza output.
- Python: pyflakes/compile sui file toccati; no hack silenziosi.

## Checklist rapida
- Diff piccolo e single-purpose; niente refactor non richiesto.
- Error handling esplicito; nessun fallback che finge successo.
- GUI PyQt: non bloccare thread UI; segnali/worker coerenti.
- Tool/worker: parse/contract robusto, nessuna regressione su path/norm.
- Docs/report: numeri solo con evidenza (file/log/commit).

## Output
Note private per l'utente (non postare review su GitHub per conto suo). Cita file:line e rischio.
