# Regole progetto (per agenti)

## Regola resoconto (obbligatoria quando l'utente chiede resoconto/stato)
- Rispondere con **poche parole**.
- Dare **numeri importanti** (HEAD, test/gate, conteggi).
- Dire cosa è **fatto** e cosa **manca**.
- Dare **percentuale**.
- Usare **emoji**.
- Mostrare **tabella** con totali **fatte/mancano** divise per complessità: 🟢 Facile / 🟡 Media / 🔴 Complessa.

Formato tabella:
| Complessità | ✅ Fatte | ⏳ Mancano | Note |
|---|---:|---:|---|
| 🟢 Facile | N | N | ... |
| 🟡 Media | N | N | ... |
| 🔴 Complessa | N | N | ... |
| **Totale** | **N** | **N** | **HEAD ...** |

Riga finale: **%** meccanico ✅ / rischio ridotto 🛡️ / mancante ⏳.

## Regola refactoring
- Ordine: **prima 🟢 piccoli, poi 🟡 medi, poi 🔴 grandi**.
- **1 leva alla volta**; no claim senza output reale.
- **Test prima, poi refactoring** (soprattutto per task rischiosi/complessi).
- Gate: `py_compile` + `pyflakes` + `pytest` mirato + `git diff --check`.
- Dopo verifica: commit atomico + push.
- Non toccare: `evals/cases.json`, scoring D2/D4, soglie termiche, `MAX_STEPS`, `WRITE_FIRST_*`, marker, harness.
- Non committare file sporchi/non familiari.
