# Regole progetto (per agenti)

## Regola resoconto (obbligatoria quando l'utente chiede resoconto/stato)
Domande trigger (includere anche queste): "Come usabilità a livello di lavoro quanto è autonomo in percentuale questo software?" / "Fammi un resoconto completo dal punto di vista di un senior enterprice per fare soldi"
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
- Per stabilità: fare **qualsiasi test utile/necessario** (unit, smoke, import, offscreen GUI, regressione) prima e dopo.
- Dopo verifica: commit atomico + push.
- Non toccare: `evals/cases.json`, scoring D2/D4, soglie termiche, `MAX_STEPS`, `WRITE_FIRST_*`, marker, harness.
- Non committare file sporchi/non familiari.

## Best practice sicurezza
- Sandbox: file/shell solo dentro `project/`; blocca path assoluti, traversal, symlink esterni.
- Fail-closed: se controllo/tool/bubblewrap fallisce, il comando **non parte**.
- Tool layer = autorità: non bypassare con prompt/config non sicure; mai credenziali in log o `CONFIG/`.
- Input/output LLM e tool: trattare come dati non fidati; validare path, nomi, JSON, comandi.
- Minimo privilegio: nessun sudo/curl/wget/ssh/nc/rm -rf/chmod indiscriminato; preferire API/tool dedicati.
- Ogni fix sicurezza: test/regressione + `tools/security_scan.py`.

## Best practice scrittura codice
- Patch piccole e leggibili; nomi chiari; niente astrazioni inutili.
- Preservare comportamento; se cambia, test prima e motivazione esplicita.
- Gestire errori in modo esplicito (fail-open solo dove è sicuro, altrimenti fail-closed).
- Niente duplicazione: estrarre helper solo se semplifica davvero.
- Tipi/strutture dati coerenti; niente side effect nascosti.
- Commenti solo dove il perché non è ovvio; no commenti rumorosi.
- Verifica minima obbligatoria: compile/lint/test mirati.

## Best practice interfaccia grafica
- UI non deve bloccare: task lunghi in worker/thread, aggiornamenti via segnali/timer.
- Non rompere flussi esistenti; preferire cambi incrementali e test offscreen/smoke.
- Stato visibile: errori/log/azioni utente comprensibili (no crash silenziosi).
- Accessibilità/leggibilità: testi chiari, contrasto, dimensioni coerenti, tooltip utili.
- Coerenza: riusare componenti/stili esistenti; evitare CSS/QSS duplicato.
- Sicurezza UX: conferma per azioni distruttive; non mostrare segreti/token; path chiari.

## Best practice clean code
- Funzioni piccole, un solo scopo; nomi descrittivi (no abbreviazioni criptiche).
- Evitare flag/parametri magici; usare costanti/config nominati.
- DRY con giudizio: condividere solo logica davvero comune.
- Early return per ridurre nesting; flusso lineare.
- Rimuovere codice morto/import inutili solo con verifica.
- Test leggibili: caso, atteso, perché fallisce.
- Refactor separato da feature/fix quando possibile.

## Best practice architecture code
- Separare responsabilità: UI / orchestrazione / tool / runtime / config.
- Dipendenze verso il basso: core non dipende da dettagli GUI.
- Confini chiari: API interne piccole, contratti espliciti, tipi/shape stabili.
- Stato centralizzato e tracciabile (no stato globale implicito).
- Fail-safe ai confini: valida input esterni, normalizza output interni.
- Estendibile per composizione (mixin/helper/moduli) prima di ereditarietà complessa.
- Misurare prima di ottimizzare; log/metriche nei punti critici.
