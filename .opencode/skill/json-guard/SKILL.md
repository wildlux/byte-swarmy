---
name: json-guard
description: Scrittura e controllo di JSON valido (struttura scelta dall'LLM ma sintatticamente corretta). Usa quando l'utente chiede di generare/validare JSON, o quando un modello produce JSON malformato.
---

# JSON Guard — JSON valido

## Regole (obbligatorie)
- Output = **un solo** oggetto/valore JSON, niente testo fuori.
- Virgolette doppie `"`, niente apici singoli, niente trailing comma.
- Niente concatenazione (`"a"+var+"b"`): usa **una** stringa; per variabili nel contenuto codice usa f-string dentro la stringa (`"def f(x):\n    return f\"hi {x}\""`).
- Newline/tab dentro stringhe come escape (`\n`, `\t`), non letterali rotti.
- Struttura scelta dall'LLM, ma chiavi/valori coerenti con lo schema richiesto.

## Schema (esempio tool-call)
```json
{"thought":"...","action":"write_file","args":["main.py","<codice completo>"],"done":false}
```

## Controllo rapido (stdlib)
```bash
python - <<'PY'
import json,sys,pathlib
p=pathlib.Path(sys.argv[1]); json.load(open(p)); print('OK')
PY file.json
# da stringa: python -c "import json; json.loads('''...'''); print('OK')"
```

## Recovery
- Errore parse: riscrivi l'intero JSON come unico oggetto, senza `+` tra stringhe.
