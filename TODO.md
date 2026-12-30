# TODO

## Chat (non fare ora)
- [ ] Mostrare messaggio di benvenuto in chat su cosa si può fare senza token/Ollama.
- [ ] Includere ~20 esempi cliccabili (demo) tipo Prismalux: prompt semplici per grafici e calcoli (matematica, fisica, chimica, astronomia, conversioni, ecc.).
- [ ] Click su esempio: sostituisce/inserisce il prompt nel campo input (o invia, da decidere) e il messaggio demo viene rimpiazzato/usato come avvio.
- [ ] Riferimento UI/behavior: Prismalux (controllare codice Prismalux per dettaglio demo).

## Agente autonomo (piano d'attacco, 1 leva alla volta)

### Assegnazione
- **Nemotron (test/evidence)**: riproduce fail/hang, raccoglie log/comandi/output, propone diagnosi minimale, non refactor cieco.
- **OpenCode (fix/refactor)**: applica fix piccoli con gate (`py_compile`/`pyflakes`/pytest mirato/`git diff --check`), commit atomici, no touch aree vietate.

### 1) Stabilità test (priorità alta) — Nemotron + OpenCode
- [ ] N1 (Nemotron): riprodurre e isolare 7 hang (timeout 45s): `tests/test_crud_file_manager.py`, `tests/test_distill_task.py`, `tests/test_keys.py`, `tests/test_plancia_tabs.py`, `tests/test_security_hardcore.py`, `tests/test_user_workflow.py`, `tests/test_worker_breaker_fallback.py` (comando, stack/ultimo test, causa probabile).
- [ ] O1 (OpenCode): fix hang uno per volta (solo con riproduzione), aggiungere timeout/skip mirato solo se giustificato.
- [x] O2 (OpenCode): fixati `test_diagnosis.py`, `test_oracle_gate.py` (bug tuple verify_runtime), `test_gen_grafici_data.py`+`test_gen_grafici_charts.py` (docstring modulo mancante), `test_labels_delete_sort.py` (header click non collegato).
- [x] N1/O1 parziale: riclassificati hang. Lenti-pass: `test_keys.py`, `test_security_hardcore.py`, `test_user_workflow.py`. Hang reali (timeout): `test_distill_task.py`, `test_worker_breaker_fallback.py`, `test_crud_file_manager.py`; `test_plancia_tabs.py` in verifica.
- [ ] Fix hang reali 1-per-1 (riproduzione + causa + patch).
- [ ] O2 (OpenCode): fix fail reali uno per volta, test prima/dopo.

### 2) Osservabilità/affidabilità runtime — OpenCode
- [ ] O3: slice osservabilità `CORE/tool_dispatch.py`/execute path (debug/error contestualizzato, fail-open solo dove sicuro).
- [ ] O4: slice osservabilità error-recovery `CORE/worker.py` (timeout/retry/loop-guard punti critici).
- [ ] O5: ridurre rumore log/sicurezza nei pannelli (separare “atteso/bloccato” da “errore reale”) senza rompere audit.

### 3) Sicurezza (evidence-driven) — Nemotron + OpenCode
- [ ] N3 (Nemotron): mappare i 3 eval reali (`GUI/chat_panel.py` 3 hit) + `CORE/external_benchmark.py` con input/contesto/rischio.
- [x] O6 parziale: limite lunghezza input eval chart/calc in `GUI/chat_panel.py` (py_compile+pyflakes).
- [ ] N4 (Nemotron): classificare subprocess/shell_true rimanenti ad alto rischio (non scanner).
- [ ] O7: sostituire shell/path rischiosi con API/argv sicure dove facile (1 leva).

### 4) Validazione autonomia — Nemotron
- [ ] N5: smoke end-to-end agente su task reali (comandi, esito, log, tempi).
- [ ] N6: report finale GO/NO-GO con numeri (pass/fail/hang, hit security aperti).

## Fatto (oggi)
- [x] Triage batch non-GUI (8 fail reali, 7 hang, 11 GUI/Qt non-batch)
- [x] Observability slice `CORE/tools.py`
- [x] Observability slice `CORE/worker.py`
- [x] Security triage iniziale `eval_exec/shell_true` (`docs/SECURITY_AUDIT_HITS.md`)
- [x] Fix test `tests/test_improvements_panel.py` (back_btn rimosso)
