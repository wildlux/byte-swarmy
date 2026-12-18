---
name: Report
description: "Report bug/issue di opencode/byte-swarmy: raccogli diagnostica, contesto riproducibile e pubblica issue con gh (solo dopo conferma utente)."
---

# Report issue (byte-swarmy / opencode)

## Flusso
1. Conferma che è bug (non comportamento documentato).
2. Cerca duplicati: `gh issue list --repo anomalyco/opencode --state all --search "<kw>"` (o repo target).
3. Diagnostica minima: `opencode --version`, OS (`uname -a`), shell/term, modello/provider usato, plugin attivi, log rilevante (max ~40 righe, mai log intero).
4. Contesto: cosa volevi fare, atteso vs reale, passi riproduzione numerati, frequenza, workaround.
5. Redigi issue (Summary/Environment/Reproduction/Expected/Actual/Context). Non includere token/segreti/path privati.
6. Pubblica **solo dopo conferma utente**: scrivi body su file tmp e `gh issue create --title "<area>: <sintomo>" --body-file <file>`.

## Regole
- Mai pubblicare senza conferma; se `gh` non autenticato, consegna titolo+body pronti.
- Non inventare diagnostica: se comando fallisce scrivi `Unavailable: <motivo>`.
