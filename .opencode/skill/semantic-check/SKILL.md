---
name: semantic-check
description: Controllo semantico deterministico di codice generato vs task (nome funzione richiesto, return reale, uso parametri/interpolazione, marker). Usa quando un test/fix passa il marker ma la semantica è sbagliata.
---

# Semantic Check — controllo semantico

## Quando
- Il file "sembra" giusto ma fallisce semanticamente (es. return senza interpolazione `{service}`).
- Prima di dichiarare done su task che chiedono funzione+return+comandi.

## Cosa verifica (deterministico)
- Funzione richiesta dal task esiste (`def nome(...)`).
- Se il task chiede return/ritorna: esiste `return` con valore.
- Se la funzione ha parametri e il task chiede stringa/comandi: il return usa il parametro (no stringa costante senza interpolazione).
- Marker richiesti presenti.

## Tool
```bash
python3 tools/semantic_check.py --file path/file.py \
  --task "Crea in main.py una funzione restart_and_check(service) che ritorna..." \
  --marker daemon-reload --json
```
Exit 0=OK, 1=FAIL. Nessuna modifica ai file.

## Router errore -> skill/tool (casistica)
```bash
python3 tools/error_hint.py --error "SyntaxError: ..." --json
```
Ritorna l'errore + skill/tool suggeriti (es. syntax -> py_compile/json-guard, semantica -> semantic_check).

## Regola
- FAIL = non dichiarare done; correggi nome/return/interpolazione, poi ricontrolla.
- Non cambiare test attesi per far passare il check.
