---
name: parla-con
description: "Invia un task a un'altra sessione OpenCode quando l'utente dice «parla con <nome modello>»: risolve il sessionID e usa tools.opencode.session.prompt con il task generalizzato."
---

# Parla con un'altra sessione (OpenCode)

## Trigger
Usala solo quando l'utente chiede esplicitamente «parla con <nome modello>», «manda il task a <nome>» o «chiedi a <nome>». Non inviare messaggi ad altre sessioni di iniziativa.

## Flusso
1. **Risolvi il sessionID** di `<nome modello>` (accetta nome modello, agente o `ses_...`) con lookup read-only:
   ```bash
   .venv/bin/python tools/session_lookup.py --json "<nome>"
   ```
   Priorità: stessa `directory`, match su `model.id`/provider/titolo, sessione più recente. Se ci sono più candidati recenti ambigui, mostra la lista con `question` e non inviare alla cieca. Se non c'è match, elenca i modelli/sessioni disponibili e fermati.
2. **Cerca la firma** con `search({query:"tools.opencode.session.prompt"})` (Code Mode), poi invia con:
   `tools.opencode.session.prompt({sessionID, text, queue:false})`.
   Verifica `delivered: true`; se rifiuta, riporta l'errore reale senza simulare l'invio.
3. **Generalizza il task** in un prompt esecutore autonomo e autosufficiente (il destinatario NON vede questa conversazione):
   - Ruolo («Sei l'esecutore del task...»), repo/cwd e orchestratore.
   - Lettura preliminare di `docs/LLM_BOARD.md`/file indicati; aggiornamento blocco board `DOING`/`DONE` con commit.
   - Obiettivo a fasi e vincoli: file da non toccare, test/workspace eval intatti (mai modificarli per forzare PASS), niente hardcode, gate termico live se run live, 1 job live alla volta, commit atomici + push.
   - Gate misurabili, evidenze (path JSON/log, temperature prima/dopo, test mirati), deliverable e divieto di claim senza prova.
   - Mantieni i dettagli specifici del task utente (path, criteri, numeri); sostituisci identità/sessione/data con contesto generalizzato. Se il task è già strutturato, adattane solo destinatario e contesto.
4. **Chiusura**: riporta all'utente destinatario/sessionID, esito `delivered` e sintesi del task inviato. Niente polling: l'esito arriverà nel board/commit.

## Regole
- Un solo destinatario per invocazione; nessun invio multiplo senza richiesta.
- Mai includere segreti, token o credenziali nel testo.
- Messaggio conciso ma completo e verificabile.
