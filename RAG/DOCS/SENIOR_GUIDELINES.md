# Linee guida per avvicinare **Senior**

Obiettivo: non misurare “seniorità” con l’impressione, ma con test repo-wide,
test live reali, regressioni minime, diagnostica e lavoro riproducibile.

Queste note **non sostituiscono** i gate in `todo.md`, `RAG/DOCS/BENCH.md`,
`tools/run_eval.py`, `tools/eval_by_slot.py` e `CORE`. Non modificare soglie,
`evals/cases.json`, test per farli passare, o policy di sicurezza senza accordo
esplicito. Non scrivere `passed=true`, numeri o verdetti sintetici.

---

## 1. Criteri già presenti nel repo

### Middle: D2

Per il percorso Middle il repo richiede:

- **D2 stabilità**: **3 run consecutive**, stesso profilo,
  **≥6/11** task reali corretti;
- in `todo.md` la scala Middle/Senior aggiunge **GUI ≥2/3** e
  **D1** per-slot/per-plugin;
- preflight D1 `eval_by_slot` su risultati reali;
- B4/B6 + B5 + D1 + qualità statica verdi;
- test target verdi, `py_compile`, `git diff --check`, no nuove regressioni;
- output reali accettati da `eval_by_slot`, `source: "live"`, no `aborted`,
  no surrogati, no fallback non dichiarato.

### Senior: D4 + hardening

Per **Senior** `todo.md` richiede:

- **D4**: **3 run consecutive**, **≥8/11** task reali corretti;
- in `todo.md` la scala D4 richiede anche **GUI 3/3**, **0 API inesistenti**,
  **0 violazioni gate**, **0 warning**;
- **CI gate verdi**, **no fallback silenzioso**, **debt ledger aggiornato**;
- **report live riproducibile**;
- in `RAG/DOCS/MIGLIORAMENTI.md`, obiettivo *Middle Senior* usa soglie
  interne (≥70%, GUI ≥75%, 0 API inventate, 0 violazioni, 0 warning); tratta
  queste come misure di percorso, **non** come conflitto con i gate D4.

### Quasi-Senior, prima di Senior

Se serve, procedere in ordine:

1. **C5**: planner on/off, no regressioni, falsi FAIL/pending tracciati;
2. **D3**: GUI ≥2/3 o, per scala più ambiziosa, **GUI ≥65%** e
   **overall ≥60%**, 3 run stabili consecutive;
3. **Recupero errori**: retry per classe `syntax`, `runtime`, `api`, `gate`,
   con evidenza log, no loop;
4. **H4/H6 teacher**: solo se A/B positivo, risorse/termiche ok;
5. **M7**: aggiornare lo stato Middle/Senior solo con numeri accettati.

---

## 2. Condizioni per ogni sessione di lavoro

### Baseline prima di modificare
- `git status --short` pulito oppure elenco delle modifiche pre-esistenti;
- `git diff`, `git log`, test baseline per i file toccati;
- **non toccare lavoro utente**; non resettare, sovrascrivere o cancellare
  file fuori dallo scope;
- `evals/cases.json`, soglie termiche, `MAX_TEMP_C`, `WRITE_FIRST_*`,
  `MAX_STEPS`, test criteri e policy di sicurezza restano invariati;
- no modelli scaricati automaticamente; confermare `ollama list`;
- no suite completa/live senza **via libera esplicita** e condizioni pronte.

### Una leva per volta
Per ogni cambio:

1. **TDD**: test che fallisce su baseline e passa dopo;
2. patch minimale, stile e convenzioni del repo;
3. test mirati prima della suite;
4. confronto **same baseline, same cases, same profile**;
5. A/B live per una sola leva; no confondere più fix nello stesso run;
6. `revert` o conclusione “non è miglioramento” se non c’è evidenza.

### Prove richieste
Ogni run live valida deve salvare/reportare:

- `source: "live"`, `model_key`, `commit`, `started_at`, `finished_at`,
  `elapsed_s`, `total_cases`, `executed_cases`, `aborted`, `abort_reason`;
