---
name: debt-ledger
description: Registro del debito tecnico di byte-swarmy (SQLite). Usa quando trovi un pezzo da rifattorizzare/ottimizzare, quando devi scegliere su cosa lavorare, o quando l'utente parla di refactoring, debito tecnico, ottimizzazioni da tracciare.
---

# Debt ledger (flusso)

`next` decide la coda, mai un'idea. Deterministico-first: API/CLI `CORE/debt_ledger.py` (no SQL libero). Verifica anti-stantio via `file_hash` (`stale` se file cambiato).

## Regole
1. **Registra solo con premessa misurata** (radiografia, numeri). Scrivi vincolo di verifica nel rationale.
2. **1 item per sessione** (stadiale).
3. **`next` decide**. Se `stale`: rileggi/aggiorna prima di lavorare.
4. **Per-progetto**: `--root project/<nome>` (default = byte-swarmy).
5. **Parità GUI (Cycle 70)**: ogni funzione CLI/API deve avere controllo in `GUI/debt_ledger_panel.py`.
6. **Chiudi onesto**: `done` solo dopo verifica deterministica (py_compile+grep+diff+git status). Se worker fallisce: verdetto scritto, fallback deterministico documentato, item chiuso.

## CLI
```bash
D=".venv/bin/python -m CORE.debt_ledger"
$D add [--root project/<nome>] --kind refactor|optimization|test|docs --file <path> --title "..." --rationale "dati" [--priority 1|2|3] [--effort xs|s|m|l]
$D next [--root ...]
$D list [--root ...] [--status open|done|in_progress|stale]
$D mark <id> in_progress|done|open [--root ...]
$D done <id> [--root ...]
$D get <id> [--root ...]
$D context <file> [--root ...]   # simboli code_map
$D stats [--root ...]
```

## Ciclo sessione
1. `$D next` prende item.
2. Lavoro: LLM con `tools/swarm_refactor_session.py` (solo ventole attive) oppure fix meccanico documentato.
3. Verifica: `py_compile`, grep residui, `git diff`, `git status` clone.
4. `$D done <id>`.
5. Aggiorna docs (`RAG/DOCS/IMPLEMENTED.md`, `todo.md`, README versione).
6. Commit+push byte-swarmy.

GUI Plancia: stats/list/add/next/mark/context/refresh manuale (no timer).
