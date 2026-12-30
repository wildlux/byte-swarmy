# TODO

## Chat (non fare ora)
- [ ] Mostrare messaggio di benvenuto in chat su cosa si può fare senza token/Ollama.
- [ ] Includere ~20 esempi cliccabili (demo) tipo Prismalux: prompt semplici per grafici e calcoli (matematica, fisica, chimica, astronomia, conversioni, ecc.).
- [ ] Click su esempio: sostituisce/inserisce il prompt nel campo input (o invia, da decidere) e il messaggio demo viene rimpiazzato/usato come avvio.
- [ ] Riferimento UI/behavior: Prismalux (controllare codice Prismalux per dettaglio demo).

## Agente autonomo (in corso)
- [ ] 1. Triage 16 test fail batch non-GUI (lista+cause reali)
- [ ] 2. Observability slice `CORE/tools.py` (fail-open/log debug, mirata)
- [ ] 3. Observability slice `CORE/worker.py` (fail-open/log debug, mirata)
- [ ] 4. Security triage `eval_exec`/`shell_true` (evidenza, no refactor cieco)