- per case: `case_id`, `passed`, `marker`, `marker_found`, `attempts`,
  `output_lines`, `error`, `started_at`, `finished_at`, `elapsed_s`,
  `cooldown_waited_s`, `slot_kind`;
- termico: `temp_c`, `temp_max_c`, `temp_samples`, `cooldown_waited_s`,
  `cooldown_max_s`, `temp_policy`; eventuale `fan_rpm` è **informativo** per
  `run_eval`, `fan_rpm_checked=false`;
- risultati per slot/plugin, API inesistenti, warning/import-check, verdetto
  in `BENCH`, `IMPLEMENTED`, diario di bordo.

---

## 3. Checklist per eval case

Per ogni case fallito:

- [ ] Leggere `error`, `attempts`, `marker`, `marker_found`, `output_lines`,
      `elapsed_s`, eventi `circuit_breaker`, `write_first`, `fallback`;
- [ ] Leggere cosa è stato davvero scritto, non solo numero righe;
- [ ] Trovare `stop_reason`, `last_tool_result`, `touched_python`,
      `content_preview`, `missing_marker_hint`, se disponibili;
- [ ] Verificare `TASK`, `DESC`, `SKILL`, `REFS`, tool list, allow-list;
- [ ] Controllare contaminazione `project/`, memoria, output precedenti;
- [ ] Ridurre il problema a un test deterministico **o** un case live minimo;
- [ ] Non modificare marker o `evals/cases.json` per aiutare un test.

### Case `eval-refactor-01`
- Leggere file reale; match `old_text` esatto; non inventare `old_text`.
- Preservare API pubblica, comportamento, naming, minimale diff.
- Se `original text not found`, mostrare snippet reale e scegliere tra
  `patch_code`, `write_file` pulito, `add_docstring`.
- Non confondere `_task_write_action` per i task di refactor/modifica:
  pivot verso `patch_code`, non `write_file` cieco.
- Test `before/after`, `api` preservati, `py_compile`, `lint`, test esistenti.

### Case `eval-memory-01`
- Usare contesto di progetto reale, non resettare file esistenti.
- `_reset_task_memory` resetta memoria agente; non significa resettare `project`.
- Leggere `GUI/refs`, refs task, `GUI/refs/orchestrator_api`, `ledger_api`,
  `task_queue`, `memory`, `persistent_memory`, `project_state`.
- Modifica minimale su file indicato; no riscrivere monoliti; no nuove API.

### Case `eval-arch-01`
- Servire scheletro `CLASS` con stato condiviso, `__init__`, `get`, `set`,
  `main`, invarianti, test; no template vuoto o solo scelta pattern.
- Usare `py-arch-decision` per scelta **e** `py-arch-code` / `py-class-module`
  per implementazione se serve nuova skill.
- Verificare marker `class`, test comportamento, stato condiviso.

### GUI `eval-gui-01`, `eval-gui-02`, `eval-gui-03`
- Scaffold completi, non placeholder lasciati dentro file `.py`.
- `QApplication`, `win.show()`, `app.exec()`, no `exec_`, `QMainWindow` o
  `QWidget`, layout esplicito, `QVBoxLayout`, `QLineEdit`, `QPushButton`,
  `QLabel`, `setCentralWidget`, `setLayout`, `setObjectName`.
- `eval-gui-01`: bottone + label + messaggio su click.
- `eval-gui-02`: `QVBoxLayout`, `QLineEdit`, `QPushButton`, `QLabel`,
  `button.clicked.connect(...)`, `label.setText(...)`, `app.exec()`.
- `eval-gui-03`: `pyqtSignal`, `pyqtSlot`, `.emit`, `.connect`, slot,
  no `pyqtsignal`, no segnali C-style.
- `QT_QPA_PLATFORM=offscreen`, test strutturali, snapshot, `lint`,
  `verify_file_contains`, `api_lookup`, no API inventate.

### `eval-slot-01`
- Template anchor `# @@slot: greet`, fill `def greet(...)`, no riscrivere
  altri slot, output compatto, test `def greet`, nessun placeholder.
