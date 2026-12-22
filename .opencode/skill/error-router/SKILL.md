---
name: error-router
description: Router deterministico errore→casistica→skill/tool. Usa quando c'è un errore (syntax, JSON, import, marker, return/semantica) per scegliere subito la skill/tool giusta.
---

# Error Router — errore -> skill/tool

## Quando
- C'è un errore di sintassi, JSON, import/nome indefinito, marker mancante, o semantica (return/pass/stampa/funzione sbagliata).

## Comando
```bash
python3 tools/error_hint.py --error "TESTO ERRORE" --json
python3 tools/error_hint.py --list
```

## Output
- `error` + `matches[]`: `casistica`, `skill`, `tool`, `why`.
- Nessun match = `NO_MATCH` (fallback manuale).

## Casistiche coperte
- syntax → json-guard/semantic-check + `py_compile`/`semantic_check.py`
- missing_return_or_semantic → semantic-check + `semantic_check.py`
- json_malformed → json-guard
- import_undefined → static-analyzer + `pyflakes`
- marker_missing → semantic-check

## Regola
- Non mascherare l'errore: mostra errore originale + suggerimento.
