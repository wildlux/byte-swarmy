---
id: py-refactor
title: Python refactoring (rename, extract, typehints, async, modularize) (single file)
keywords: refactoring, refactor, rinomina, rename, estrai metodo, estrai funzione, extract method, extract function, funzione separata, validate_input, type hints, annotazioni, async, await, asincrono, modularize, moduli, separa, split, riuso, multi-file
---
# Recipe: refactoring (single file)

STEPS:
1. Leggi `project/main.py` **una volta sola**; preserva il comportamento.
2. Scegli UNA operazione dalla tabella.
3. EXTRACT: inserisci il nome esatto, sposta la logica reale, chiama la nuova funzione.
4. Scrivi subito il file completo con `write_file` (no loop di letture), poi `lint_code` e `run_test_suite`.
5. `done=true` solo dopo i test verdi; mai `not_tested`.

## OPERATION
| Task dice... | Operazione | Delta |
|---|---|---|
| rinomina, rename, symbol | RENAME | rinomina def e chiamata |
| estrai, extract, method, validate_input | EXTRACT | sposta la logica nella nuova funzione e chiamala |
| type hints, annotations, types | TYPEHINTS | annota parametri e return |
| async, await, asynchronous | ASYNC | `async def`, `await`, `asyncio.run(main())` |
| modularize, split, modules | MODULARIZE | due funzioni e due marker |

## TEMPLATE (schema, MAI copiare i `{{...}}`)
```python
def {{ NEW NAME }}({{ PARAMS }}):
    """{{ WHAT }}"""
    {{ BODY }}   # logica reale copiata dal sorgente
    return {{ RESULT }}
```

RULES:
- Un solo file: `project/main.py`. Output identico.
- Niente `pass`, `...`, `TODO` o `{{...}}` nel codice: la funzione estratta ha implementazione reale ed e' chiamata.
- EXTRACT: nome esatto richiesto dal task; mantieni i print originali.
- ASYNC: `async def` + `await` + `asyncio.run(main())`.
- MODULARIZE: due funzioni, due print, un `main()`.
- Stampa il marker solo se richiesto.