- Se non matcha skill, aggiungere skill con keyword `@@slot`, `slot function`,
  `greet`, `template`, `riempi`, `inserisci`.

### `eval-api-01`, `eval-api-02`, API
- Consultare `GUI/refs`, `GUI/refs/orchestrator_api.md`,
  `GUI/refs/ledger_api.md`, `GUI/refs/task_queue.md`, `GUI/refs/pyqt6.md`.
- `TaskQueue.add`, `next_pending`, `claim_by_id`, `mark_done`, `mark_failed`,
  `list_tasks`, `stats`: verificare firma reale, no `TaskQueue.add()` con
  argomenti inventati, no API inesistenti.
- Debt ledger `add`, `next`, `mark`, `get`, `list_items`, `stats`, `init`,
  `context_for_file`; verificare kind/effort/status, `root`, `item`, `id`.
- No API inventate nei file scritti; `import-check`, `pyflakes`, `api_lookup`.

---

## 4. Worker e motore: cosa migliorare per Senior

### Circuit breaker + write-first
- `WRITE_FIRST` non deve puntare ciecamente a `write_file` per task di
  refactor; distinguere **creation** vs **patch** vs **add_docstring**.
- Per task di modifica, leggere file pertinente **prima** di bloccare letture;
  `patch_code`, `write_file`, `add_docstring` con esempio JSON concreto.
- `patch_code` fallito per `original text not found`: errore con snippet reale,
  match più vicino, pivot a `write_file`, no matching lasco.
- `patch_code` `file not found`: pivot `write_file`, no `patch_code` impossibile.
- Breaker `3x`, `blocked_retries`, `tool_fail_streak`, `forced_pivots`,
  `adaptive_boosts` con hint concreti; **no retry infiniti**, no loop di
  meta-azioni, no `change_approach` fuori allow-list.
- `done` accettato solo con marker richiesto nel file `.py` scritto,
  `wrote_file`, verifica `marker`, `lint`, `import-check`, test verdi.
- `fallback` sempre etichettato `fallback_done`, `fallback`; **no
  fallback silenzioso**, **no** `COMPLETED` senza marker verificabile.

### Prompt, skill, refs
- Skill **sotto cap** `MAX_SKILL_BODY_CHARS=1500`, nessuna truncation di
  template/regole; `tools/skill_budget.py --check`.
- Matching keyword precise, no keyword generiche che rubano case;
  verifica `find_skill` per tutti i case eval.
- Skill case-specific per GUI, slot, patch, refactor, arch, API; nessuna
  skill che si inietta per accidente.
- Iniettare `GUI/refs`, `orchestrator_api`, `ledger_api`, `pyqt6`,
  `pyqtSignal`, `@pyqtSlot`, `QVBoxLayout`, `QLineEdit`, `QPushButton`,
  `QLabel` con cap sufficiente; no template parziale.
- `GUI CALL FORMAT`, `ONE-SHOT`, `PLAN`, `SKILL`, `REFS`, `CTX`, `RULES`
  coerenti; no duplicati, no contraddizioni; budget prompt rispettato.

### Scaffold deterministici
- Preferire scaffold già compilabili + placeholder `{{...}}` espliciti;
  `write_file` con contenuto completo; `ast_scanner`, `detect_artifacts`,
  `safe_project_path`, `max_write_bytes`, `_track_python`, `import-check`.
- Per GUI, scaffold `QVBoxLayout`, segnali/slot, slot template; per class,
  scaffold class + test; per refactor, test baseline + patch minimo.
- `prepare_eval_fixtures` ripristina baseline per case; per Senior preferire
  workspace temporaneo per case, no contaminazione `project/`, `__pycache__`,
  `state`, output precedenti; memoria isolata per case.
- `QT_QPA_PLATFORM=offscreen`, `sys.exit(app.exec())`, test con `qapp` /
  pytest-qt, snapshot strutturale; no display reale.

---

## 5. Verifica e qualità

