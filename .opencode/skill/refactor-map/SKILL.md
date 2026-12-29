---
name: refactor-map
description: Mappa deterministica del codebase (file/simboli/import/riferimenti/connessioni Qt) in SQLite per pianificare refactoring GUI, cambio framework, cambio tool o rinomini multipli. Usa quando serve sapere "dove è usata" una funzione/variabile/classe prima di modificarla.
---

# Refactor Map — mappa prima, modifica dopo

Obiettivo: avere **una mappa unica** (snapshot SQLite) per fare query prima di
rinomini/spostamenti/cambi GUI-framework-tool.

## 1. Crea snapshot (una volta per stato codice)
```bash
.venv/bin/python tools/refactor_map.py scan --root . --out data/state/refactor_map.sqlite --notes "pre-refactor"
```
Output JSON: `snapshot_id`, conteggi `files/symbols/refs/qt_connections`.

## 2. Query prima di toccare codice
```bash
# dove è definito/usato un simbolo
.venv/bin/python tools/refactor_map.py query --db data/state/refactor_map.sqlite --name _send_command

# simboli definiti in un file
.venv/bin/python tools/refactor_map.py query --db data/state/refactor_map.sqlite --file GUI/cc_shell.py

# riepilogo
.venv/bin/python tools/refactor_map.py summary --db data/state/refactor_map.sqlite
```

## 3. Regole
- **Scan prima, edit dopo**: nessun rename multiplo senza query su simbolo/file.
- Per GUI Qt controlla anche `qt_connections` (segnale/slot collegati per nome).
- Per cambio framework/tool: cerca simboli/import del vecchio layer, poi mappa 1:1 verso il nuovo.
- Lo snapshot è per sicurezza: se il codice cambia, riesegui `scan` (nuovo snapshot).
- Il tool è deterministico (AST+testo), niente LLM.

## 4. Tabelle DB
`snapshots`, `files`, `symbols` (function/class/method), `imports`, `refs` (call/attr/attr_call), `qt_connections` (signal/slot/context).
