# Skill: json-step-format

## Quando usarla
Quando il modello sbaglia formato JSON o sequenza step (max steps, argomenti errati).

## Regola
Rispondi SEMPRE con un solo JSON:
{"thought":"breve","action":"<tool>","args":[...],"done":false}

## Sequenza minima
1. Leggi/analizza (`read_file`/`list_files`/`search`)
2. Scrivi/modifica (`write_file` o `edit_file`/`patch_code`)
3. Verifica (`diagnose_file`/`run_tests`/`verify_file_contains`)
4. Chiudi: `{"thought":"done","action":"none","args":[],"done":true,"result":"..."}`

## Errori da evitare
- Niente testo fuori dal JSON.
- `action` deve essere un tool reale (no "tool", no nome inventato).
- `args` deve essere una lista.
- Dopo errore: cambia approccio, non ripetere stessa chiamata.
- Se serve aiuto formato: `action_template(action,args,thought,done,result)`.