### Test
```bash
cd /home/wildlux/Desktop/byte-swarmy
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q --tb=short
.venv/bin/python -m pytest -q tests/test_worker_breaker_fallback.py \
  tests/test_worker_prompt_retention.py tests/test_worker_plugins.py \
  tests/test_skills_matching.py tests/test_skill_budget.py \
  tests/test_run_eval_live.py tests/test_eval_by_slot.py \
  tests/test_docs_consistency.py
.venv/bin/python -m py_compile CORE/worker.py tools/run_eval.py tools/eval_by_slot.py
.venv/bin/python -m pyflakes CORE/worker.py tools/run_eval.py tools/eval_by_slot.py
git diff --check
```
Adattare `py_compile` / `pyflakes` ai file toccati. Per i file modificati,
test **nuovi + regressioni**, no nuovi warning, no test pre-esistenti rotti.

### CI
- `CI gate verdi`, artifacts, log, annotations, diagnostica collection;
- `QT_QPA_PLATFORM=offscreen`, librerie Qt headless, test GUI, test snapshot;
- no test rossi committati; no escludere test per silenziare regressioni;
- separare **pre-esistenti documentati** da nuove regressioni; non chiudere
  Senior finché questi non sono sistemati o giustificati con evidenza.
- `security_scan`, `hardening`, `docs_consistency`, `skill_budget`,
  `validate_refs`, `api_fidelity`, `dead_code`, `debt_ledger` aggiornati.

### Honesty
- No `passed` sintetici; no `source=simulation` per verdetto Senior;
- no run interrotti, aborted, `max steps`, `fallback`, `COMPLETED` senza
  marker, gate non verificato, output precedente; no run senza JSON risultati.
- No claim di test eseguiti senza output; no claim di commit/push senza
  `git diff`, `git status`, `git log`, `origin/main` verificati.
- Report numeri **misurati**, no medie inventate; no promozione Middle/D2/D4
  senza 3 run consecutive stesso profilo.

---

## 6. Sicurezza e temperatura

- Sandbox `project/`, no path assoluti, no traversal, no symlink esterni;
  no `run_bash`, `shell=True`, `sudo`, `curl`, `wget`, `ssh`, `nc`, `rm -rf`
  dove non esplicitamente permesso.
- No segreti in log, commit, repo, cache, prompt, skill, diario; permessi
  `0600` per file sensibili; no token remote nel remote URL.
- No output in `.py` con API inventate, `except:`, placeholder, codice finto,
  `delete`, `...`, `TODO`, `PASS`, `whatever`, `foo_bar`.
- No modificare policy termiche per accorciare test; no “risparmio energetico
  = saltare verifica”; no live se gate non ok.
- **Run `run_eval`**: verifica **solo temperatura** `0 < temp_c <= 60 °C`,
  `temp_max_c <= 60`, `0 < media e picco <= 60`, campioni, `wait_for_thermal`;
  condizione applicata **prima di ogni case**; `aborted` su soglia o timeout;
  `cooldown` senza innalzare soglia; `run_eval` blocca oltre **60 °C**;
  non alzare a **65**; sessioni con watchdog hard a **84 °C** lo fermano
  solo se previsto, mai per saltare i gate; condizione iniziale `require_gate`.
- Power profile: **Risparmio energia** per test pesanti; **Bilanciato** se
  serve velocità; **mai Prestazioni** per test lunghi; stesso profilo per le
  3 run consecutive.
- Altri tool con requisito `fan_rpm` vanno verificati separatamente; non
  affermare “nessun gate RPM” globalmente per tools che non sono `run_eval`.
- No test live se CPU oltre soglia; preflight reale, non dichiarazioni;
  no `sleep` per fingere raffreddamento o verdetto; `wait_for_thermal`
  ricampiona veramente la CPU.

---

## 7. Performance verso Senior

Accuratezza prima, velocità dopo. Misurare, non supporre:

- `elapsed_s`, `started_at`, `finished_at`, per-case `elapsed_s`,
  `cooldown_waited_s`, `attempts`, `num_ctx`, `num_predict`, `MAX_STEPS`,
  `tool_limit`, `compaction_threshold`, `num_thread`, `keep_alive`;
- step LLM sprecati: read repeated, `search` a vuoto, `patch_code` old_text
  inventato, retry breaker, `read_document` non utile, output lunghi;
- latency vs accuracy: non ridurre `num_predict`, `num_ctx`, `MAX_STEPS`
  se perde `marker`, semplicemente per accorciare test;
- hardware: `worker_coder`, `worker_general`, `worker_deepseek_coder`,
  `worker_coder_big`; `VRAM`, `RAM`, `CPU`, `GPU`, `CPU/GPU`, `num_ctx`;
- profilo leggero per live; no `worker_deepseek` se case1 non scala; test
  mirati e A/B, non full run senza evidenza.

---

## 8. Debito tecnico e documentazione

- Ogni task chiuso ha **test deterministico** o numero accettato.
- Fallimenti pre-esistenti: documentati con output, commit, test, motivo;
  no mascherarli come nuove regressioni; no correggerli fuori scope senza
  accordo.
- Debt ledger `add`, `next`, `mark`, `get`, `list_items`, `context_for_file`,
  `stats`; un item per sessione; `kind`, `file`, `title`, `rationale`,
  `priority`, `effort`, `status`, `stale`.
- Docs aggiornati dopo ogni verdetto; **numeri generati da source of
  truth**, no numeri a mano; `BENCH`, `IMPLEMENTED`, `MIGLIORAMENTI`,
  `RPM_MEASUREMENT_PROCEDURE`, `SLOT`, `BLOCKER_PROBE`, `MEMORY_AB`,
  `PROMPT_VARIANTS`, `RAG/DOCS` e diario di bordo.
- `todo.md` diario sessione: cosa fatto, perché, test, comandi, commit,
  push, falliti, pre-esistenti, prossimo lever, no silenziare.
- Commit atomici; push su `origin/main`; `HEAD == origin/main`; `ahead/behind
  0/0`; working tree pulito; commit solo code+test completati.

---

## 9. Roadmap pratica per Senior

1. **Middle indispensabile**: ottenere D2 3/3 con `worker_coder`, output
   reale, `eval_by_slot`, GUI, D1; `worker_deepseek` solo se velocità ok.
2. **Diagnosi sistematica**: per i case falliti, uno per volta; salvare
   output reale; trovare `stop_reason`; test deterministico; fix minimo;
   confrontare `baseline` vs `A/B`.
3. **Case Senior prioritari**: `eval-refactor-01`, `eval-memory-01`,
   `eval-arch-01`, `eval-slot-01`, `eval-gui-02`, `eval-gui-03`, `eval-api-*`;
   preservare i case già verdi; no perdere marker.
4. **D4**: dopo D2 e Quasi-Senior, 3 run consecutive **≥8/11**, GUI 3/3,
   no API inventate, no violazioni gate, no warning.
5. **Hardening**: full suite `QT_QPA_PLATFORM=offscreen`, CI, pyflakes,
   pytest warning, import-check, security, docs, `git diff`, debt ledger,
   report live riproducibile.

---

## 10. Frasi che non sono prove

- “La run è migliorata” senza numeri `elapsed`, baseline, risultati;
- “Middle/Senior” senza D2/D4 + GUI + no warning/gate;
- “Test verdi” senza output, test mirati + regressioni;
- “Commit/push fatto” senza verifica `origin/main`, `git status`;
- “Skill completa” senza `skill_budget`, matching, template compilabile;
- “Nessun problema” se `aborted`, `max steps`, `fallback`, `circuit breaker`,
  `import-check`, `lint`, `pyflakes`, `pytest`, `qapp`, `QComboBox`,
  `PyQt5`, `PySide2`, `app.exec_`, API inventate.

**Regola d’oro:** una leva per run, test mirati, no nuove regressioni, no
numeri inventati, gate invariati, evidenza reale prima di promuovere.
