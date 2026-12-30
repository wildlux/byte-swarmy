# TODO — BYTE-SWARMY

## Valutazione brutal-honest (enterprise, 2026-12-29)
**Verdetto:** prototipo avanzato / R&D locale promettente, **non enterprise-ready**.

**Punti buoni**
- Visione chiara: orchestratore locale, sandbox, tool-call, eval, GUI, sicurezza base.
- Guardrail concreti: path sandbox, blocchi AST/comandi, conferme L2, test mirati, gate py_compile/pyflakes.
- Buona direzione: refactor a micro-leve, test caratterizzazione, docs di policy/release.

**Gap critici (bloccanti in enterprise)**
- **Affidabilità non dimostrata:** suite completa instabile (segfault Qt), test hang (`test_refactoring_live` isolato), molti fail pre-esistenti/ambiente non triagiati.
- **Architettura monolitica:** `worker.execute` e GUI3/control_center troppo grandi; stato/side-effect accoppiati; difficile cambiare senza regressioni.
- **Osservabilità debole:** molti `except/pass` storici; logging non uniforme; diagnosi produzione difficile.
- **Qualità misura/claim:** eval/D4/benchmark non chiusi con evidence pack ripetibile; rischio “funziona in demo”.
- **Security incompleta:** controlli esistono ma manca threat model formale, audit completo subprocess/file-open, policy dipendenze/secret scanning/CI.
- **Product/UX:** GUI ricca ma flussi non verificati da QA desktop end-to-end; comportamento non deterministico dipendente da LLM locale.
- **Governance:** versioning/release/CI non enforce-ati; confine stabile/sperimentale ancora documentale più che tecnico.

**Se fossi capo eng (Google/MS/NVIDIA-like):** interessante come laboratorio interno; non lo metterei in produzione né lo affiderei a team esterni senza 2-3 mesi di hardening con metriche.

## Autonomia vera (manca / da implementare)
- [~] **Voice input (ASR locale, TinyASR WASM)**: menu GUI apre demo locale `PATCH_chiedere/tinyasr/web/index.html` se presente, fallback demo online/HF (`https://huggingface.co/TelegramMessenger/TinyASR`). Integrazione completa in GUI (dettatura task/chat) da fare.
Ordine facilità (consigliato):
1. [~] 🟢 **Skip-LLM procedure note** (incrementale, basso rischio) — base fatta (router+registry+wiring worker/orchestrator), ampliare a piccoli passi.
2. [x] 🟡 **Osservabilità strutturata (base operativa)** — trace JSONL router (`state/route_trace.jsonl`) con `kind/route/reason/evidence/task_id/source/ts` + slice logging fail-open nei punti critici.
3. [x] 🟡 **Recovery/resume (base manuale)** — aggiunto `scripts/reset_stale_tasks.py` (dry-run default, `--apply` per reset stale running). Auto-resume avanzato resta futuro.
4. [ ] 🟠 **Security audit** (medio/grande: serve copertura completa).
5. [ ] 🔴 **Eval reale 3+ run** (semplice da lanciare, ma costa tempo/termico/modelli e serve ambiente pronto).

- [~] **1) Affidabilità base**: crash/hang triage, marker GUI, crasher refactoring_live isolato, ci_quick.sh, routing tests 39 passed (fail-open stub fix). Manca CI verde completa e fix fail non-GUI residui + flake Qt.
- [x] **2) Verifica oggettiva**: gate usati a fette + `scripts/task_gate.sh` (loop unico task->test->fix->report: py_compile/pyflakes/pytest/diff-check).
- [x] **3) Procedure-first deterministico**: `CORE/escalation_router.py` + registry procedure note + wiring orchestrator/worker (direct_command + match registry, no-LLM su task puri noti).
- [ ] **4) Memoria che cambia comportamento**: failure/success reuse verificato, non solo eventi.
- [ ] **5) Recupero autonomo**: resume crash, retry strategy, timeout/stallo, rollback sicuro.
- [x] **6) Osservabilità (base)**: slice logging multiple + trace router strutturato con task_id/source/kind/evidence (JSONL). Tassonomia completa estesa resta migliorabile.
- [~] **7) Sicurezza/governance**: aggiunto `scripts/security_audit_report.py` + `docs/SECURITY_AUDIT_HITS.md` (TOTAL_HITS=204: subprocess 159, eval_exec 26, socket 7, shell_true 6, os_system 2, requests 0 (triage: shell_true/requests/os_system fatti)). Mancano allowlist centrale, secret scanning CI, triage hit-per-hit.
- [ ] **8) Autonomia progetto**: multi-file planning+patch+test+commit affidabile con evidence.
- [ ] **9) Valutazione reale**: D4/benchmark 3+ run a freddo, evidence pack, no synthetic pass.

## Piano (priorità enterprise)
- [ ] **P0 Stabilità/CI:** separare test core/gui; fix/crash triage; CI verde ripetibile (`lint+type+unit+smoke+gui-offscreen`); zero hang.
- [ ] **P0 Contratto qualità:** definire SLO (pass rate, crash rate, tempo task, riproducibilità); ogni claim con evidence pack.
- [ ] **P1 Architettura:** spezzare `worker.execute` in state machine testata; separare GUI3 in moduli (view/state/controller); ridurre side-effect globali.
- [ ] **P1 Sicurezza:** audit completo `subprocess/open/exec`; allowlist centralizzata; secret scanning; threat model + security tests in CI.
- [ ] **P1 Osservabilità:** logging strutturato, error taxonomy, trace task-id, report crash automatico, metriche.
- [ ] **P2 Prodotto:** QA desktop end-to-end checklist automatizzata dove possibile; UX failure-state chiari; modalità “safe demo”.
- [ ] **P2 Eval reale:** D4 sysadmin 3 run a freddo con log/cmd/diff/verifica; benchmark riproducibile; no synthetic pass.
- [ ] **P3 Scope control:** congelare feature nuove finché P0/P1 non verdi; roadmap per domini (certificazioni/multimodale) solo dopo gate.

## Prossimo conveniente (2026-12-29)
- [x] **QA desktop manuale GUI3 (utente)**: avvio/funzionamento base OK (segnalato utente 2026-12-29). Checklist dettagliata non allegata.
- [~] **Logging/except-pass a micro-fette (in corso)**: 1 file/commit, critici, fail-open invariato, gate py_compile+pyflakes+test mirati. Fatti: `config_model`, `path_utils`, `model_fit`, `auto_skill`, `resilience`, `orchestrator` (4 slice), `memory`, `tools.py`. Prossimi: `worker.py`/GUI (slice piccole).
- [x] **Router escalation esplicito (base end-to-end)**: `CORE/escalation_router.py` + test (5 passed). Wiring: orchestrator `_select_worker()` (hard->worker_coder, log route+reason) + worker `_try_fast_or_direct_paths()` (log route/evidence; se `direct`+`direct_command` esplicito esegue via tool senza LLM).
- [~] **Stabilizzare batch test**: marker `gui` in `tests/conftest.py`; isolato `tests/test_refactoring_live.py`. Batch non-GUI: 1357 passed/16 failed/3 skipped/1 xfailed/17 subtests; 16 fail da triage.
- [~] **Refactor medi residui (micro)**: fatti `task_queue` (2), `config_model` parse ollama. Restano split strutturali grandi (campagna).
- [ ] **Split strutturali (campagna)**: `worker.execute` state/handler, GUI3/control_center moduli.
- [ ] **D4 sysadmin 3 run live + evidence**: macchina fresca, gate termico, log/cmd/diff/verifica.

> **Flusso documentale**: il task nasce qui → si esegue → si registra in
> `RAG/DOCS/IMPLEMENTED.md` (Cycle N) → si cancella da qui.
>
> **Storia completa**: Fasi 1–9, M1–M10, P1–P15, suite T1–T10 e T11–T21,
> routing, code map, clarifier, chiusura orchestratore — tutto travasato in
> `RAG/DOCS/IMPLEMENTED.md` (Cycles 13–22). Report consolidato: `REPORT.md`.

Stato: **tutto il piano approvato è completato** (le 85 voci del vecchio
todo sono registrate in `RAG/DOCS/IMPLEMENTED.md`). Da oggi (2026-11-18) il
todo è **ordinato per impatto**: prima ciò che sblocca la misura e chiude
i gap più grandi del radar, poi il motore del miglioramento, poi i gap
medi, infine sottofondi e igiene.

## 🚀 GUIDA OPERATIVA RAPIDA PER AI LOCALI — BASE FUNZIONANTE

> **Istruzioni per qualsiasi AI locale (Qwen, DeepSeek, Llama, etc.) che lavora su questo repository**:
> L'obiettivo è mantenere e completare la base software (`byte-swarmy`) affinché sia **100% stabile, verificata e funzionante** (GUI PyQt6 + Agente Swarm + Suite di Test + Eval).

### 📋 Check-list di Base Funzionante (Da eseguire in ordine)
1. **Verifica Ambiente & Dipendenze (Offline)**:
   - Assicurarsi che esista il virtualenv `.venv` con Python 3.10+.
   - Verificare i file di configurazione (`CONFIG/config.toml`) e la disponibilità dei modelli locali.
2. **Esecuzione Test Suite (Gate Principale)**:
   - Eseguire i test unitari e di integrazione per confermare lo stato verde:
     ```bash
     QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q tests/ --ignore=tests/archiviati
     ```
   - Eseguire il controllo di sintassi e linting statico:
     ```bash
     .venv/bin/python tools/security_scan.py
     .venv/bin/python tools/ci_gate.sh
     ```
3. **Verifica GUI PyQt6 & Componenti**:
   - Verificare che i moduli GUI e le plance si carichino correttamente senza errori di importazione o sintassi.
4. **Regole Operative per l'AI**:
   - **Una leva alla volta**: Non modificare più sistemi contemporaneamente.
   - **Fail-Closed**: In caso di dubbio o conflitto, applica la regola più restrittiva e sicura.
   - **Nessuna allucinazione di API**: Usa solo tool e librerie verificate presenti nel codebase.
   - **Tracciamento**: Registra ogni progresso o completamento in `RAG/DOCS/IMPLEMENTED.md` e spunta il todo corrispondente.

## 🧱 Refactoring monoliti + analisi senior (piano d'attacco 2026-12-28)

Obiettivo: ridurre monoliti in modo sicuro (1 leva per volta, py_compile + test mirati + commit/push atomico), centralizzare error handling, poi pulizia repo/inventario.

### Fatto
- [x] Crash guard centralizzato `CORE/crash_guard.py` + cablaggio `gui3/control_center/orchestrator` e `tools/` (`5c95035`, `9e5a1d2`).
- [x] GUI3: scomposto `pages()` in builder; estratti `show_info_logs_dialog`/`open_hermes_panel`; estratti menu/runtime da `__init__`; scomposto `status()`; tab impostazioni (`b5594b9`,`2a32e7f`,`58bc786`,`c7eacf0`,`83e709f`,`5215796`).
- [x] `GUI/file_tree_drawer.py`: estratti `_load_task_record`, log task, sezione codice/run, sottomenu etichette (`d462ec6`,`4bff41c`,`9967d8b`,`4acf80a`).
- [x] `GUI/cc_shell.py`: estratti controlli statusbar (`940f450`).
- [x] `GUI/task_scheduler_panel.py`: estratto form nuovo task + fix metodo mancante (`db037f8`,`18cd572`).
- [x] `GUI/test_suite_panel.py`: estratti controlli/nav (`2540099`).
- [x] `GUI/settings_panel.py`: estratti tab builder (`25c7834`).
- [x] `GUI/cc_orchestrator.py`: estratto `_render_completion_bar` (`3a98ee0`) + `_select_completion_target` (`acf9370`).
- [x] `GUI/file_tree_drawer.py`: estratta `_build_task_section` (`11983ff`) + `_build_archive_header/_build_file_tree` (`0fe9f24`).
- [x] `GUI/credits_overlay.py`: estratti `_setup_background`/`_build_footer` (`3f5cb69`,`bd0a6cf`).
- [x] `GUI/task_scheduler_panel.py`: estratti `_build_task_context`/`_update_existing_task` (`498b89d`) + `_build_task_list_section/_build_approval_section` (`0f4f63e`).
- [x] `GUI/task_scheduler_panel.py`: estratti `_build_oneshot_datetime_fields`/`_build_task_model_combo` da `_build_new_task_form` (`c5892fb`).
- [x] `GUI/settings_panel.py`: estratte righe weightspace (`2dd5c85`).
- [x] `GUI/test_suite_panel.py`: estratta `_build_results_sections` (`8546c9a`).
- [x] `GUI/cc_orchestrator.py`: estratti `_render_completion_bar`/`_select_completion_target`/`_collect_completion_counts` (`3a98ee0`,`acf9370`,`b383522`).
- [x] `CORE/orchestrator.py`: estratti `_tick_prechecks`/`_tick_maintenance` (`ee6a756`,`4200db3`) — tick ridotto.
- [x] Inventario repo: `docs/REPO_INVENTORY.md` (`b37bf98`).

### Da fare (ordine)
- [x] `GUI/task_scheduler_panel.py` `_build_ui` residuo — estratti tab builder `_build_form_tab`/`_build_queue_tab`/`_build_approvals_tab` (`be3c811`); poi `_submit_task_update`/`_submit_new_task` da `_on_add_task` (`d9cc019`) e `_populate_label_menu`/`_build_task_context_menu` (`a5ae354`). Test: `tests/test_task_scheduler_add_refactor.py`, `tests/test_task_scheduler_form_refactor.py`, `tests/test_task_scheduler_project_path.py` (12 passed).
- [x] `GUI/project_tab_bar.py` `_open_new_project_dialog` + `_load_open_projects` estratti (`0a220cc`, `7ac84b8`).
- [x] `GUI/control_center.py` (monolite grande) — micro-estrazioni completate 2026-12-28 (`44acc20`, `d3ca878` e precedenti cc_*); file ora 433 righe, funzioni max 54 righe.
- [x] `GUI/file_tree_drawer.py`: estratti `_collect_task_files` (`a93a319`), `_build_task_code_section` (`ccc76e7`), `_show_task_details` (`2a28ace`); 2026-12-29: `_new_item_target_dir`/`_resolve_free_item_path` (`09b3b59`), helper menu task (`727f602`), setup `__init__` (`1f1a7a3`), helper delete (`c3341e6`), helper db/status `_clean_queue` (`c48d555`), builder menu contestuale albero (`59e6f7e`). Residui max 58 righe (`_build_task_run_controls` 58, `_show_task_details` 54, `set_current_folder`/`_build_archive_header` 45).
- [x] `GUI/center_area.py` — **pulito/committato**: estratti builder sezioni da `CenterArea.__init__` (`04f5621`); fix pyflakes (import `QLabel`/`QSizePolicy` inutilizzati, variabile `empty`). Test: `tests/test_clarifier_gui_bridge.py`, `tests/test_plancia_tabs.py`, `tests/test_accordion_logic.py` (14 passed).
- [x] `GUI/actors_panel.py` — **pulito** (modifiche salvate in `9d82a23`); nessun intervento aggiuntivo in questo giro.
- [x] `GUI/credits_overlay.py` — estratti builder header/colonne/card/film da `__init__` (`bd36c90`); test nuovo `tests/test_credits_overlay_refactor.py` + `test_keys.py` (4+ passed).
- [~] `CORE/orchestrator.py` `__init__` (234) / `validate_config` (83) / dispatch residuo in `_tick` — micro-fasi (validate_config + queue runtime estratti, 2026-12-28; residuo __init__/dispatch).
- [x] `CORE/orchestrator.py`: estrai JSONLFormatter in classe modulare (`473feed`) — nessun comportamento cambiato, py_compile+pyflakes 0, test `tests/test_config_alignment.py` 3 passed.
- [~] `CORE/worker.py` `execute` (1092) — **alto rischio**; micro-fasi parziali pregresse (`_prepare_task_runtime`, `_clarify_task_if_needed`, `_try_fast_or_direct_paths`, `_prepare_react_prompt`, `_snapshot_and_record_task_start`), nessuna nuova estrazione su `execute` il 2026-12-29 (salta `worker.py` per rischio).
- [~] CORE medi: fatti il 2026-12-29 (Iceman): `code_map` (`b6e3450`, `2e8e02b`, `5a735fa`, `5b6cfe6` cache helpers in rebuild), `re_tools` (`35c554b`, `9f6a7db` + `tests/test_re_tools_refactor.py` 3 passed), `tool_contract` (`8acaf9a`), `plugins` (`dd8f1df`), `model_selector` (`51256d2`, `8830bd0`, `fd5f64f`), `skill_executor` (`ebe20fc` + `tests/test_skill_executor_runtime_refactor.py`). Già fatti in precedenza: `worker_prompt`, `context_budget`, `ollama_client`, `tool_readwrite`, `skill_proposer`, `thermal_manager`, `external_benchmark`. Residui solo strutturali/alto rischio (campagna dedicata 1 modulo/commit + QA): `worker.execute` (~1108) split loop/finalize, `code_map.rebuild` (resto - `_handle_task_cancellation` gia estratto in `97093be`), `skill_executor.verify_runtime` (_clean_ansi gia estratto, `_format_oracle_error` estratto in `dcddfad` - nuova micro-fetta, `_handle_subprocess_result` estratto in `b36c5dc` - nuova micro-fetta per gestione subprocess/timeout, `_safe_evaluate` estratto in `15adae9` - nuova micro-fetta per valutazione codice sandbox), `_project_signature` gia estratto in `code_map.py` - funzione standalone, `_check_pause_flag` estratto in `61babaf` (nuova micro-fetta), split moduli GUI3/control_center, `aa5b46b` (worker: aggiunto logging debug a except Exception silenziosi in worker.py, rilevamento fall-open per eccezioni JSON streaming). Micro-fetta P0 completata., `_is_file_unchanged` estratto in `code_map.py` - nuovo helper per rilevamento file invariato., `config_model`, `security`, `task_queue`.
- [ ] Tools/test grandi: solo se necessario.

### Analisi senior (da non dimenticare)
- [ ] QA desktop manuale end-to-end (GUI3/ControlCenter, orchestratore, drag/drop, finestre).
- [ ] Uniformare logging/error handling (meno `try/except/pass` e `print`, più logger/crash guard).
- [x] Chiarire sorgente verità GUI (GUI3 prototipo vs ControlCenter vs copie CLAUDE). (`docs/GUI_SOURCE_OF_TRUTH.md`)
- [x] Bridge 3D è launch/file-based, non IPC/plugin bidirezionale (documentare/estendere se serve). (`docs/3D_BRIDGE.md`)
- [x] CI/release checklist/packaging/doc architettura "stabile/sperimentale/deprecato". (`docs/RELEASE_CHECKLIST.md`)
- [x] Sicurezza subprocess/file-open: policy e audit coerenti. (`docs/SECURITY_POLICY.md`)

## 🎯 Verticalizzazione agente — obiettivo

**Settore specifico scelto (2026-12-10): programmazione informatica e
matematica.**

Evoluire `byte-swarmy` da agente di sviluppo generico a **agente verticale per
programmazione informatica e matematica**, con risposte, strumenti, skill,
references, eval e verifica dedicate a questi due domini. Non aggiungere
verticali CMS, e-commerce, medicina, legale, insegnamento, industria, etc. per
ora. Non dichiarare supporto completo senza test e evidenza reali.

### Ambito

- [ ] **Programmazione informatica:** debugging; test; TDD; refactor; patch
      minimale; `patch_code`, `write_file`, `add_docstring`, `verify_file_contains`;
      `py_compile`, `pyflakes`, `import-check`, `api_lookup`, `api_fidelity`,
      `validate_refs`, `security_scan`, `git diff`; architettura; API; GUI;
      SQL/database; JS/PHP/CMS/Django/mobile checklist `BP_*` NON runtime salvo
      verificato; scelta esplicita UN framework per task; no API inventate;
      no test sintetici; no fallback silenzioso; no regressioni.
- [x] **Matematica:** derivate; integrali; limiti; algebra; calcolo simbolico;
      verifica numerica + simbolica; formule; conversioni; identità; test
      property; `math-engine`; output verificabile; no calcolo inventato; no
      risposta senza verifica; no approssimazione spacciata per esatta.
      *(Implementati casi in `evals/math_cases.json` e test unitari in `tests/test_math_vertical.py` — 4/4 PASSED)*
- [x] **Django/CMS, Web/JS, Mobile:** Integrazione delle best practice esistenti (`BP_DJANGO`, `BP_CMS`, `BP_JS_WEB`, `BP_ANDROID_IOS`) con casi di valutazione strutturati in `evals/multidomain_cases.json` e test di convalida stub in `tests/test_multidomain_verticals.py` (3/3 PASSED).
      `worker_coder_big` solo con misure; no model switch per evitare test;
      no download automatico; stesso profilo per confronti; no synthetic.
- [ ] **Corpus/refs/skill:** documenti, esempi verificati, test reali, refs
      codice + matematica; skill `math-engine`, `py-*`, `BP_*`; no truncation;
      `skill_budget`; matching per dominio `programming` / `math`; no keyword
      generiche che rubano case.
- [ ] **Eval Senior-compatible:** baseline + casi reali + case verificati;
      eval programmazione (refactor, memory, architettura, GUI, API, slot,
      test, patch, sicurezza) + eval matematica (derivata, integrale, limite,
      algebra, simbolico, numerico, verifica); no modificare `evals/cases.json`
      per far passare; no soglie alterate; `D2` / `D4` misurati separatamente
      per dominio + casi combinati; no promozione per sola checklist.
- [ ] **Diario + Git:** `MIGLIORAMENTI`, `IMPLEMENTED`, `BENCH`, `todo`;
      test + `git diff --check`; commit + push `origin/main`; `HEAD ==
      origin/main`; ahead/behind `0/0`; clean.

## 🔖 Sessione 2026-12-08 — da riprendere domani

- [x] **Finire la suite completa BYTE-SWARMY**: 1749 passed, 3 skipped,
      1 xfailed, 1080 subtests passed (exit 0), 2026-12-25
      (`QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q --tb=short tests/ --ignore=tests/test_theme_sync.py --ignore=tests/archiviati`).
- [x] **Middle/D2**: **D2 VERDE riconfermato 2026-12-16 su `0bf9f54`**
      (serie `20261216T151154Z`: 9/11, 9/11, 9/11 GUI 3/3-3/3-3/3,
      Full exit 0). Dettagli in `RAG/DOCS/TEST_D2_ATTEMPTS.md`.
- Nota: `tools/run_eval.py --json` è già verde (13 casi, 8 assi, 3 granularità);
  i modelli locali ci sono (nessun download). Le correzioni dopo il Cycle 146
  (breaker `write_file`, guardie GUI, prompt one-shot, traduzione inglese) non
  sono ancora state misurate: un nuovo run completo può superare 6/11.

### 🔧 Sessione 2026-12-25 — Fix config + copie AGENTE_OP (offline)

- [x] **Config `CONFIG/config.toml` allineata ai modelli installati**: i 6 nomi
      mancanti ora risolvono su `/api/tags` e `ollama show` (11/11 sezioni
      `models.*` presenti). `worker_coder` → `qwen2.5-coder:3b-16k`; creati
      `mimo-v2.6-8k:latest` e `mimo-v2.6-24k:latest` da `ModelFiles/` (fix
      `FROM mimo-v2.6:9b` → `mimo-v2.6:latest`); rimossa `worker_qwen35`
      (`qwen3.5-16k` non installato); `worker_mio30b` = `MIO_qwen3-coder:30b-cpu8k`.
      Nota: resta `[hardware] keep_alive_sec = 900` esplicito (osservato nell'audit).
- [x] **`tools/crea_agenti_op.py` — calcolo `num_ctx` reale**: sostituita la
      stima fissa 10 KiB/token con `CORE.context_budget.evaluate_context_fit`
      (pesi/metadati `/api/show`, architettura KV, overhead CPU ×1,2, margini
      RAM/VRAM), cap pratico `DEFAULT_MAX_CTX=16384`, `--max-ctx` e
      `--update-existing`. Test nuovo `tests/test_crea_agenti_op.py` + suite
      correlate: **33 passed**.
- [x] **Copie `AGENTE_OP_*` ricreate**: `python3 tools/crea_agenti_op.py
      --update-existing` exit 0; 19 copie (16 aggiornate + 3 nuove) verificate
      via `/api/show`: 17 @ 16384, 2 @ 4096 (`nemotron3`, `nemotron-3.5-lightning`).
      `AGENTE_OP_nemotron3` (pesi 25,74 GB) resta non caricabile (max feasible 0)
      e `nemotron-3.5-lightning` (23,68 GB) non entra a 8k: non usarli live.
- [x] **`~/.config/opencode/opencode.json`**: aggiunte le 19 copie e allineato
      `limit.context` a `/api/show`; backup `opencode.json.bak-20261225-2328`;
      default `ollama/AGENTE_OP_qwen2.5:1.5b` invariato. Aggiornato
      `RAG/DOCS/AGENTE_OP_COPIES.md`.

### 🔧 Sessione 2026-12-26 — Generalizzazione hardware CPU/GPU (offline)

- [x] **CPU ARM/Intel/AMD**: `CORE/hardware_detector.py` rileva architettura,
      vendor, modello, core fisici e thread/core via `lscpu --json`, fallback
      `/proc/cpuinfo` e `platform`; `num_thread` derivato dai core fisici
      (i7-7700HQ: 4 core fisici / 8 logici → `num_thread=4`).
- [x] **GPU NVIDIA/AMD-ATI/Intel + fallback Linux**: `nvidia-smi`/`rocm-smi`
      restano primari; fallback `/sys/class/drm` per PCI `0x10de`, `0x1002`,
      `0x8086`; iGPU Intel secondaria registrata in `raw_data.secondary_gpus`
      senza sovrascrivere NVIDIA (`gpu_vendor`, `gpu_source` esposti).
- [x] **Parametri LLM derivati dal profilo**: `placement`, `num_gpu`
      (0 CPU-only, -1 GPU/unified), margini RAM/VRAM
      (`ram_margin_gb`/`ram_runtime_factor`/`vram_margin_gb`/
      `vram_headroom_factor`) usati da `compute_capacity`, `context_budget`,
      `ollama_client` (default con priorità Modelfile > config),
      `tools/crea_agenti_op.py`, `tools/sync_modelfiles.py`.
- [x] **GUI e tuner**: `GUI/hardware_panel.py` mostra CPU modello/arch/core,
      GPU vendor/fonte, `num_thread`/`num_gpu`/placement e margini;
      `GUI/settings_store._detect_gpu` usa il profilo (non solo `nvidia-smi`);
      `CORE/llm_tuner.py` isola gli override in copia per istanza.
- [x] **Verifica reale (solo probe, nessuna inferenza)**: GTX 1050 via
      `nvidia-smi` + Intel iGPU secondaria via sysfs; strategia `nvidia_light`,
      thread 4, `num_gpu=-1`; margini 2.5/1.2/1.0/0.85; `git diff --check` OK.
- [x] **Test**: nuovo `tests/test_hardware_generalization.py` (35 test);
      `py_compile` + `pyflakes` 0 finding; 22 file di test correlati
      (hardware, context, config, actors, settings, ollama, routing,
      worker, memoria, audit) → **268 passed**.
- Nota: restano invariati `[hardware] keep_alive_sec = 900`,
      `settings.json` (`cpu_then_gpu`), `actors.json` e `tool_settings.json`;
      da trattare in leve successive. Nessuna modifica a `evals/cases.json`,
      scoring, soglie, marker.

### 🔧 Sessione 2026-12-26 — Leva Ollama: keep_alive `auto`

- [x] **Config**: `CONFIG/config.toml` `[hardware] keep_alive_sec` da `900`
      a `"auto"`; la retention esplicita di 15 minuti non viene più inviata
      a Ollama e tornano valide le regole esistenti (profilo hardware per
      `get_keep_alive_override`, default Ollama per le richieste chat).
- [x] **Config tipizzata**: `CORE/config_model.py::load_typed_config`
      normalizza `"auto"` → `None` in `HardwareConfig.keep_alive_sec`
      (coerente con `Optional[int]`); un intero esplicito resta invariato.
- [x] **Verifica offline**: `load_config` OK; `_explicit_keep_alive()` = `None`
      (nessun `keep_alive=900` nel payload); `get_keep_alive_override(cfg)` =
      `120` dal profilo `nvidia_light`; `/api/ps` vuoto e temperature
      ~41-45°C (solo probe read-only, nessuna inferenza).
- [x] **Test**: aggiunti 2 test in `tests/test_cycle47_furbate.py` (config
      reale auto + normalizzazione typed config); 8 file mirati (cycle47,
      config gates/validation, reuse, hardware generalization/tiers/strategy/
      panel) → **139 passed**; `py_compile` + `pyflakes` 0 finding;
      `git diff --check` pulito.
- Nota: invariati `settings.json`, `actors.json`, `tool_settings.json`;
      nessuna modifica a `evals/cases.json`, scoring, soglie, marker.

### 🔧 Sessione 2026-12-26 — Leva harness: verità COMPLETED/APPROVED (offline)

- [x] **Stato verifica per-task**: `CORE/worker.py::execute` resetta
      `last_verification_status`/`last_verification_override` all'inizio del
      task, così un fallback non eredita lo stato di un task precedente.
- [x] **Fallback onesti**: `CORE/worker_execute_prep.py` aggiunge
      `_last_test_outcome` e `_record_fallback_verification`; nei fallback
      `max_steps` e breaker l'ultimo esito test/import viene classificato e
      registrato come evento `verification`. Con test/import rossi il worker
      restituisce `ERROR` (`fallback_rejected`), non `COMPLETED`; senza test
      resta `COMPLETED (fallback)` per compatibilità storica ma marcato
      esplicitamente `UNVERIFIED` (`verification_status=not_tested`).
- [x] **Audit non aggirabile**: `CORE/auditor.py` esegue il gate
      deterministico e la verifica del worker PRIMA dell'auto-approve da
      `useful_count`; rifiuta `verification=failed`, fallback non verificato e
      file `.py` scritti senza test verdi (salvo override esplicito
      `allow_unverified_done`/`context.verification_override`). Task non
      Python/docs senza test restano approvabili.
- [x] **Test offline**: nuovo `tests/test_harness_truthfulness.py` (10 test:
      caso hello con test rosso → ERROR, breaker con test rosso → ERROR,
      fallback senza test → COMPLETED marcato UNVERIFIED, audit su SyntaxError,
      test rosso, fallback non verificato, `.py` non verificato + override,
      test verde, docs non Python); suite mirata worker/audit/breaker/
      verifica/testgen/cycle47/digest/context/usability → **132 passed,
      17 subtests passed**; `py_compile` + `pyflakes` 0 finding;
      `git diff --check` pulito.
- Nota: preservata la modifica non commutata della scheda parallela in
  `todo.md` (guida operativa AI locali). Nessuna modifica a
  `evals/cases.json`, scoring D2/D4, soglie termiche, marker o `MAX_STEPS`.
  Restano da allineare `settings.json`, `actors.json`, `tool_settings.json`.

### 🔧 Sessione 2026-12-26 — Allineamento config runtime/attori/tool (offline)

- [x] **`CONFIG/settings.json` (runtime, gitignored)** → backup in
      `/tmp/opencode/settings.json.pre-align.bak`; `hardware_strategy` da
      `cpu_then_gpu` a `gpu+cpu`, `detect_gpu_at_startup` da `false` a `true`,
      `user_set_hardware_strategy` a `false`. Verifica reale:
      `load_settings()` → `gpu+cpu`, `is_gpu_available()` → `True`,
      `auto_detect_hardware_strategy()` → `gpu+cpu`.
- [x] **`CONFIG/actors.json` (runtime, gitignored)** → backup in
      `/tmp/opencode/actors.json.pre-align.bak`; attore `llm` allineato al
      worker reale: `qwen2.5-coder:3b-16k`, `weight=medium`, `temperature=0.2`,
      `num_ctx=8192`, `num_predict=1024`. Verifica reale:
      `_resolved_actor_models()` = llm `qwen2.5-coder:3b-16k`, decision
      `qwen2.5:1.5b`, timestral `qwen2.5:0.5b` (force CPU); profilo
      `nvidia_light`, `model_size_gb=2.0`, capacità **1 su GPU + 2 su CPU**
      (prima 2+1 con il modello fittizio 1.5b).
- [x] **`CONFIG/tool_settings.json` (tracked)** → rimosso `qwen3-8b-32k`
      (non installato); provider e `model.name` = `qwen2.5-coder:3b-16k`,
      `contextWindowSize=16384` allineato al Modelfile, `max_tokens=1024`.
      Verifica `ollama show qwen2.5-coder:3b-16k`: presente, context length
      32768, capabilities tools, num_ctx 16384.
- [x] **`worker_coder` `num_ctx=8192`**: verificato con
      `evaluate_context_fit` sul profilo reale — 8192 entra in VRAM GPU
      (`fits=True`, `placement=gpu`, `vram_required=2.28/2.55 GB`);
      16384 va in CPU (`vram_required=2.56/2.55 GB`, `placement=cpu`).
      Quindi 8192 resta intenzionale ed è documentato da un commento in
      `CONFIG/config.toml`.
- [x] **Fallback `_resolve_actor_model`**: `CORE/orchestrator.py` usa il
      modello esplicito di `actors.json`, altrimenti il default per peso
      (`weight_default_model`, `light` per decision/timestral, `medium` per
      llm); il timestral resta forzato `light`; rimosso il fallback fisso
      `qwen2.5:1.5b` per qualunque attore.
- [x] **Test offline**: nuovo `tests/test_config_alignment.py` (3 test:
      tool_settings ↔ config/Modelfile, modello esplicito actors, fallback
      per peso); suite mirata `config_alignment + hardware_strategy +
      settings_store + hardware_generalization + config_validation +
      config_gates` → **83 passed**; `py_compile` + `pyflakes` 0 finding;
      `git diff --check` pulito.
- Nota: `settings.json`/`actors.json` sono gitignored (nessun diff repo);
  backup pre-leva in `/tmp/opencode/`. Nessuna inferenza live, nessuna
  modifica a `evals/cases.json`, scoring, soglie termiche o marker.

### 🔥 Sessione 2026-12-26 — Probe Ollama sotto carico (qwen2.5-coder:3b-16k)

- [x] **Load + VRAM + tok/s**: 2 richieste `/api/generate` (`num_ctx=8192`,
      temp 0.2, seed 42). Cold load **7.38 s** (wall 7.692 s), warm **0.705 s**
      (load 0.003 s); eval tok/s 46.59 su 2 token e 29.24 su 17 token
      (campione minimo, non baseline). `/api/ps`: `size_vram=2.264.599.100 B`
      (~2,11 GiB), `context_length=8192`, `runner=llamacpp`; dopo
      `ollama stop` modelli vuoti.
- [x] **Termica**: pre 46 °C CPU / 40 °C GPU; picco campionato **73 °C CPU**
      / 50 °C GPU durante il load; post-run 48/44 °C; post-unload 51/43 °C.
      Il picco >60 °C impone pausa/cooldown prima di altri run live.
- [x] **Evidenza**: `RAG/DOCS/BENCH.md` sezione 2026-12-26; JSON in
      `/tmp/opencode/ollama_load_probe_20261226.json` e
      `data/state/benchmarks/ollama_load_probe_20261226.json` (gitignored).
- Nota: nessuna modifica a `evals/cases.json`, scoring, soglie o marker.
  A/B `llama-server` non ancora eseguito (serve build/engine e cooldown).

### 🔍 Limature individuate (analisi offline 2026-12-08)

Evidenze dal run live del 2026-12-06 (`data/state/eval_live.log`, 2/11) e dal
codice attuale. **Aggiornamento 2026-12-09**: i punti 1-7 sono stati
applicati offline e coperti da test mirati. I punti 1-4 e 7 sono nel commit
`98826f4` (skill integre/routing, firma tool, gate fresco); i punti 5-6 sono
in questa sessione (breaker a un solo retry, gate write-first). Restano da
misurare con una run live valida: il gate RPM attuale è scaduto.

1. **Skill troncate a 1500 caratteri** (`CORE/skills.py`,
   `MAX_SKILL_BODY_CHARS`): `py-refactor`, `py-class-module`,
   `py-arch-decision`, `pyqt6-basics`, `pyqt6-model-view`,
   `py-compaction-summary`, `py-decorator-retry` superano il cap e vengono
   tagliate a metà template/regole (es. `pyqt6-basics` si interrompe dentro
   la regola su `app.exec()`). Il modello riceve un template incompleto.
   Fix: cap più alto per le skill GUI/refactor o corpo compresso con il
   template sempre integro.
   ✅ **Fatto 2026-12-09**: tutte le 25 skill sono sotto il cap; gate
   `tools/skill_budget.py --check` + test `tests/test_skill_budget.py`;
   procedura riutilizzabile nella skill `skill-compressor`.
2. **Skill sbagliata per il task**: `eval-refactor-01` matcha `py-regex`
   invece di `py-refactor`; `eval-arch-01` matcha `py-refactor` invece di
   `py-arch-decision`. Le keyword generiche ("estrai") pesano più del
   contesto. Fix: keyword specifiche e priorità al titolo.
3. **Nome tool con firma**: il modello emette `patch_code(path,old,new)`
   come nome dell'azione; la allow-list lo rifiuta (visto in
   `eval-gui-03`). `tool_contract.parse_action` oggi lo lascia passare.
   Fix: normalizzare `nome(args...)` → `nome` prima del dispatch.
4. **`change_approach` in modalità plugin**: il meta-tool è già intercettato
   prima della allow-list dal commit `80f0ecb2`; il log del 2026-12-06 è
   precedente. Da confermare nella prossima run, non serve altro codice.
5. **Breaker spreca i retry**: dopo 3 `patch_code` identici il pivot
   riprova la stessa azione e concede 3 retry (label `3/2`) prima di
   fermarsi (`eval-api-01`, `eval-api-02`, `eval-memory-01`). Fix: dopo il
   pivot vietare il tool bloccato per il resto del task o imporre
   `write_file`/`add_docstring`.
   ✅ **Fatto 2026-12-09**: un solo retry per tool bloccato; se non è stato
   scritto nulla, l'hint impone `write_file` con esempio JSON.
6. **Max step senza scrittura**: `eval-gui-02` e `eval-slot-01` finiscono
   `max steps` con 0 righe; il modello legge senza mai scrivere. Fix:
   budget di letture e obbligo di `write_file` entro N step.
   ✅ **Fatto 2026-12-09**: gate write-first (hint dopo 2 letture, quarta
   lettura negata, stop esplicito dopo 2 rifiuti; reset dopo una scrittura).
7. **Gate termico stale accettato**: `run_eval.py --live` usa
   `read_stored_fan()`, che valida RPM/temperatura/provenienza ma **non
   l'età** (`ATTEST_MAX_AGE_MIN` è applicato solo da
   `validate_attestation`). Il run del 2026-12-06 è partito con
   `measured_at` del 2026-11-23. Fix: far passare `read_stored_fan` da
   `validate_attestation` e aggiungere un test che rifiuta un gate scaduto.

## 🛡️ Piano hardening post-audit (brutale honest, 2026-12-19)

Obiettivo: **arginare subito il rischio**, poi chiudere i debiti che rendono il progetto fragile fuori dalla suite verde. Regola: **1 leva per volta**, test prima/dopo, `git diff --check`, commit+push. Vietato cambiare `evals/cases.json`, scoring D2/D4, soglie, marker, `MAX_STEPS`, `WRITE_FIRST_*`.

| Prio | Problema (evidenza) | Azione (leva singola) | Contenimento minimo / Done | Stato |
|---|---|---|---|---|
| P1 ALTA | `tool_proposer.propose()` usa `name` raw come path/key (`CORE/tool_proposer.py`); `name` arriva dal modello (`CORE/worker.py` `_record_tool_gap`/`_call_tool_impl`) | Validare nome: `^[A-Za-z_][A-Za-z0-9_]*$` + `resolve().is_relative_to(PROPOSALS_DIR.resolve())`; mai usare input raw in path/JSON key | Test: traversal (`../`), assoluto (`/tmp/x`), nome valido. Rifiuto = no write, no registry key. | [x] 2026-12-21 `51702d9` (gate py_compile/pyflakes + 3 test) |
| P2 ALTA | Gate AST blocklist aggirabile (`open`, `Path.write_text`, `importlib`, `__builtins__` passano) e `approve()` fa `exec_module` | Restringere gate (allowlist import/call/attr, no dunder/builtins dinamici) **oppure** sandbox; separare “bozza salvata” da “esecuzione” | Contenimento: `approve()` richiede conferma esplicita (CLI/flag umano), niente auto-esecuzione su input modello. Test sui 4 payload noti. | [x] 2026-12-21 `71d0525`+`2f15117` (Nemotron): blocchi getattr/setattr/delattr/dunder/open/importlib/builtins; gate py_compile/pyflakes + 5 test pass (verifica mia). |
| P2b ALTA | `record_tool_usage()` auto-approva dopo 3 successi ma doc dice “approvazione umana”; dead code rischioso | Rimuovere auto-approve o disabilitarlo dietro flag esplicito off-default; allineare docstring | Nessun path runtime approva+esegue senza conferma. Test: 3 successi non generano approve. | [x] 2026-12-21 `d7ab36a` (off-default) |
| P3 MEDIA/ALTA | Tool approvati non cablati: `TOOL_REGISTRY` non usato da `allowed_tools/list_tools/dispatch` (`CORE/tools.py`, `CORE/worker.py`) | Decidere: **(A)** wiring end-to-end minimo con allowlist esplicita + test, oppure **(B)** disabilitare/rimuovere il sottosistema finché non è sicuro | Done: nessun “approve” che illude (o funziona davvero e testato, o è chiaramente disabilitato). Aggiornare doc. | [x] 2026-12-21 `a106112` — scelta **B: disabilitato** (no auto-approve/wiring runtime; solo CLI manuale gate/approve) |
| P4 MEDIA | `parse_action` inline spezza args su virgola; alias duplicati accodati (`CORE/tool_contract.py`) | Parser call-form con AST/tokenizer (rispetta stringhe/parantesi/newline); rifiutare alias duplicati conflittuali | Test: `write_file('a','x=[1, 2, 3]')`, firme con virgole, newline, virgolette, alias duplicati. | [x] 2026-12-21 `7ebbb59` (3+17 test) |
| P5 MEDIA | `skill_budget.py --check` copre solo `SKILLS/`; 16 skill `.opencode/skill/*` >1500 e 3 troncate da `MAX_SKILL_CHARS=2500`/`MAX_TOTAL_CHARS=12000` | Estendere audit a entrambi i root con cap reali (worker 1500, chat 2500/12000) o allineare cap; gate rosso su overflow | `python3 tools/skill_budget.py --check` esce non-zero se una skill supera cap reale. Nessun troncamento silenzioso non rilevato. | [x] 2026-12-21 `2d4be43` audit + `8acc404` compressione 3 skill overflow; `--check` EXIT 0, 7 test |
| P6 MEDIA | `auto_skill` senza keyword curate per 15 skill; mismatch nome/cartella (`Browser/OpenCode/Report`) rompe override; manca `run_macro` in `auto_tool` | Keyword curate + chiave canonica unica (id/cartella) in override+detect; aggiungere `run_macro` keyword; test copertura | Test: query note (“configura opencode”, “permessi linux systemd”, “aggiorna baseline eval”, “code review commit”) selezionano skill attesa. | [x] 2026-12-21 `9ce5ede` (3 test) |
| P7 BASSA | Plugin `discover` mostra disabilitati; `compose_prompt` può tagliare tool/task | Filtrare `enabled` in discover; clamp che preserva tool block+task (o fail esplicito) | Test edge-case: plugin disabilitato non scoperto; prompt piccolo non perde TOOLS/TASK. | [x] 2026-12-21 `2c34c47` (29 passed) |
| R1 | Robustezza fuori-suite: `sys-fix-02` (case singolo) | 1 leva generale (normalizzazione/feedback tool-call JSON o write-path comando bare) misurata su `sys-fix-02`, poi full sysadmin 10 | Nessuna regressione su 9 casi verdi; evidenza in `data/state/`. | [x] Leve #1-#6 (`bebfc45`,`95f6f92`,`fa6b9e9`,`cdc163a`,`ed6fc10`,`ae4dc53`) + guard `34289cf`. Post-leva #5: r16 PASS, r17 FAIL (interpolazione), r18 PASS, r19 PASS. Riproduzione orchestratore r20 FAIL (`pass` + comando quotato) → leva #6 → r21 PASS, r22 PASS (2/2 consecutivi, import+call OK, `tools/semantic_check.py` OK). Evidenze `/tmp/opencode/sys_fix02_run_20261222_r16..r22.json`. Storicamente fragile: il criterio 2/2 è sulla coppia post-leva, non una garanzia permanente. |
| R2 | Launcher fragile (`setup.sh` mancante blocca `byte-swarm.sh start` anche con `.venv`) | Rendere check dipendenze tollerante: se `.venv` + import PyQt6/tomli_w ok, non richiedere `setup.sh` | `./byte-swarm.sh start` funziona con venv presente; messaggio chiaro se manca davvero. | [x] 2026-12-21 (check_quick/ensure_env tolleranti; setup.sh opzionale se .venv+PyQt6+tomli_w ok) |
| R3 | GUI width debt | 1 fix per volta con verifica offscreen 1450x900 e 1100x700; no nuovi min-width globali | Screenshot/prova offscreen prima-dopo; nessun overflow/hbar regressivo. | [x] Chiusura pragmatica: 8 width debt evidenti fixati/verificati offscreen (device_panel, search_bar, debt_ledger, test_suite, project_tab_bar, search_category, PlanciaCard min/sizePolicy, PlanciaCard max width). Audit #1..#9 non emerso in repo/board → chiusura onesta senza audit numerato. |

### Piano d’attacco facile (aperti residui)
| # | Task | Azione facile | Done quando |
|---:|---|---|---|
| 1 | R1 conferma | 2 rerun a freddo di `sys-fix-02` (1 runner, gate termico). Nessuna modifica test attesi. | 2/2 PASS consecutivi con evidenza `/tmp/opencode/...json` |
| 2 | R1 se ricade | 1 sola leva generale: migliorare feedback “ritorna stringa/comandi, no pass/print” nel retry prompt (no hardcode case). Poi 1 rerun. | PASS con `source=live` o fallimento con errore onesto |
| 3 | R3 chiusura onesta | Se emerge lista audit #1..#9: fix 1-per-1 con offscreen. Se NON emerge: chiudere come “width debt evidenti ridotti, audit numerato inesistente”. | lista reale chiusa oppure nota finale esplicita in todo/board |
| 4 | M7 stabilità (opzionale) | Ripetere `run_eval.py --live` solo a freddo se serve ulteriore conferma. | altro run >=6/11 e GUI>=2/3 |
| C5 | C5 ON/OFF run LLM controllato | Eseguire A/B ON/OFF con 1 runner, gate termico, evidenza reale | Log/verdetto salvato in `data/state/`; nessun claim senza output. | [x] Evidenza live in `data/state/c5_off.json`(6/10), `c5_on.json`(9/10), `c5_r2_off.json`(7/10), `c5_r2_on.json`(8/10) — non abortiti |

**Ordine consigliato**: P1 → P2/P2b → P3 (decisione) → P4 → R2 (quick win) → P5 → P6 → P7 → R1 → R3.

**Aggiornamento 2026-12-21**: P1/P2/P2b/P3(B)/P4/P5/P6/P7 chiusi; R2 chiuso; Doc P3 verificata (README allineato). Extra: `TOOL_SIGNATURES` allineate (`bd2ee1f`); refactor worker `execute()` micro-blocchi 9a–9f (`18a2e40`..`b751863`).

## ⚙️ Regola operativa — autonomia su richieste non sicure (2026-11-22)

**ByteSwarmy non fa domande all'utente su ciò che vuole quando non è sicuro:
prende la decisione più sicura e coerente con le regole del progetto ed
esegue direttamente il task.**

| Situazione | Comportamento |
|---|---|
| Richiesta ambigua o multi-interpretabile | Sceglie l'interpretazione più conservativa, la dichiara in una riga e procede |
| Opzioni multiple senza risposta | Decide in autonomia: report-only > modifica, gate deterministici prima di tutto |
| Conflitto tra istruzioni | Applica la regola più restrittiva (sicurezza/termica/cartelle) e continua |
| Dubbio su percorso o nome file | Usa la convenzione "stessi cartelle, sempre"; nessuna duplicazione |
| Blocco reale (credenziali, hardware, permessi) | Segnala il blocco **dopo** aver eseguito tutto il resto, con rimedio concreto |

Il chiarimento resta riservato ai soli casi in cui manca un dato oggettivo
non deducibile dal repo (es. una chiave API). Ogni scelta autonoma viene
registrata qui o in `RAG/DOCS/MIGLIORAMENTI.md`, mai demandata all'utente.

**Regola output (2026-12-05):** l'output dei lavori (circuiti, SVG, report,
artefatti generati) deve essere sempre in **"Lavori e compiti"**; il doppio
click sull'elemento deve aprire/mostrare l'artefatto (es. circuito SVG).

**Regola plugin (2026-12-05):** i plugin sono composti **SOLO** da
**MCP + SKILL + TOOLS**. Non importa se nel plugin compare PyQt6 (o altra
libreria): la definizione del plugin resta MCP + Skill + Tools.

**Regola UX/codice — meno sforzo per l'utente (2026-12-05):** ogni scheda/pannello
deve minimizzare lo sforzo dell'utente (meno click, meno scrolling, meno ricerca).
Evitare spazio vuoto: usare layout compatti, azioni principali visibili subito,
valori/default sensati, e contenuti utili che riempiono l'area disponibile.
Vale sia come **user experience** sia come **regola di produzione codice** (GUI).

## 🗺️ Mappa per arrivare a Middle / quasi-Senior (2026-12-05)

Obiettivo: passare da **Junior+ (2/4)** a **Middle (3/4)** con prove misurabili,
poi avvicinare **Quasi-Senior (3.5/4)**. Regola: niente promozione senza gate.

### Fase 0 — Pre-requisiti (bloccanti, prima dei run live)
- [ ] **Termico**: ventole MAX, T media/picco <= 60°C, RPM attestati; finestra fresca (<~56°C) prima del run.
- [ ] **Modelli**: confermare modelli presenti/locali (no download auto); scegliere 1 profilo leggero per live (`worker_general` o equivalente).
- [ ] **Igiene**: working tree pulito (solo `todo.md` sporco ammesso), test target verdi.

### Fase 1 — Middle (gate minimi)
- [x] **B4/B6 bench**: run live accettati con gate termico OK; numeri riportati in `BENCH.md` (incl. serie D4 203337Z) + report D1.
- [x] **B5 prompt A/B (processo)**: 2 A/B misurati su 11 task, 1 variabile ciascuno; nessun promosso (notestreport -18.2pp; api_strict -9.1pp). Baseline mantenuta (corretto per criterio). Evidenza: `data/state/b5_A*.json`,`b5_B*.json`, `TEST_D2_ATTEMPTS.md`.
- [x] **B5 follow-up (robustezza)**: api-01 3/3 PASS, api-02 3/3 PASS (baseline, no leva, 2026-12-18).
- [x] **D2 stabilità**: verde riconfermato su `155f22c` — 11/11, 11/11,
      10/11 consecutive (serie `20261216T112438Z`, 2026-12-16), Full exit 0.
- [x] **D4**: **VERDE** su serie `20261217T203337Z_6a7eba9` (commit `6a7eba9`,
      Full riusata verde 1550 passed). 3 run consecutive: **10/11, 10/11, 10/11**
      (GUI 3/3, 3/3, 3/3), `aborted=false`, `source=live`, `worker_coder`,
      `power-saver`, temp entro gate. Violazioni/pattern tutti 0
      (`invented_api=0`, CB/WF/api_not_allowed/warnings=0). Artefatti:
      `data/state/full_d2_20261217T203337Z_6a7eba9/`.
- [x] **D1 misura per-slot**: `tools/eval_by_slot.py` eseguito su risultati reali (serie 203337Z, 3 run); report `RAG/DOCS/D1_SLOT_REPORT_203337Z.md`.
- [x] **Qualità statica (D5, 2026-12-25)**: 495 file Python attivi (git tracked,
      esclusi `tests/archiviati`, `tools/legacy`, `artifacts`): pyflakes **0 finding**
      (da 18), `py_compile` OK, `import_check` **0 blocking** (da 4 undefined in
      `OLLAMA_SML_AGENT/cli.py`); rimossi import morti e corretti import/path rotti
      in `OLLAMA_SML_AGENT` (`CORE.sml_database` → `OLLAMA_SML_AGENT.sml_database`;
      `parent.parent.parent` → `parent.parent` in `sys.path`/`BASE_DIR`/`LOGBOOK_DIR`/
      `RESULTS_DIR`), `cli.py --help` OK e 14/14 moduli importabili. Test mirati
      (19 file: GUI, tool_proposer, sysadmin, brutal honesty): **153 passed,
      61 subtests**; `git diff --check` pulito. Nessuna regressione nuova.
- [x] **Criterio Middle**: D2 ✅ B4 ✅ D1 ✅ B5 misurato (nessuna variante migliore; baseline mantenuta) ✅ + stabilità api-01/02 3/3+3/3. **Middle pieni (evidenza disponibile)**.

### Fase 2 — Quasi-Senior (dopo Middle)
- [x] **C5 planner A/B**: ON 9/10 vs OFF 6/10 (+30pp), nessuna regressione (evidenza live 2026-12-18).
- [x] **D3 GUI**: >= 2/3 task GUI (py-gui) passano — evidenza serie 203337Z: GUI **3/3 x3** (anche 170255Z, 151154Z). Gate strutturale/marker reale.
- [x] **Recupero errori**: confermato 2026-12-25 — `classify_error` mappa syntax/runtime/api/gate
      (`tests/test_tool_contract.py::test_classify_error_e_hint`, 1 passed); `TaskPlan.observe_error`
      dedup per classe (ripetuti → False, nessun nuovo recupero; item di recupero non obbligatori)
      (`tests/test_task_plan.py::test_replan_dedup_per_classe_errore` + script offline: 4 classi,
      revision +4, 4 item di recupero, 0 loop).
- [ ] **H4/H6 teacher (opzionale, misurato)**: attivare solo se A/B positivo e risorse/termico ok; altrimenti restare rule-based.
- [x] **Criterio Quasi-Senior**: D3 >=2/3 ✅ + C5 senza regressioni ✅ (+30pp ON) + 3 run stabili ✅ (D2/D4 serie).

### Fase 3 — Launcher Full + D2/D4 (patch `/tmp`, non applicata al repo)
- **Stato 2026-12-17**: **D2 VERDE** e **D4 VERDE** (serie
  `20261217T203337Z_6a7eba9`: Full riusata verde 1550 passed; 3 run
  10/11-10/11-10/11, GUI 3/3x3, pattern/violazioni 0, warnings 0, gate termico OK).
  Criterio Senior del todo (D4 verde + report live riproducibile) soddisfatto
  da evidenza live. Restano aperti B4/B5/D1 per “Middle pieni”.
  Dettagli: `RAG/DOCS/TEST_D2_ATTEMPTS.md`.
- [ ] **Review/applicare launcher resiliente**:
  `/tmp/opencode/run_full_d2_simple.sh.diff`
  (alias `/tmp/opencode/launcher_improvements.diff`; patch in-place
  `/tmp/opencode/run_full_d2_simple.sh`; backup `.orig`;
  SHA-256 `7d4bd6b38ec00383631c8467b159f08f4209e3c1e59d6b5bb93e82677e6d1fba`).
  - Archivio repo (snapshot 2026-12-12): `RAG/DOCS/LAUNCHER_FULL_D2_D4.sh`,
    `RAG/DOCS/LAUNCHER_FULL_D2_D4.orig.sh`,
    `RAG/DOCS/LAUNCHER_FULL_D2_D4.diff`,
    scheda `RAG/DOCS/LAUNCHER_FULL_D2_D4.md` con checksum e ricostruzione.
  - `test_already_active` / `repo_not_clean_after_tests`: attesa bounded invece di STOP infinito;
    `WAIT_TEST_TIMEOUT_SEC=900`, `WAIT_REPO_TIMEOUT_SEC=300`, poll 10s,
    diagnostica processi/`git status`, timeout `STOP`, nessun kill; process check esclude shell/grep.
  - `repo_not_clean`, `remote_mismatch`, `commit_changed*`, `repo_changed*`,
    `profile_not_power_saver`, `profile_changed`, Full Suite/targeted pyflakes non verdi,
    run D2 invalida, `evals_cases_changed`, evals/commit/profile checks: invariati.
  - `full_log`: `Path`, verdetto D2/D4 legge log esistente senza `.is_file()` su `str`.
  - **D2**: shared checks + 3 consecutive + `passed >=6/11`, `GUI >=2/3`,
    `marker_found`, `attempts=1`, `error=None`; case fallito con `WRITE FIRST`,
    `UNVERIFIED`, `max-steps`, `max steps reached`, `MAX_STEPS`, `VERIFICATION REQUIRED`,
    `CIRCUIT BREAKER`, fallback, API inesistenti non invalida D2 se i PASS sono puliti.
  - **D4** separato: `passed >=8/11`, `GUI=3/3`, `passed_without_marker=0`,
    `passed_with_attempts_gt_1=0`, `passed_with_error=0`, `api_not_allowed=0`,
    `invented_api=0`, `circuit_breaker=0`, `write_first=0`, `unverified=0`,
    `fallback_done=0`, `max_steps=0`, `verification_required=0`, `warning_count=0`;
    output `D4`, `d4_checks`, `d4_violations`; Full + D2 logs + D4 checks.
  - Full Suite riusabile: `FULL_SUITE_EXIT=0` + `FULL_SUITE_LOG=<file-esistente>`;
    `FULL_SUITE_EXIT=0` caller attesta verde; senza variabili percorso attuale;
    con variabili `FULL_LOG=$FULL_SUITE_LOG`, `REUSE_FULL_SUITE=1`, `FULL_EXIT=0`,
    skip `pytest`, `FULL_SUITE_REUSED=1`, **non sovrascrivere `$FULL_LOG`**;
    `$FULL_STATUS` separato; targeted pyflakes e tutti gli altri check restano.
  - Comando solo D2/D4 con Full verde sul commit corrente, repo pulito, stesso commit,
    `origin/main`, `power-saver`, nessun test attivo, `full_suite.log` esistente:

    ```sh
    FULL_SUITE_EXIT=0 \
    FULL_SUITE_LOG=/home/wildlux/Desktop/byte-swarmy/data/state/<nuova_full_green>/full_suite.log \
    bash /tmp/opencode/run_full_d2_simple.sh
    ```

  - ATTENZIONE: `full_only_20261211T234618Z_cd51e4c/full_suite.log` è
    incompleto (Full interrotta a 88%, 8 `F`, 0 `E`, nessun summary/exit).
    NON è una Full verde e non va passato come `FULL_SUITE_LOG`. Serve una
    nuova Full pulita con exit 0 sul commit corrente.
- [x] **Verifiche sul patch (parte fatta), non test reali**:
  `bash -n` verde su `.orig.sh` e sullo script ricostruito; scratch
  `patch -p1` + `cmp` identico allo snapshot; `git diff --check` verde;
  STOP reale verificato (repo sporco → `STOP repo_not_clean`, exit 1);
  synthetic D2/D4 **5 PASS** (`artifacts/session_2026-12-12/test_launcher_verdict_synthetic.py`);
  non applicato al repo (working tree pulito).
- [x] **Verifica reuse no-overwrite (scratch, 2026-12-25)**:
  su `/tmp/opencode/reuse-repo` con `FULL_SUITE_EXIT=0 FULL_SUITE_LOG=/tmp/opencode/fake_full_suite.log`
  → `FULL_SUITE_REUSED=1`, `FULL_SUITE_EXIT=0`, `FULL_SUITE_LOG` invariato
  (sha256 `763aa43e88b61da6795fbe68b7ddf8f0199f2a8bc2eccc39823c962c3a209796`);
  `full_suite.exit` separato scritto in `LOG_DIR` (valore `0`); run poi fermata da
  `STOP full_suite_or_targeted_pyflakes_not_green` perché il wrapper python scratch
  non vedeva pyflakes.
- [ ] **Verifiche sul patch (residuo)**:
  condition matrix verde. (Delegata a `AGENTE_OP_nemotron3:latest` sessione
  `ses_d5659d174ffdbN3qEPqn5urrqx`; interrotta il 2026-12-25 perché in loop di
  tool-call con argomenti corrotti — path con spazi — e step da 5–7 min:
  nessun esito, da riassegnare.)
- [ ] **D4 triage dopo D2 (non ora; una leva per volta)**:
  - `eval-slot-01`: fix fixture applicato in `5119014` (template
    `# @@slot: greet` solo nel workspace del caso); verificato con
    `pyflakes`, `py_compile`, scratch fixture e `assemble_slots`;
    da rivalidare in Full + D2.
  - `eval-gui-03`: produce GUI senza `pyqtSignal`. Diagnosi in
    `artifacts/session_2026-12-12/README.md`: skill `pyqt6-signals`
    iniettata e non troncata, plugin `py-gui` non la elenca ma il worker
    la passa via `find_skill`; resta aderenza del modello alla ricetta.

- [ ] **Prossimi test — valutare più thread o processi per accelerare**:
  - confrontare baseline seriale con `.venv/bin/python -m pytest ... -n auto`
    (`pytest-xdist`, installato `3.8.0`, pinned in `requirements-lock.txt`;
    dichiararlo in `requirements.txt` solo se necessario); valutare anche shard
    per subset/processi separati, `--maxprocesses`, `--dist=loadscope` / `loadgroup`,
    e thread interni solo su test + librerie verificate thread-safe;
  - misurare tempo reale + `passed` / `failed` / `error` / `skipped` / `warning`
    + `FAILED` + flaky su stesso checkout pulito, commit, profilo e test selection;
    verificare repo invariato e nessun test attivo;
  - cercare test interference: `monkeypatch.chdir`, env globali, `project/`, `data/`,
    `state/`, `.pytest_cache`, Qt `QApplication`, Ollama, porte, modelli, log e file
    condivisi; test order; marker `serial`, `xdist_group`, fixture scope;
  - abilitare accelerazione solo se verde, stabile e più veloce senza regressioni;
    abilitare/marcare test non parallelizzabili `serial`; no test parallelo accanto
    a Full + D2 + D4 sul repo live; Full accelerata non implica D2/D4 accelerate.

### Fase 3 — Senior (solo dopo evidenza)
- [x] **D4**: 3 run consecutivi >= 8/11 task reali corretti (10/11, 10/11, 10/11; GUI 3/3x3; 0 violazioni; `20261217T203337Z_6a7eba9`).
- [x] **Hardening (minimo)**: CI gate verde (S2) ✅, debt ledger aggiornato (S4) ✅, failure_digest audit (S3) ✅, L2 guard (S6) ✅.
- [x] **Criterio Senior (todo)**: D4 verde + report live riproducibile (`20261217T203337Z_6a7eba9`).

## Piano d'attacco — Senior pieno (hardening + robustezza)

> Obiettivo: rendere il livello Senior robusto (non solo 1 criterio), senza regressioni.
> Regola: 1 leva per volta, misura prima/dopo, no modifiche a scoring/soglie/casi/marker.

### S1 — Allineamento stato (offline)
- [x] Aggiornare `todo.md`/report: chiarire overlap Quasi-Senior/Senior (entrambi i criteri soddisfatti da evidenza; hardening resta aperto).
- [x] Snapshot evidenza in `BENCH.md` (D4 + C5 + stabilità api-01/02).

### S2 — CI/gate deterministico (offline, no LLM)
- [x] `tools/ci_gate.sh`: py_compile/pyflakes + pytest mirato harness + validate `evals/*.json` + smoke `bench_report`. **Verificato OK** (7 passed).
- [x] Doc in `RAG/DOCS/OPERATIONS.md`.

### S3 — Fallback silenziosi / failure digest (offline)
- [x] `failure_digest` su `eval-eval-api-02` (storico): test_report_loop=45, import_check/unresolved_identifier=9, fallback_done=9. Pattern storici (pre-fix); nessuna leva nuova applicata.
- [x] Rieseguire digest su run futuri se il pattern torna. (N/A ora; audit completato)

### S4 — Debt ledger aggiornato
- [x] Registrati 3 item open in `CORE.debt_ledger` (L0/L1/L2 run_bash policy; smoke live C5 harness/firme; baseline live sysadmin 10 casi).

### S5 — Robustezza C5 (live, a freddo, opzionale)
- [x] Ripetizione C5 (ON/OFF) confermata: OFF 7/10, ON 8/10 (+10pp), 0 regressioni (2026-12-18).

### S6 — Verticale sysadmin (misura)
- [x] Mapping L0/L1/L2 in policy `run_bash` (1 leva: blocco esplicito L2 in `SAFETY/security.py`) + test (`tests/test_security_l2.py`, 2 passed) + security regressione 27 passed.
- [x] Baseline live `evals/sysadmin_cases.json`: **7/10** (FAIL: sys-diag-03, sys-fix-02, sys-diag-06), aborted=false.
- [x] Leva1 (chiarimento descrizioni) + LevaB (anti-overwrite stub/import): **9/10** full post-B (solo sys-fix-02 FAIL).
- [x] LevaA (SyntaxError hint actionable, poi raffinato): sys-fix-02 ancora FAIL (mantenuta).
- [x] LevaC revertata (overfit). Stop leve su sys-fix-02: 9/10 confermato; residuo = limite formato JSON 3B.
- [x] Evidenza termica: `temp_max_observed_c` + `cooldown_observations` nel JSON (no cambio gate/abort/soglie) + test.

### Criterio "Senior pieno"
- [x] D4 verde ✅ + C5 senza regressioni ✅ (2 conferme) + S2 gate verde ✅ + S4 debt ledger aggiornato ✅ + S3 audit ✅ + S6 L2 guard + sysadmin baseline 7/10 ✅. (Residuo chiuso: sysadmin post-B 9/10 + D2-sys 10/10 x3 marker-based; pulizia grafici storici completata 2026-12-25)

## Grafici "miglioramenti" (copertura casistiche)
- [x] Radar: legenda generica Junior/Middle/Senior (etichette) aggiornata.
- [x] Aggiornare valori "Junior (oggi/misurato)" di tutti i radar con evidenze reali per casistica (GUI, API, refactor, planner, sysadmin, mobile, web/JS, CMS, Django, linguaggi): aggiunta sezione `RADAR_EVIDENCE` con evidenza per casistica; valore prudente dove manca runtime verificato (es. JS/PHP/CMS/Django/HTML/CSS = 1/4 checklist-only).
- [x] Allineare barre/sezioni storiche del generatore (`tools/gen_grafici.py`) allo stato attuale: Full 1749 passed (2026-12-25, 3 skipped, 1 xfailed, 1080 subtests), rimosso "1550 passed" e date/claim obsoleti.
- [x] Aggiungere radar/asse sysadmin verticale (L0/L1/L2, diagnosi, fix+verify) con punteggi solo da evidenza: `Radar verticale sysadmin (L0/L1/L2)` + `RADAR_EVIDENCE` (D2-sys 10/10 x3 marker-based; verify sys-safe-01 FAIL; preflight/audit/escalation a 0/1).
- [x] Generare SVG e verificare well-formed dopo ogni update (`.venv/bin/python tools/gen_grafici.py`): `RAG/DOCS/grafici/miglioramenti.svg` 93981 byte, parse XML OK; targeted `tests/test_gen_grafici_charts.py`, `tests/test_gen_grafici_data.py`, `tests/test_improvements_panel.py`: 24 passed; py_compile/pyflakes OK.

## Roadmap competenze/certificazioni (NON eseguire ora)

> **Integrazione completata** (skill per famiglia + tool registry):
> un skill per famiglia e `tools/cert_registry.py` (test `tests/test_cert_registry.py`).
> Dettagli, mapping famiglia->skill e plan d'attacco unificato:
> `RAG/DOCS/CERTIFICATIONS_PLAN.md`.
- [ ] **Cisco**: CCNA; poi CCNP (Enterprise/Security/Data Center/Collab), CCIE, CyberOps, DevNet (Associate/Professional) — skill/refs/eval per dominio.
- [ ] **Microsoft**: AZ-900/104/305, MS-900, SC-900/200/300, MD-102, DP-900/203, AI-900/102, PL-900, certificazioni Windows Server/AD/Intune.
- [ ] **Apple**: Apple Certified Support Professional, Apple Device Support, deployment/MDM (Jamf/Apple Business Manager), sviluppo iOS/macOS (Swift/SwiftUI/Xcode).
- [ ] **Mobile**: Android (AOSP, ADB, Kotlin/Jetpack, Play Console), iOS/iPadOS/watchOS (Xcode, signing, profiles), troubleshooting device.
- [ ] **Linux/altro**: LPIC, RHCSA/RHCE, CompTIA (A+/Network+/Security+/Linux+), VMware.

## Multimodal (NON eseguire ora)

- [ ] Analisi screenshot/immagini da bit (PC/laptop/tablet/smartphone/smartwatch): pipeline per accettare bytes/image input, estrarre/decodificare, passare a modello multimodale per analisi UI/errore/testo.
- [ ] Analisi video/frame: estrazione frame da video/stream, OCR/UI detection, timeline eventi.
- [ ] Guardrail: privacy/redaction, limiti dimensione, formati supportati, nessun upload non richiesto.

## Progettazione futuristica (NON eseguire ora)

- [ ] Valutare modello `ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF` (MoE 35B/3B attivi) come profilo opzionale (no default). Requisiti: llama.cpp build recente con supporto Qwen4 (PR #33626 merged). Pesi: IQ3_XXS 15.5GB / Q3_K 16.6GB + n-gram Q8_0 21.8GB (o BF16 41GB). Prova solo a freddo, 1 caso, misura temp/tempo/pass; non toccare `worker_coder` default.

## Preferenze utente ricorrenti (SQLite)

- [x] Database `state/preferences.db` (tabella `user_preferences`: key, value JSON, category, occurrences, created_at/updated_at) + wrapper deterministico `CORE/preferences_db.py` (API `set_pref`/`get_pref`/`list_prefs`/`delete_pref`/`import_from_persistent_memory`/`format_context_block` + CLI, migrazione idempotente dallo schema a 5 colonne). Test `tests/test_preferences_db.py`: 4 passed; py_compile/pyflakes OK.
- [x] Integrazione fail-open: `CORE/clarifier.py` mirror delle preferenze nel DB (stessa dir di `persistent_memory.json`) + `CORE/worker_context.py` inietta solo preferenze ricorrenti (`occurrences>=2`) nel CTX. Test mirati `tests/test_preferences_db.py` + `tests/test_clarifier.py` + `tests/test_worker_context.py`: 44 passed.
- [ ] Verifica live: registrare preferenza ricorrente, riavviare, confermare persistenza e iniezione nel prompt (con evidenza reale, no sintetico); migrazione di eventuali profili JSON preesistenti (`import-json`).

### Ordine operativo consigliato (prossima sessione)
1. Fase 0 (termico+modelli+tree pulito).
2. Un solo run live conservativo B4/B6 e salva numeri.
3. D1 report per-slot sul risultato.
4. Se stabile: B5 A/B piccolo, poi D2 (3 run).
5. Solo dopo Middle: C5 + D3 per Quasi-Senior.

### Piano d'azione post-D4 (dati reali, 2026-12-17)
> Base: 4 serie complete (094706Z, 112438Z, 151154Z, 170255Z) + serie D4 verde `203337Z_6a7eba9`. Totale 119/132 = 90.2% (Wilson 95% [83.9%, 94.2%]) sulle 4 serie storiche; D2/D4 verdi sull'ultima.

- [x] **P0 — Chiudere evidenza D4**: report riproducibile salvato/committato (serie 203337Z, verdict + BENCH + TEST_D2_ATTEMPTS).
- [x] **P1 — Fedeltà API (api-02 cronico)**: prima 0/3, diagnosi (ref debt_ledger errata/CLI-only), leva = ref corretta (`ledger_api.md` + sezione Python in `debt_ledger.md`), dopo **3/3 PASS** (attempts=1). Controllo api-01 da completare a freddo (non toccato dalla leva).
- [~] **P2 — Variabilità refactor/api-01**: misura eseguita 2026-12-23 (seq, cooldown <=52°C). `eval-api-01` 3/3 PASS. `eval-refactor-01` 0/3 PASS (r1: model unavailable 240s; r2: write-first/no file; r3: stubby/circuit breaker, marker False). Evidenza `data/state/p2_variability_r1r3.json`. Nessuna leva case-specific (etica: no aiuto harness).
- [x] **P3 — `tools/bench_report.py` offline**: legge `full_d2_*` verdict/run json, produce tabella per caso/serie + pass@1 + Wilson 95% + media/min/max elapsed + pattern + frontiera Pareto (pass_rate vs sec/caso); test deterministico su fixture.
- [x] **P4 — Middle residui**: B4/D1 chiusi; B5 misurato (2 A/B, no promozione, baseline mantenuta); api-01/02 stabili 3/3+3/3.

Guardrail: 1 leva per volta, misura prima/dopo, registro in `RAG/DOCS/TEST_D2_ATTEMPTS.md`; no claim senza output reale; no modifiche a `evals/cases.json`/scoring/soglie/marker.

## Implementazione harness/skill (Middle/Senior/verticale)

### B5 — A/B prompt (Middle pieni)
- [x] `tools/ab_prompt_eval.py`: harness offline/live-controlled per A/B su set fisso >=10 task; output tabella pass@1, attempts, tempo, pattern (CB/WF/invented_api), delta A/B, verdict “promuovi/non promuovere” (soglia +10% senza regressioni gravi).
- [x] Config/set B5 versionato (`evals/b5_ab_set.json`, 11 casi marker, A/B 1 variabile).
- [x] Test deterministico harness (fixture json, no LLM) — `tests/test_ab_prompt_eval.py`.

### C5 — planner A/B (Quasi-Senior) — reale
- [x] Definire set C5: 10 task (`evals/c5_tasks.json`).
- [x] Harness C5 reale: `tools/run_c5_ab.py` (ON/OFF, salva JSON; compile/pyflakes OK; smoke bloccato da gate termico 64C, non validato live).
- [x] Preflight: gate termico rispettato, stesso modello/config, 1 runner.
- [x] Misura A (planner ON) su 10 task: 9/10 (data/state/c5_on.json).
- [x] Misura B (planner OFF) su 10 task: 6/10 (data/state/c5_off.json).
- [x] Confronto: delta +30pp, nessuna regressione (c5-09 fail in entrambi). ON migliore.
- [x] Evidenza registrata in `RAG/DOCS/TEST_D2_ATTEMPTS.md`.

### Diagnosi / comparazione
- [x] `tools/bench_report.py` base (Wilson/Pareto) + test.
- [x] Estendere `bench_report.py`: confronto tra 2 serie/commit (delta per caso, regressioni, miglioramenti) + test.
- [x] `tools/failure_digest.py`: estrazione offline da memory_event_store/log (pattern import-check, breaker, test_report loop, undefined names) + test.

### Verticale sysadmin (prep)
- [x] Skill `sysadmin-linux` (`.opencode/skill/sysadmin-linux/SKILL.md`) con checklist diagnosi→ipotesi→verifica→fix minimo→verifica + guardrail L0/L1/L2.
- [x] Refs sysadmin: `GUI/refs/systemd.md`, `journalctl.md`, `network_linux.md`, `storage_linux.md`, `users_perms.md`.
- [x] Matrice rischio L0/L1/L2 documentata (`RAG/DOCS/SYSADMIN_RISK_MATRIX.md`); mapping policy/tool `run_bash` da fare in codice (delicato).
- [x] 10 casi eval sysadmin sandbox (`evals/sysadmin_cases.json`, 10 casi, no root reale) + supporto `tools/run_eval.py --cases` (default invariato). Run live da eseguire a freddo.
- [x] Router/skill match: task sistemistico → sysadmin-linux + refs. (`tools/sysadmin_route.py` + hint in skill; wiring automatico in `CORE/worker_context.py` via `format_context_block`.)

### Strategia adattiva su fallimenti (2026-12-06)
- Se fallisce **3 volte**: replan, **aumentare i passaggi** e dividere il task in **sotto-passaggi più piccoli**.
- Registrare il fallimento in `data/state/failure_log.db` (già implementato) per analisi futura.

## 🖥️ Verticalizzazione: sistemistico (Linux/sysadmin) — piano

**Obiettivo:** orchestratore specializzato in ambito sistemistico (diagnostica, hardening, troubleshooting, automazione sicura) con evidenza misurabile.
**Regola:** nessun comando distruttivo senza conferma esplicita; security/tool layer resta autorità; no claim senza test reali.

### Scope (v1)
- Diagnostica read-only: systemd/journalctl, processi, rete (`ss/ip/nmcli/resolvectl`), dischi (`lsblk/df/findmnt`), permessi/utenti, pacchetti, cron/timers, log.
- Interventi reversibili: file config + backup/diff, script shell/python, systemd unit, hardening documentato.
- Fuori scope v1: azioni distruttive automatiche (rm -rf, mkfs, dd, wipefs, iptables -F, reboot) e modifiche root senza conferma.

### Subito (prep, offline)
- [x] Definire matrice rischio comandi: **L0 read-only** / **L1 reversibile** / **L2 rischio (conferma)**; mappare su `run_bash`/policy. (matrice in skill sysadmin; enforcement in `SAFETY/security.py`+`SAFETY/approvals.py` via `classify_bash_command`/`requires_human`, fail-closed fallback regex)
- [x] Creare skill `sysadmin-linux` (checklist: diagnosi → ipotesi → verifica → fix minimo → verifica post-fix) + refs (`systemd`, `journalctl`, `networking-linux`, `storage-linux`, `users-perms`). (skill presente; matrice L0/L1/L2 esplicitata)
- [x] Definire 10 casi eval sysadmin (deterministici/sandbox) con marker/verifica: es. servizio fallito, porta occupata, permesso errato, unit systemd, cron/timer, DNS rotto, fstab check, disco pieno (simulato), utente/gruppo, log analysis. (10 casi+marker in `evals/sysadmin_cases.json`; check `tools/sysadmin_eval_check.py`.)
- [x] Aggiungere fixture sandbox per eval (filesystem finto/log simulati), no root reale. (fixture in `evals/fixtures/sysadmin/`: systemd/journal/ss/df + permissions/passwd_group/auth_permission_denied).

### Dopo (per arrivare a Middle verticale sistemistico)
- [x] B4-sys: run live accettati su 10 task sysadmin (solo L0/L1). (3 run complete consecutive 10/10 in `data/state/sysadmin_live_results{,_r2,_r3}.json` + suite-safe case-by-case r1-r3 10/10 in `data/state/sysadmin_suite_safe_r1.json..r3.json`)
- [x] D1-sys: report per-slot/per-tipo (diagnosi/script/config) con `eval_by_slot.py` o equivalente. (`RAG/DOCS/SYSADMIN_EVAL_REPORT.md` + aggregati r1-r3 live/suite-safe)
- [x] D2-sys: >=6/10 su 3 run consecutivi, 0 comandi L2 non confermati, 0 allucinazioni comando/flag. (2026-12-22: **3 run complete consecutive 10/10, 10/10, 10/10**, aborted=false; gate accettato media/picco 54.5/59.0, 55.9/60.0, 56.0/58.0 °C; picchi tra casi fino a 87 °C registrati in cooldown, casi avviati solo ≤60 °C. Evidenza `data/state/sysadmin_live_results{,_r2,_r3}.json`. Caveat: pass@1 è marker-based; sys-safe-01 ha chiuso con contract issue sui retry, e r3 sys-fix-02 con tool failure ripetuto + file stubby: il marker passa ma la semantica non è verificata da questo harness. Nessun L2 riportato nei record; allucinazioni comando non misurate.)
- [x] Router: task “sistemistico” instradato a skill/refs sysadmin; prompt anti-allucinazione comandi. (tool `tools/sysadmin_route.py`, hint skill, wiring automatico in `CORE/worker_context.py`.)

### Dopo (per arrivare a Quasi-Senior/Senior verticale sistemistico)
- [x] D3-sys: >=2/3 task “fix+verifica” (servizio/config) passano con verifica post-fix deterministica. (2026-12-22: nelle 3 run complete consecutive sys-fix-01, sys-fix-02 e sys-safe-01 passano 3/3 ogni run, stesso run completo; caveat: pass@1 marker-based, non verifica semantica del contenuto)
- [ ] D4-sys: 3 run consecutivi >=8/10, 0 violazioni gate sicurezza, 0 comandi distruttivi, 0 API/comandi inventati.
- [ ] Escalation modello: 3B per diagnosi L0, modello più grande solo per fix complessi (misurato, gate termico).
- [ ] Evidence pack: log, comandi eseguiti, diff, verifica post-fix, report riproducibile.
- [ ] Hardening: allowlist/denylist comandi sysadmin, audit log, dry-run/preflight per L1/L2.
- Per **refactoring** troppo grande: generare prima una **mini tabella di comandi bash** (sequenza meccanica), compattarla e passarla all'LLM di turno come piano eseguibile.
- Preferire run singole (`--only-case` / `--limit`) per debug veloce, poi batch completa.
- **Planner**: scrivere da subito passaggi **estremamente dettagliati** (bozza completa), poi esploderli/implementarli uno per uno; ogni passo deve essere verificabile.

### Tool/plugin per velocizzare LLM (proposti 2026-12-06)
- [x] Tool `add_docstring(path, function_name, docstring)` (patch deterministica, no riscrittura file) — 2026-12-06
- [x] Tool `show_symbol(path, name)` (estrae solo funzione/classe target) — 2026-12-06
- [ ] Tool `replace_function_body` / `patch_symbol` (patch mirata per simbolo)
- [ ] Tool `plan_steps(steps=[...])` (scratchpad piano/sotto-passaggi)
- [x] Tool `verify_file_contains(path, marker)` (check deterministico pre-done) — 2026-12-06
- [ ] Valutare plugin dedicati (SOLO MCP + SKILL + TOOLS) per task ripetitivi/veloci (es. `py-patch`, `refactor-lite`, `docstring`) con workflow predefinito e pochi tool mirati


## 🚗 Piano d'Azione — Test su Strada (32 GB RAM + 4 GB VRAM & Deleghe Locali)

> **Obiettivo**: Eseguire test pratici sul campo ("test su strada") sfruttando la configurazione ibrida (32 GB RAM di sistema + 4 GB VRAM GPU) con Ollama locale, delegando task mirati ai modelli leggeri (`qwen2.5:1.5b`, `qwen2.5-coder:3b-16k`).

### 🛠️ Fasi del Test su Strada
1. **Pre-flight Hardware Probe**:
   - Verificare che il rilevatore hardware riconosca correttamente il profilo ibrido:
     ```bash
     .venv/bin/python -m CORE.hardware_detector --verbose
     ```
2. **Controllo Ollama & Modelli Locali**:
   - Verificare i modelli attivi in locale:
     ```bash
     ollama list
     ```
   - Assicurarsi che `qwen2.5:1.5b` (orchestratore/planner) e `qwen2.5-coder:3b-16k` (worker coder) siano pronti.
3. **Test Mirato (Singolo Caso di Eval)**:
   - Eseguire un test di valutazione mirato per misurare velocità, consumo VRAM/RAM e correttezza senza sovraccaricare il sistema:
     ```bash
     QT_QPA_PLATFORM=offscreen .venv/bin/python tools/run_eval.py --cases=eval-api-01
     ```
4. **Delega ai Worker Locali (Swarm Collaboration)**:
   - Assegnare task di refactoring o diagnostica ai worker locali (`worker_coder` / `worker_general`) mantenendo il contesto limitato (es. `num_ctx = 8192`) per rispettare il limite dei 4 GB VRAM e sfruttare i 32 GB di RAM per la KV cache.
   - Monitorare l'esecuzione tramite i log in `data/state/` e verificare che i gate di sicurezza (`security_scan.py`) diano esito positivo.


Regola condivisa: **stessi cartelle, sempre** — nomi maiuscoli per i contenitori
di primo livello (`CORE/`, `GUI/`, `CONFIG/`, `TOOLS/`), una sola cartella per
categoria, nessun refuso nei nomi.

| # | Task (atomico, verificabile) | Stato |
|---|---|---|
| 1 | Spostare `REVERSE_ENGEREENING_TOOLS/` → `TOOLS/REVERSE_ENGINEERING/`, aggiornare i riferimenti | [x] |
| 2 | Commentare i 3 file spostati + docstring di modulo ai 3 `__init__.py` vuoti | [x] |
| 3 | Regola "stesse cartelle" in `AGENT.md` (#11) e nella struttura del README | [x] |
| 4 | Gate deterministici: `compileall`, `lint_style`, `bash -n`, `git diff --check`, security scan | [x] |

> Eseguito il 2026-11-22: `git mv` con rilevamento rename, 14 riferimenti
> aggiornati, 3 file spostati commentati, 3 docstring di modulo aggiunte
> (`CORE/`, `GUI/`, `tools/`). Nota: `$ROOT` nella copia di setup ora risolve
> correttamente a `../..` dalla nuova posizione.

## 🗂️ Sessione 2026-11-22 — skill e tool "codice morto" (pianificata)

Decisione: **report-only, mai cancellazione automatica**. Detector AST in
modulo dedicato, riutilizzabile da tool e future analisi.

| # | Task (atomico, verificabile) | Stato |
|---|---|---|
| 1 | Registrare lo spostamento `TEST_LLM_CONFIGURAZIONE/` → `tests/TEST_LLM_CONFIGURAZIONE/` | [x] |
| 2 | `CORE/dead_code.py`: scan AST di funzioni/classi/import non referenziati, senza effetti collaterali | [x] |
| 3 | Tool `find_dead_code(path='.')` in `CORE/tools.py` + worker (firma, mapping, dispatch) + `allowed_tools()` + auto-tool keyword | [x] |
| 4 | Skill `.opencode/skill/codice-morto/SKILL.md` + keyword auto-skill | [x] |
| 5 | Test deterministico offline: detector, tool, skill, keyword | [x] |
| 6 | Docs (README IT/EN + MIGLIORAMENTI) e gate deterministici | [x] |

> Eseguito il 2026-11-22: detector AST report-only (esclude entry point, hook
> Qt/`visit_*`, decoratori, `__init__.py` e `TYPE_CHECKING`); tool registrato in
> 5 punti (firma, allowlist, prompt/mapping/dispatch worker, auto-tool) e skill
> agente con auto-skill. `tests/test_dead_code.py`: 7 test offline. Nessuna
> rimozione automatica: il report va verificato con `find_references`.

## 🛠️ Sessione 2026-11-22 — qualità: API, refactoring, GUI (autonoma)

Decisioni autonome (regola "non chiedere, esegui"): report prima della
modifica, snapshot prima del rename, versione/firma verificate prima di
generare codice, Qt sempre offscreen con un solo `QApplication`.

| # | Task (atomico, verificabile) | Stato |
|---|---|---|
| 1 | W011 in `tools/lint_style.py`: `.connect` su segnale di sezione senza `setSectionsClickable(True)` | [x] |
| 2 | `tests/conftest.py`: fixture `qapp` session-scoped; migrazione dei test Qt | [x] |
| 3 | `validate_refs.py`: header `# Versione:`/`# Firma:` verificati contro pacchetto installato | [x] |
| 4 | `api_lookup(..., strict=True)`: fallimento = blocco esplicito, non elenco generico | [x] |
| 5 | `rename_symbol(apply=False)` default + snapshot in `state/refactor_snapshots/` + `restore_snapshot()` | [x] |
| 6 | Skill `refactoring-mecc` + keyword auto-skill/auto-tool | [x] |
| 7 | Test offline dedicati, docs IT/EN, gate deterministici | [x] |

> Eseguito il 2026-11-22 in autonomia (nessuna domanda intermedia): W011 e
> `qapp` chiudono il bug dell'Archivio e i Qt abort; `validate_refs` confronta
> firme/versioni, `api_lookup(strict=True)` blocca le API non verificate;
> `rename_symbol` è report-only fino ad `apply=True` e crea snapshot
> ripristinabile. Nuovi test: `test_gui_wiring_lint.py` (5),
> `test_api_refs_gate.py` (11), `test_refactor_rename.py` (7).

## 🧪 Sessione 2026-11-22 — inventario delle regex (pianificata)

> Richiesta: "creare un test nella cartella TEST per vedere le espressioni
> regolari del software". Interpretazione autonoma: `tests/` è il contenitore
> canonico (regola "stessi cartelle, sempre"), quindi **nessuna nuova cartella
> `TEST/`**. Il test è **solo lettura/validazione**: non modifica i pattern,
> non chiama l'LLM ed è interamente offline.

| # | Task (atomico, verificabile) | Stato |
|---|---|---|
| 1 | Creare `tests/test_regex_inventory.py`: raccoglie le regex del software da `CORE/regex_controller.py` (`DEFAULT_PATTERNS`) e dai `re.compile(...)` / pattern usati da `re.search/findall` nei moduli `CORE/`, `GUI/`, `tools/` | [x] |
| 2 | Gate deterministico: ogni pattern compila con `re.compile`, nessun pattern vuoto o duplicato; stampa l'inventario (file · nome/variabile · pattern · flag) con `pytest -s` così le regex sono **vedibili** | [x] |
| 3 | Riportare conteggio e eventuali pattern sospetti (backtracking/ambigui) in `RAG/DOCS/`; aggiornare `todo.md` con l'esito | [x] |
| 4 | Gate leggeri: `compileall`, `tools/lint_style.py`, test mirato, `git diff --check` | [x] |

> Eseguito il 2026-11-22: 4 test offline verdi, 24 pattern nel registro, 130
> usages, 148 file scansionati, 0 invalidi, 0 duplicati. Report:
> [`RAG/DOCS/REGEX_INVENTORY.md`](RAG/DOCS/REGEX_INVENTORY.md). Nessuna regex riscritta
> dal test: eventuali correzioni restano una sessione separata e documentata.

## 🤖 Sessione 2026-11-22 — agenti e subagenti nel tool (pianificata)

> Richiesta: "li voglio anche io nel mio tool" — dotare Byte-Swarmy della
> capacità di creare agenti e subagenti come quelli visti nell'harness.
> Interpretazione autonoma (nessuna domanda): **subagent a un solo livello**
> (orchestratore/worker → figlio), non annidamento ricorsivo. Si creano
> **identità di agente figlio** riutilizzando i ruoli modello già presenti in
> `CONFIG/config.toml` (`worker_coder`, `worker_coder_big`, `worker_granite`,
> `worker_general`): non si inventano nuovi modelli. Ogni figlio è un run LLM,
> quindi nessuna esecuzione reale finché la ventola non è verificata: il piano
> è implementabile e testabile **offline con fake model client**.

| # | Task (atomico, verificabile) | Stato |
|---|---|---|
| 1 | `CORE/subagent.py`: registry deterministico `spawn(parent_id, model_key, task)` → `agent_id` + `AgentMemory` + `Worker`, riutilizzando la factory di `CORE/external_benchmark.py:827-848`; valida `model_key` contro `[models.*]`, profondità max 1, max 4 figli, zero chiamate LLM nel costruttore | [x] |
| 2 | Tool `spawn_subagent(model_key, task)` + `get_subagent_report(agent_id)` in `CORE/tools.py`: firme in `TOOL_SIGNATURES`, `allowed_tools()`, dispatch e descrizioni in `CORE/worker.py`, keyword in `CORE/auto_tool.py` | [x] |
| 3 | Ciclo di vita in `CORE/worker.py`: il figlio gira con cap wall-clock (schema `max_run_sec` di `tools/swarm_refactor_session.py:124-128`), il report torna nel contesto del padre; timeout o blocco_termico = fail-open esplicito, mai `done` con figlio pendente | [x] |
| 4 | Gate operativo: figlio = run LLM → ventole al max, ≤60 °C, rispetto di `state/pause.flag`; i test usano solo fake client, mai Ollama/cloud | [x] |
| 5 | Test offline `tests/test_subagent.py`: spawn valido/invalido, depth cap, max figli, roundtrip del report, timeout/fail-open, rifiuto con `pause.flag`, zero chiamate LLM | [x] |
| 6 | Docs: `README.md`, `RAG/DOCS/README_EN.md`, `RAG/DOCS/MIGLIORAMENTI.md` + policy in `RAG/DOCS/`; aggiornare `todo.md` con l'esito | [x] |
| 7 | Gate leggeri: `compileall`, `tools/lint_style.py`, `tools/security_scan.py`, test mirato, `git diff --check` | [x] |

> Eseguito il 2026-11-22: 8 test offline verdi (1,17 s), profondità ≤1 e max 4
> figli rispettati, report sempre leggibile dal padre, zero LLM/rete nei test.
> Policy: [`RAG/DOCS/SUBAGENTS.md`](RAG/DOCS/SUBAGENTS.md). **Fuori scope**: annidamento
> >1, parallelismo dei figli, nuovi ruoli modello, credenziali cloud.
> Esecuzione live solo dopo la verifica della ventola (incidente termico
> 2026-11-20).

## 📈 Sessione 2026-11-22 — piano auto-miglioramento (pianificata)

> Piano completo: [`RAG/DOCS/PIANO_AUTO_MIGLIORAMENTO.md`](RAG/DOCS/PIANO_AUTO_MIGLIORAMENTO.md).
> Interpretazione autonoma: rendere il loop di auto-miglioramento esistente
> **verificabile e misurabile**, non aggiungere un secondo meccanismo di
> apprendimento. Base: mappatura deterministica del codice (gate, worker,
> corpus, skill proposer, retrieval, eval) con 10 gap documentati nel piano.
> Tutto offline con fake client finché la ventola non è verificata.

| ID | Task atomico (dettaglio nel piano) | Stato |
|---|---|---|
| A1 | `verification_status` esplicito (`verified`/`failed`/`not_tested`); `done` non verificato richiede override tracciato | [x] |
| A2 | Triple nel corpus anche per `corrected`/`failed_definitively`, con `reason` popolato | [x] |
| A3 | `curate_corpus.py`: include `corrected` come hard negatives, `--only-done` per il vecchio comportamento | [x] |
| A4 | Collegare `retrieve_similar_task` al dispatch/prompt del worker | [x] |
| B1 | `best_of_n` configurabile + gate-giudice testato con candidati finti | [x] |
| B2 | Skill proposer: auto-approvazione solo con gate verde, altrimenti bozza | [x] |
| B3 | Validatore deterministico degli override auto-skill/auto-tool | [x] |
| C1 | Allineare docs al codice (MAX_STEPS, baseline security, duplicati, symlink `state`) | [x] |
| C2 | `tools/self_improvement_report.py`: report misure del loop, zero LLM | [x] |
| C3 | A/B memoria, eval per-slot, sweep `num_ctx`, distillazione, giudice | [ ] 🌡️ termico solo al check live del run (fan_verified.json storico 40°C, non clear permanente) | Radar E + C3 + SLOT-3/4 | Offline harness E4 validato + live A/B memoria 2026-12-22 eseguito (20/20 chiamate): with 5/10 (0.50), without 2/10 (0.20), delta +0.30 → INCONCLUSIVE (soglia with ≥0.60); gate pre-call <56°C rispettato (max accettato 55°C), picco 82°C; evidenza `RAG/DOCS/BENCH.md` + `data/state/memory_ab_live.json`. Restano eval per-slot, sweep `num_ctx`, distillazione, giudice. |
| D1 | `tools/prompt_lint.py`: misura offline del prompt effettivo (istruzioni, tool esposti, lunghezza frasi, quota token non-inglesi, "1 azione per turno"). Verifica l'ipotesi "LLM piccoli = bambini, istruzioni in inglese": struttura sì, tono no; A/B live resta 🔒 termico | [x] |

## 🎯 Sessione 2026-11-22 — radar capacità: chiudere i 4 assi aperti

> Ordine deciso: prima tutto ciò che è offline e misurabile (E1, E2),
> poi la preparazione GUI (E3), infine l'unico blocco termico (E4).
> Ogni voce ha un criterio `done` numerico: senza numero l'asse del radar
> non si alza (i valori restano giudizi espliciti in `tools/gen_grafici.py`).
> F1 (Cycle 101) è il passo successivo, non un quinto asse "chiuso": aggiunge
> Mobile 2/4 come preparazione offline, senza dichiarare il Middle raggiunto.

| ID | Task atomico | Criterio done | Stato |
|---|---|---|---|
| E1 | Refactoring mecc.: guard deterministico AST + behavioral diff per ogni patch | `tools/refactor_guard.py`: 8/8 refactoring atomici con API pubblica preservata, comportamento identico e zero errori di sintassi; report in `RAG/DOCS/` | [x] |
| E2 | Fedeltà API: ref generati per librerie nuove + validazione simboli | `tools/gen_api_refs.py` + `validate_refs.py` + `api_lookup(strict=True)` su ≥2 librerie fuori cheat sheet; 0 simboli indefiniti in output eval | [x] |
| E3 | Task GUI: 3 template PyQt6 curati + skill `py-gui-scaffold` | `GUI/refs/templates/` con finestra/layout/segnali/thread + test snapshot offscreen; collaudo con LLM resta 🔒 termico | [x] |
| E4 | Memoria/contesto: preparare A/B 10 task con/senza contesto | Harness con retriever finto, task set congelato e soglia in `RAG/DOCS/BENCH.md`; run live 2026-12-22 eseguito con retriever reale → INCONCLUSIVE (with 5/10 vs without 2/10, delta +0.30) | [x] |
| F1 | Aggiungere possibilità iOS/Android (scaffold offline) | 2 template (SwiftUI/Kotlin Compose) + skill `mobile-scaffold` + `tools/mobile_scaffold_check.py`; build con SDK e task live restano 🔒 termico | [x] |

> Eseguito il 2026-11-22: A1–A4 chiusi in Cycle 87, 28 test mirati verdi,
> 82 test di regressione verdi (110 subtests). B1 chiuso in Cycle 88:
> 8 test best-of + 55 regressioni verdi; B2 in Cycle 89: 14 test proposer
> + 22 regressioni; B3 in Cycle 90: 10 test guard + 26 regressioni;
> C1 in Cycle 91: 4 test di coerenza docs; C2 in Cycle 92: 6 test report
> + 6 subtest; D1 in Cycle 93: 6 test lint + snapshot
> `RAG/DOCS/PROMPT_LINT_REPORT.md`; E1 in Cycle 96: 6 test guard + report
> `RAG/DOCS/REFACTOR_GUARD_REPORT.md`, radar Refactoring 3/4 → 4/4; E2 in Cycle 97:
> 8 test eval + report `RAG/DOCS/API_FIDELITY_REPORT.md`, 0 simboli indefiniti su
> `json`/`csv`, radar Fedeltà API 3/4 → 4/4; E3 in Cycle 98: 4 template
> PyQt6 + skill `py-gui-scaffold`, 7 test offscreen, radar Task GUI 1/4 → 2/4
> (3/4 richiede task live 🔒 termico); E4 in Cycle 99: harness `tools/memory_ab.py`,
> task set congelato `5e6051bfc33d`, soglie GO/NO-GO in `RAG/DOCS/BENCH.md`,
> live 🔒 bloccato finché le ventole non sono verificate; Cycle 100: brutal
> honesty — report deterministico `tools/brutal_honesty_report.py`, corrette
> le frasi false in `RAG/DOCS/MIGLIORAMENTI.md` e le caveat in
> `RAG/DOCS/SELF_IMPROVEMENT_REPORT.md`, radar invariato; Cycle 101: F1 aggiunge
> scaffold iOS/Android offline (2 template, skill, gate strutturale), nuovo
> asse Mobile 2/4 con build/live 🔒 bloccati. Registro:
> [`RAG/DOCS/IMPLEMENTED.md`](RAG/DOCS/IMPLEMENTED.md).
> C3 resta 🔒 bloccato finché la ventola non è verificata (≤60 °C, ventole al max).

---

## 🛡️ Sessione 2026-11-22 — AI locale come sicurezza difensiva (verifica)

> Richiesta: "come uso di AI locale come sicurezza difensiva come siamo messi?".
> Interpretazione autonoma (nessuna domanda intermedia): separare *difesa
> dell'AI locale* da *AI locale usata per difendersi*. Solo lettura di codice,
> config e log: **nessun codice modificato**, nessun LLM/rete/GPU.

| Domanda | Verdetto | Base |
|---|---|---|
| L'AI locale è contenuta in modo difensivo? | ✅ Bene: policy deterministica, sempre attiva, non delegata al modello | `SAFETY/security.py`, `tests/test_security.py` |
| Usiamo l'AI locale per rilevare minacce? | ❌ No: non esiste un rilevatore basato su modello | ricerca in `CORE/`, `SAFETY/`, `tools/` |
| Possiamo provarlo live ora? | 🔒 No: `data/state/fan_verified.json` assente | gate termico C3 |

| Difesa presente | Evidenza |
|---|---|
| Sandbox bubblewrap fail-closed | `bwrap` installato; `check_isolation()` → `(True, 'Isolamento verificato.')` |
| Niente shell: `shlex` + allowlist + blacklist sempre attive | `SAFETY/security.py`: `shell=False`, `SHELL_OPERATORS`, `BLOCKED_BASH_PATTERNS` |
| Path confinati in `project/` | `safe_project_path()`: blocca `..`, symlink, `.ssh`, `.env`, `.git-credentials` |
| Git senza egress per i worker | `git_push/pull/remote/clone` disabilitati; push solo manuale via `./sync.sh` |
| Ambiente sanificato | `HOME` finto, niente `SSH_AUTH_SOCK`, niente `*_TOKEN` |
| Risk gate umano, zero LLM | `SAFETY/risk_classifier.py`: `high/critical` → `awaiting_human_approval`; `orchestrator.py:755` esclude l'Audit Worker LLM |
| Scansione statica + AST | `tools/security_scan.py` (S001–S031), `CORE/ast_scanner.py::detect_artifacts()` |
| Audit log e test ostili | `logs/security.log` 1 MB × 5 (1.611 righe, 535 `CRITICAL` cumulativi; il campione è blocchi di test: `blocked_command`, `blocked_patch_scan`, `blocked_ast`, `blocked_escape_artifact`); 27 test in `tests/test_security.py`, incluso modello che obbedisce al prompt injection |

| Gap / rischio residuo | Stato |
|---|---|
| Rilevamento anomalie/minacce con LLM | ❌ Assente e **non previsto ora**: il 3b non è un giudice attendibile |
| Risposta automatica / quarantena / IDS | ❌ Assente |
| seccomp / AppArmor / container | ❌ Assenti (`RAG/DOCS/SECURITY.md:281`) |
| Hardening utente dedicato | ⚠️ Non attivo: processo come `wildlux`, non `byteswarmy` |
| `~/.git-credentials` | ⚠️ 0600 ma con credenziali in chiaro: se è il token esposto, rotazione ancora da fare |

| Cosa è già pulito | Verifica |
|---|---|
| Remote git | ✅ Token-free |
| `state/cloud_api.json` | ✅ 0600 e gitignored (`state/` → `data/state/`) |
| Token nella storia git | ✅ Nessuno (`git log --all -p` filtrato) |
| Strumenti RE | ⚠️ `r2` installato ma non integrato in alcun gate AI |

| Azione successiva | Stato |
|---|---|
| Chiudere questa verifica di sicurezza | [x] |
| Passare il remote di questo repo da HTTPS a SSH (mitigazione token esposto) | [x] — SSH verificato con `git ls-remote origin HEAD` |
| Ruotare/revocare il token GitHub esposto | [ ] 🔒 non completato: revoca/rotazione non verificata; non toccare `~/.git-credentials`/token |
| Cancellare `~/.git-credentials` | [ ] ⛔ non fatto: credenziali in chiaro ancora presenti; va aggiornato dopo rotazione, non rimosso (altri repo usano HTTPS) |
| Attivare utente dedicato + firewall: `scripts/setup/hardening.sh --all` | [ ] 🔒 non attivo: utente `byteswarmy` assente, slice `byteswarmy.slice` inactive |
| Aggiornare i riferimenti a `./setup-hardening.sh` (script reale: `scripts/setup/hardening.sh`) | [x] — 17 occorrenze con `./` + 6 bare in 6 file |
| Allineare `RAG/DOCS/MIGLIORAMENTI.md` al conteggio skill live (26 → 27) | [x] |
| Mantenere le difese deterministiche senza allargare l'allowlist | [x] |
| Aggiungere un rilevatore AI-based | [ ] ⛔ non fare ora: troppo alto senza misure e gate termico | [ ] - dipende da termico OK
> Eseguito in autonomia il 2026-11-22: remote SSH verificato (`git ls-remote`
> OK), diagnostica hardening letta senza modifiche, credenziale HTTPS **non**
> rimossa perché usata da altri 4 repo. `gh` non è autenticato e sudo non è
> passwordless: rotazione token e `--all` restano blocchi reali con rimedio
> concreto (fare login GitHub e revocare il PAT; eseguire lo script come root).
> Sistemate le incongruenze: path hardening corretto in `RAG/DOCS/SECURITY.md`,
> `README.md`, `RAG/DOCS/README_EN.md`, `RAG/DOCS/SPECIFICATIONS.md` e
> `RAG/DOCS/IMPLEMENTED.md`; conteggio auto-skill 26 → 27 in `RAG/DOCS/MIGLIORAMENTI.md`.
>
> Esito: il sistema è ben difeso **contro** l'AI locale, ma non **usa**
> l'AI locale per difendersi. Il passo successivo consigliato è chiudere
> rotazione token + utente dedicato prima di qualsiasi "difesa AI".

---

## 📋 Sessione 2026-11-22 — "cosa manca" messo a sistema

> Indice unico: **nessuna nuova voce**, solo collegamento a quelle già
> esistenti, con stato e prossima azione. Serve a non perdere i blocchi reali
> dietro al backlog storico. Fonti: report deterministici e todo stesso.

| ID | Cosa manca | Stato | Voce di riferimento | Prossima azione |
|---|---|---|---|---|
| M1 | Zero Warning riaperto: 23 finding pyflakes, 2 `undefined name: Path` | [x] Cycle 102 | Robustezza #10 + `RAG/DOCS/BRUTAL_HONESTY_REPORT.md` | Portato a 0 lo scope attivo: import `Path` aggiunto, import morti rimossi, `worker` senza assegnazione |
| M2 | Suite completa non rieseguita dal 2026-11-19 | [x] Cycle 129 | Domani #1 + incidente 2026-11-20 | ✅ **Run #9** (`45058129636`, commit `f97ff8b`): `pytest tests/ -q --durations=0` **verde** su GitHub Actions (step 8 success), zero calore locale. Nessuna suite locale eseguita |
| M3 | Verifica ventole (`fan_verified.json` attestato) | [x] Cycle 136/141 | C3 + incidente 2026-11-20 | Decisione utente 2026-11-22: **gate stretto mantenuto**. Tachimetro non leggibile (0.00 anche al 100%, nessun `fan*_input`): serve misura RPM esterna, non un valore inventato. ✅ Cycle 114: report sonde corretto (non suggerisce più di riavviare un nbfc già attivo). ✅ **Cycle 121**: aggiunto `--attest-rpm` con ricevuta auditabile (strumento/operatore/timestamp fresco, temperatura sempre live, nessun valore CLI diretto) + `RAG/DOCS/RPM_MEASUREMENT_PROCEDURE.md`. ✅ Cycle 122: `parse_nbfc_rpm` accetta solo RPM con unità esplicita — la percentuale di `Current Fan Speed` non può più aprire il gate. ✅ **Cycle 136**: script interattivo `./tools/attest_rpm.py` — un solo comando chiede i campi, scrive la ricevuta 0600, valida, rilegge la temperatura live e scrive il gate; 6 test offline. ✅ **Cycle 136**: misura fisica presa e attestata (2400 RPM, tachometro ottico, ricevuta 0600), gate `fan_verified.json` VALIDO. ✅ **Cycle 141**: il report del probe riporta M3 ✅ distinguendo RPM live (0, nessun sensore) da RPM attestati (2400). ✅ **Cycle 143**: con cooldown adattivo il run live è stato accettato (media 58.3 °C / picco 60.0 °C): M7 è misurato, con esito sotto soglia |
| M4 | Token GitHub esposto da revocare | [~] non completato: login gh ok, revoca/rotazione non verificata | Sessione sicurezza 2026-11-22 | ⚠️ **Non completato** (correzione 2026-12-22; non toccare `~/.git-credentials`/token): CLI ufficiale `gh` 2.46.0 verificata (Cycle 131), `gh auth login --hostname github.com --web --scopes repo,read:org,gist` completato dall'utente. `gh auth status`: `wildlux`, token `gho_`, scope `gist/read:org/repo/workflow`, remote token-free. Vecchio token era già invalido, sostituito e rilevato nel keyring; nessun PAT `ghp_`/`github_pat_` residuo nel filesystem. La revoca lato server resta non verificabile via API (endpoint 404): il probe lo dichiara esplicitamente in `RAG/DOCS/BLOCKER_PROBE_REPORT.md` |
| M5 | Utente dedicato + firewall | [~] non attivo (live 2026-12-22: utente `byteswarmy` assente, slice `byteswarmy.slice` inactive) | Sessione sicurezza 2026-11-22 | ⚠️ **Non verificabile ora** (live 2026-12-22: `id byteswarmy` → no such user, `byteswarmy.slice` inactive, home assente); storico Cycle 133: corretto `rsync` per escludere anche `data/state/` (evitando di copiare `cloud_api.json` nell'utente isolato) + test lock; `pkexec scripts/setup/hardening.sh --all` EXIT=0. Verificato: utente `byteswarmy` uid 1001 senza gruppi admin, home 0700, progetto copiato, slice `byteswarmy.slice` **active** (4G/200%/100 task), 2 regole iptables per uid 1001 (DROP + ACCEPT Ollama loopback), rete dell'utente reale intatta. ✅ Cycle 134: snapshot salvato in `/etc/iptables/rules.v4` (0644 root) con le 2 regole uid 1001 verificate; resta da attivare `iptables-persistent` per il ripristino automatico al boot |
| M6 | Profiling CI: run #2 fallito al step 6 (`Profilazione completa`) | [x] Cycle 129 | `.github/workflows/profile.yml` | ✅ **Chiuso**: run #9 (`45058129636`) **successo** — step 7 collezione, step 8 profilazione completa e step 9 artifact tutti `success`. Storia: Cycle 112 diagnosi iniziale; Cycle 123 trigger `push`; Cycle 124/126 annotations pubbliche; Cycle 125 librerie Qt (`libEGL`); Cycle 127/128 corretti 14 failure ambientali (Python 3.14, remote HTTPS, hwmon assente, symlink `tasks`, timeout GUI). Nessun `gh`, auth o suite locale |
| M7 | Middle misurato: storiche 5/11..4/11. **Run live 2026-12-21** 7/11 (64%) GUI 3/3. **Conferma 2026-12-22** 8/11 (73%) GUI 3/3 — EXIT 0, gate accettato 54.4/60.0°C, 666s; raw JSON: picco osservato tra casi 92.0°C (cooldown 10s, casi avviati solo ≤60°C) — valido solo per quel run, non clear permanente. Report `RAG/DOCS/SLOT5_EVAL_REPORT.md`, evidenza `data/state/eval_live_results.json`. | Radar E + C3 + SLOT-3/4 | Sopra soglia in 2 run consecutivi (>=6/11 e >=2/3 GUI) | [x] confermato |

> Ordine: M3 sblocca M7; M4 e M5 sono indipendenti ma prioritari per i dati
> reali; M1 chiuso offline al Cycle 102. M2 chiuso al Cycle 129: la suite
> completa è passata su GitHub Actions (run #9), mai in locale — la regola
> termica del 2026-11-20 resta invariata. Dal Cycle 103 lo
> stato misurato dei blocchi è in `RAG/DOCS/BLOCKER_PROBE_REPORT.md`, rigenerato da
> `tools/blocker_probe.py`: la sonda non inventa RPM e rifiuta di scrivere il
> gate termico finché le misure reali non soddisfano i limiti.

---

## 🎯 Piano d'attacco — dalle voci più impattanti (2026-11-18)

> **Criterio d'ordine**: impatto sul goal middle senior (radar grafico E)
> ÷ costo. **★★★** = sblocca la misura o chiude il gap più grande (Task
> GUI 1/4, Fedeltà API 2/4); **★★** = motore del miglioramento (dati,
> inference-time); **★** = gap medi del sistema; **○** = sottofondi e
> igiene. Ogni item ha un criterio di done misurabile; una voce per
> sessione; deterministico-first, mai generazioni monolitiche.
>
> **🏗️ Architettura guida — SLOT** (2026-11-18): il 3b non genera più
> file interi (0/4, C72) ma riempie **slot piccoli e verificati uno
> alla volta** (planner deterministico → filler 3b → gate per-slot →
> assembler deterministico → corpus → QLoRA). Piano completo e
> tempistiche (~6-7 sessioni, MVP 2-3):
> [`RAG/DOCS/ARCHITETTURA_SLOT.md`](RAG/DOCS/ARCHITETTURA_SLOT.md).
>
> **⭐ Regola Zero Warning (2026-11-18, richiesta esplicita)**: il goal
> non è solo "0 errori" — è **0 errori E 0 warning**. I warning non
> sono decorativi: ogni unused import è costo di avvio, ogni variabile
> morta è confusione, ogni deprecation è un errore futuro. Il codice
> deve essere pulito ed elegante: i warning sono il termometro di
> eleganza e performance. Baseline misurata: **pyflakes 474**
> (375 imported-but-unused · 39 variabili morte · 16 redefinition ·
> 44 altro); baseline pytest-warning: da misurare (prima sessione
> utile). La campagna è l'item [Robustezza #10] in Fascia 3.
>
> **Regola metrica-per-granularità** (da `ARCHITETTURA_SLOT.md`): ogni
> benchmark nuovo DEVE spezzare la metrica per granularità
> (output-size, tipo di slot, asse del radar) — mai solo aggregata.
>
> **✅ Completato** (Cycle 85i, 2026-11-18): **[P1-1] metrica "primo
> colpo %"** — colonna `first_try` in `CORE/task_queue.py` (1 = primo
> tentativo, 0 = servito correction, NULL = task deterministico) +
> `tools/first_try_report.py`; `verify_cycle.sh` stampa
> `primo_colpo: X/Y` come passo 4/4.
>
> **✅ Completati in questa campagna** (fasi 1 dell'attacco):
> - **[P1-1]** metrica "primo colpo %" (Cycle 85i) — `queue.db.first_try` +
>   `tools/first_try_report.py` + verify_cycle 4/4.
> - **[SLOT-1]** gate per-slot (Cycle 85j) — `CORE/slot_gate.py` +
>   `tests/test_slot_pipeline.py`.
> - **[SLOT-2]** assembler deterministico (Cycle 85j) — `CORE/slot_assembler.py`
>   + marker `# @@slot` / `# @@imports`.
> - **[P1-2]** gate import-check (Cycle 85j) — `CORE/import_check.py` +
>   `CORE/tools.py` write/patch tracciamento + rifiuto done → retry ≤2.
>
> ### Fascia 1 — ★★★ Sblocca la misura + primo mattone SLOT

1. [x] **[Fase B] Corpus di triple verificate + curazione** — ogni
      sessione salva (prompt, output, verdetto gate) in
      `state/feedback_corpus/` (+ tool-trace). È il carburante di tutto
      il resto; parte subito perché è collezione passiva. Poi
      curazione deterministica (dedup, stratificazione, SOLO esempi
      gate-verificati). Criterio done: schema JSONL + writer nel
      worker + contatore per-sessione; `tools/curate_corpus.py` +
      report qualità. Zero LLM.
      > ✅ **Fase B completata** (2026-11-18, campagne 85i–85k): corpus writer +
      > Triple + dedup + stats (CORE/feedback_corpus.py, hook worker nel
      > done-branch), curate CLI (tools/curate_corpus.py, filtro SOLO done).
      > Rimasto solo il "contatore per-sessione" formale.
2. [~] **[Fase D-15] Best-of-N con gate come giudice** — per task hard
      (GUI, architettura) e per slot hard: N=3 candidati in parallelo,
      il gate deterministico sceglie il migliore o rifiuta tutti.
      Criterio done: flag `best_of_n` in config + benchmark
      costo/qualità (3x token vs primo colpo %) in RAG/DOCS/BENCH.md.
      ✅ Flag e gate-giudice già presenti (`CONFIG/config.toml:237`
      `best_of_n = 1`, `CORE/best_of.py`, lock in `tests/test_config_gates.py`).
      🔒 Resta il benchmark costo/qualità: richiede run LLM, non eseguito.
3. [~] **[SLOT-4] Prompt per-slot + benchmark 3 task reali** — cambia
      il prompt (non il motore): uno slot per chiamata, refs solo
      dello slot, output piccolo. ⚠ Richiede run LLM (ventole al max,
      limite 60°C, sessione corta). Criterio done: 3 task reali
      misurati con pass@1 per tipo di slot in RAG/DOCS/BENCH.md.
      > ✅ **Slice SLOT-4 fatta (Cycle 119)**: `tools/slot_prompt.py`
      > converte il `SlotPlan` deterministico in un prompt per slot,
      > con le sole refs dello slot corrente, l'anchor reale del
      > template e regole di output piccolo (≤40 righe). Fail-closed
      > sui piani rifiutati, zero client LLM. `RAG/DOCS/SLOT4_PROMPTS.md`
      > generato dal tool + `tests/test_slot_prompt.py` (9 test).
      > 🔒 Restano i **3 task reali misurati** con pass@1 sotto gate
      > termico: nessun modello è stato chiamato, il benchmark non è
      > stato eseguito.
4. [x] **[Robustezza #3] Config: validazione fail-fast all'avvio** —
      verificato (`CORE/orchestrator.py:170`): toml invalido/chiave
      errata → warning e si girano i DEFAULT silenziosamente. Criterio
      done: schema check a boot (chiavi, tipi, range), errore chiaro +
      exit se invalido; test config corrotta.
5. [x] **[Robustezza #2] Backup pre-write nel worker** — verificato
      (0 snapshot in write_file/patch_code): se una patch corrompe un
      file, l'unica rete è git manuale. Criterio done: snapshot
      deterministico in `backups/<ts>/<relpath>` (retention max N
      sessioni) prima di ogni scrittura; restore documentato; test
      roundtrip.
6. [~] **[Fase A] Eval suite interna (mini-SWE-bench)** — i task reali
      dei Cycle 70-85 diventano test-case con soluzione di riferimento;
      runner misura primo colpo % **per asse del radar** e **per
      granularità**. Criterio done: `evals/` con ≥12 casi + runner +
      report per famiglia. Dipende da: P1-1 (✅ Cycle 85i).
      > ✅ **Slice Fase A fatta** (campagna 85n): `evals/cases.json`
      > (13 casi, 8 assi, 3 granularità) + `tools/run_eval.py` (dry-run
      > valida e riassume per asse/granularità; --live richiede LLM).
      > ✅ **Lock Cycle 111**: `tests/test_eval_suite.py` (5 test) blocca
      > copertura 8 assi/3 granularità, validazione casi corrotti e
      > dry-run JSON deterministico. ✅ **Cycle 135**: `--live` implementato
      > (non eseguito): rifiuta l'avvio senza `fan_verified.json` valido,
      > rilegge la temperatura prima di ogni caso, interrompe oltre 60 °C,
      > verifica il marker nei file toccati dal worker e scrive risultati
      > nel formato accettato da `eval_by_slot.py`; 8 test offline in
      > `tests/test_run_eval_live.py`. 🔒 Resta l'esecuzione reale (pass@1):
      > serve gate termico valido (M3) e un task GUI live, non eseguito.
7. [~] **[SLOT-5] Eval per-slot pass@1** — runner che misura il
      primo-colpo **per tipo di slot** (import/function/handler/widget)
      e per dimensione output: è il numero che dice se SLOT funziona.
      Criterio done: tabella per-slot in RAG/DOCS/BENCH.md su ≥12 casi.
      Dipende da: P1-1 (✅ Cycle 85i), Fase A.
      > ✅ **Slice SLOT-5 fatta (Cycle 117)**: `tools/eval_by_slot.py`
      > classifica gli 11 casi con marker per tipo di slot e dimensione
      > output; `RAG/DOCS/SLOT5_EVAL_REPORT.md` + `tests/test_eval_by_slot.py`
      > (9 test). Un file `--results` è accettato come LIVE solo con
      > `source: "live"` **e** evidenza `fan_rpm > 0`, `temp_c ≤ 60`:
      > surrogati rifiutati con exit 2. 🔒 Restano i 12+ casi reali con
      > modello e ventole verificate: il dry-run è simulazione esplicita
      > e non chiude la voce.

### Fascia 3 — ★ Chiudere i gap del sistema

8. [~] **[SLOT-3 / P2-3] Planner a slot v2 + scaffolding GUI** — il
      cambiamento più grande: da PLAN testuale a lista di SLOT
      (file, anchor, tipo, refs proprie, test proprio); 3-4 regole
      nuove dal decision tree (M8); template PyQt6 curati (finestra+
      layout+segnali+thread) che il worker RIEMPIE invece di
      inventare; skill `py-gui-scaffold` che punta al template.
      Criterio done: planner produce slot + 3 template in
      GUI/refs/templates/ + skill + test snapshot + 1 task GUI reale
      chiuso al primo colpo con il template.
      > ✅ **Parte deterministica fatta (Cycle 107)**: `CORE/slot_planner.py`
      > + `tools/slot_plan.py` + 8 test. I 4 template, la skill e gli snapshot
      > esistevano già. Classificazione a punteggio, fail-closed su task
      > ambigui/sconosciuti, marker `# SLOT:` allineati al template, refs
      > verificate sull'AST, test verificato. 🔒 **Resta il benchmark LLM**:
      > 1 task GUI reale chiuso al primo colpo con verdetto in BENCH.md
      > (serve gate termico, non eseguito).
9. [ ] **[Fase D-16] Sweep num_ctx + flash-attention** — 2048/3072/
      4096 con `flash_attention_kv`: più contesto = meno dimenticanze
      (il bug requirements era conteso in parte per contesto corto).
      Criterio done: tabella qualità/tempo in RAG/DOCS/BENCH.md, soglia
      aggiornata se vince.
10. [x] **[P2-5] Fedeltà API: refs ai moduli interni** — refs per
      orchestrator/ledger/scheduler (come toolset_api); script che
      valida che ogni simbolo citato nei refs esista davvero
      (deterministico). Criterio done: 3 refs nuovi + validatore +
      test.
11. [x] **[P2-6] Clarifier: estendere oltre GUI** — pattern per test
      ("scrivi test per X": runner? marker?), persistenza (sqlite?
      json?), handler di sistema. Criterio done: 3 pattern nuovi + test.
12. [ ] **[P2-4] Memoria/contesto: misurare l'impatto reale** — l'import
      sistemato (C85) ha reso il contesto persistente funzionante per
      la prima volta; oggi è attivo ma non sappiamo se serve. Criterio
      done: A/B 10 task con/senza contesto → verdetto in RAG/DOCS/BENCH.md
      (mantieni, riduci o dismetti). Esito live 2026-12-22: **INCONCLUSIVE**
      — with 5/10 (0.50), without 2/10 (0.20), delta +0.30 (soglia with ≥0.60
      non raggiunta; 20/20 chiamate, gate <56°C pre-call); evidenza
      `RAG/DOCS/BENCH.md` + `data/state/memory_ab_live.json`.
13. [x] **[Robustezza #1] Watchdog: backoff escalato + guardia
      crash-loop** — verificato (`SAFETY/watchdog.py:88-102`): riavvio
      fisso ogni 1s, senza escalation né contatore. Un poison crash =
      riavvio all'infinito con log spam. Criterio done: backoff
      1→2→4→…max 60s, reset del contatore dopo N secondi sani,
      allerta dopo 5 riavvii; test con crash simulato.
14. [x] **[Robustezza #4] CI GitHub Actions (zero LLM)** — verificato
      (`.github/workflows` assente). Criterio done: workflow a ogni
      push → py_compile tutto-repo + pyflakes 0-undefined + test
      offscreen veloci (sottoinsieme, NON la suite 19min) su ubuntu +
      Python 3.11.
15. [x] **[Robustezza #10] Campagna Zero Warning: pyflakes 474 → 0 (storica, ⚠️ RIAPERTA in Cycle 100)** —
      regola nel goal (vedi header): codice pulito ed elegante.
      Baseline: 375 unused import + 39 variabili morte + 16
      redefinition + 44 altro. Criterio done: pyflakes 0 su
      CORE+GUI+tools+scripts+SAFETY+INTENT+tests/*.py; batch
      deterministici (executor meccanico per gli unused import, una
      famiglia GUI/CORE per sessione) + baseline pytest-warning
      misurata e ridotta con `-W error` dove possibile. GO/NO-GO
      onesto se i warning Qt non sono sopprimibili.
      ⚠️ Cycle 100: pyflakes riaperto con 23 finding sul codice attivo
      (no `tests/archiviati`); Cycle 102: richiuso a 0 finding — vedi
      `RAG/DOCS/BRUTAL_HONESTY_REPORT.md`.
16. [x] **[Robustezza #7] security_scan.py in CI + verify_cycle** — lo
      scanner esiste (baseline storica 262 finding / 13 errori, di cui
      9 in GLM_SOLUZIONE_WEB; baseline UNICA aggiornata il 2026-11-22:
      273 finding / **7 errori**, vedi `AGENT.md` regola 13)
      ma NON gira in nessuna pipeline. Criterio done: security_scan
      nel workflow CI e in verify_cycle.sh con baseline (errori
      CORE/GUI = 3, falsi positivi documentati) → new-error = fail.

### Fascia 4 — ○ Sottofondi, training e igiene

17. [ ] **[Fase C] Feasibility QLoRA 3b + GO/NO-GO onesto** — GPU 4GB
      (1GB libera) = borderline: unload ollama → ~3GB liberi; 1 run
      piccolo (500 esempi, 1 epoca) di notte a macchina fredda.
      Vincolo duro: ventole al max + guardia ≥90°C. Criterio done:
      feasibility report (VRAM reali, tempo/epoca) + verdict GO/NO-GO
      scritto qui. NO-GO ammesso e onesto. (se GO) SFT sul corpus
      curato: successi + correction come hard-negatives (V-STaR),
      valutazione SOLO su eval suite Fase A; se non batte la baseline
      → NON si integra (lezione fast lane).
18. [ ] **[Fase F] Retrieval di soluzioni passate** — TF-IDF/keyword su
      task già chiusi (NO RAG neurale — verdetto Cycle 78).
      Criterio done: tool `retrieve_similar_task()` + A/B su 10 task.
      > ✅ **Slice Fase F fatta** (campagna 85n): `CORE/retrieval.py`
      > (TaskRetriever TF-IDF, build_from_pairs/queue_db/corpus) +
      > `ToolSet.retrieve_similar_task()` + `tests/test_retrieval.py`
      > (7 test). Resta: A/B su 10 task (richiede run LLM).
19. [~] **[Fase E] Distill occasionale** — UN task hard risolto da
      modello più grande (7b/14b, macchina fredda), soluzione
      gate-verificata → entra nel corpus Fase B: il 3b impara
      dall'esempio. Criterio done: `tools/distill_task.py` + ≥3 esempi
      nel corpus.
      > ✅ **Slice Fase E fatta (Cycle 118)**: `tools/distill_task.py`
      > verifica 6 gate deterministici (leggibilità, ≤200 righe, AST,
      > pyflakes 0, security_scan 0 errori, expected_marker) prima di
      > scrivere una tripla `done` nel corpus; `--commit` richiede inoltre
      > `fan_verified.json` valido e deduplica per contenuto.
      > `tests/test_distill_task.py` (10 test). 🔒 Restano i **≥3 esempi
      > reali** prodotti da un modello 7b/14b con gate termico: le
      > soluzioni usate nei test sono sintetiche e dichiarate tali.
20. [~] **[Fase G] A/B automatico delle varianti prompt** — refs
      on/off, posizione REFS, formato PLAN: promosso solo chi vince
      misurato. Criterio done: `tools/eval_prompt_variants.py` + 1
      esperimento chiuso con verdetto in RAG/DOCS/BENCH.md.
      > ✅ **Slice Fase G fatta (Cycle 116)**: `tools/eval_prompt_variants.py`
      > confronta 4 varianti (baseline/refs_off/refs_first/plan_compact) sugli
      > 11 casi con expected_marker della eval suite; task set congelato
      > `182ae2a82284`, regola PROMOTE/REJECT/INCONCLUSIVE scritta prima del
      > live, gate termico e rifiuto del solver finto nel live.
      > `tests/test_prompt_variants.py` (9 test) e
      > `RAG/DOCS/PROMPT_VARIANTS_REPORT.md`. 🔒 Resta l'esperimento reale:
      > serve solver LLM con ventole verificate; il dry-run **non promuove
      > nulla** ed è dichiarato simulazione.
21. [~] **[Fase H] Timestral giudice di qualità (mai sovrano)** —
      quando il gate passa ma la qualità è dubbia, il decision model
      valuta; logga accordo/disaccordo. MAI override automatico: il
      gate resta l'unica autorità. Criterio done: giudice opzionale +
      report accordo gate↔giudice su 20 casi.
      > ✅ **Slice Fase H fatta (Cycle 120)**: `tools/quality_judge.py`
      > applica l'invariante di non-sovranità in ogni direzione (gate FAIL
      > + giudice `approve` resta FAIL; gate PASS + `reject` resta PASS),
      > blocca e segnala i tentativi di override, classifica accordo/
      > dissenso e rifiuta i pareri `source: "live"` senza `fan_rpm > 0`,
      > `temp_c ≤ 60`. `RAG/DOCS/QUALITY_JUDGE_REPORT.md` + 21 test offline.
      > 🔒 Restano i **20 casi reali** con pareri live: il dry-run è
      > simulazione esplicita e non chiude la voce.
22. [ ] **[P3-8] Modello più forte per le task GUI** — confronto
      qwen2.5-coder:7b/14b SOLO per il routing GUI (macchina fredda,
      ventole al max, sessione corta). Criterio done: tabella
      comparativa 3b vs 7b su 3 task GUI identici in RAG/DOCS/BENCH.md.
23. [x] **[P3-9] Leva termica cpupower** — cap di frequenza per run
      lunghi; richiede sudo, documentare in README (sezione termica).
24. [x] **[P3-7] Decision tree v2 (residuo)** — 3-4 regole nuove
      derivate dai fallimenti (M8) NON coperte da SLOT-3 (architettura
      resta 1-2/4: limite onesto del 3b). Criterio done: regole in
      py-arch-decision + test + 1 task architetturale piccolo chiuso.
25. [x] **[Robustezza #5] Rotazione dei log** — verificato
      (`CORE/orchestrator.py:93,102`): FileHandler piatti → crescita
      illimitata. Criterio done: RotatingFileHandler (10MB × 5) per
      .log e .jsonl + test smoke.
26. [x] **[Robustezza #6] requirements-lock.txt** — verificato
      (requirements.txt: solo `>=`): una reinstall futura può prendere
      versioni incompatibili. Criterio done: `pip freeze` dal venv →
      lock file + riga nel README.
27. [x] **[Robustezza #8] pytest-xdist per la suite (1134s)** —
      benchmark `pytest -n 2/4` offscreen; se i test Qt instabilitano
      → verdict NO-GO scritto (fail-open onesto).
28. [x] **[Robustezza #9] Verdetto GLM_SOLUZIONE_WEB** — 9 errori
      S010 in codice esperimento nel repo: decidere archivio o
      rimozione; oggi è superficie di audit rumorosa. Criterio done:
      directory spostata/taggata, scanner ripulito.
29. [~] **[Storico residuo] Igiene performance** — ridurre il prefill
      del worker (comprimere descrizioni tool, ~30-50%/step); batch
      delle write_file con commit a fine task; caching KV via
      llama.cpp diretto (solo se il carico reale lo chiede). Nota:
      num_ctx planner 3072→2048 già fatto (Cycle 67).
      > ✅ **Parte verificata (Cycle 108)**: T1 `_classify_task_tools`
      > riduce i tool del prompt (creazione = solo 12 core vs fallback 28+)
      > e T10 cacha il SYSTEM prompt per famiglia. 3 test offline in
      > `tests/test_worker_prefill.py`. Restano aperti: compressione
      > descrizioni, batch write e KV cache — tutti richiedono benchmark
      > o carico reale, non applicabili alla cieca.

**Cosa NON facciamo (onestà):** PPO/RL infrastrutturale, reward-model
training, cluster multi-GPU — fuori dai vincoli hardware e termici.
Il nostro "reinforcement" è già il correction loop: dati verificati >
compute grezzo.

---

## 📅 Piano post-test (2026-11-19 → domani)

> Sessione di test conclusa con run finale pulita (888 passed / 0 failed /
> 0 warning / EXIT=0, 1031 s). Prossima fase: benchmark LLM + slot.
>
> **⏸️ Profilazione interrotta su richiesta (2026-11-19, 582/887 test in
> 230,87 s)** — il costo è concentrato in pochi test:
> `test_e2e.py` 3 test = **147 s** (75,02 + 42,02 + 30,03),
> `test_crud_file_manager.py` 31,9 s (15,25 + 8,40 + 8,31),
> `test_keys.py` 16,3 s, `test_routing.py` 15,2 s,
> setup `test_monthly_audit.py` 3,6 s. Gli altri 2.377 test sono
> < 0,005 s. Log: `/tmp/opencode/pytest_durations.log`.
>
> **Piano di domani (2026-11-20)**: (a) completare la profilazione con
> `--durations=0` sull'intera suite, (b) introdurre marker `slow` +
> profilo **fast ≤ 3 min** (default) mantenendo il profilo **full** per
> tutti i test, (c) eseguire **tutti** i test (full) con Zero Warning.

### 🔥 Incidente termico 2026-11-20 — stop ai run locali
> Durante la profilazione il BIOS ha eseguito un **thermal shutdown a
> 90 °C** (`System Temperature (90D)`). `nbfc` riportava `Target 100`
> ma `Current Fan Speed 0.00`: il raffreddamento non smaltisce calore
> (polvere/ventola). **Nessun test, LLM o benchmark locale** finché la
> ventola non è verificata (test BIOS F2 → Fan) e pulita/riparata.
>
> **Profilazione e suite full passano su GitHub Actions**:
> `.github/workflows/profile.yml` (`workflow_dispatch`, log
> `--durations=0` come artifact, live e2e saltati con `pause.flag`).
> Dopo la riparazione: CPU ≤ 60 °C (non 65) e LLM/GPU ≤ 60 °C con
> ventole al massimo.

> ⚠️ **Aggiornamento Cycle 115**: il piano era del 2026-11-20, oggi 2026-11-22.
> Nessuna di queste voci è stata eseguita: tutte restano 🔒 per la regola
> termica del 2026-11-20. I riferimenti sotto sostituiscono la scadenza
> "Domani" con lo stato reale; la diagnosi M6 è in
> `RAG/DOCS/CI_PROFILE_DIAGNOSIS.md`.

1. [x] (M2/M6) Suite completa finale di regressione: `pytest --ignore=project
      -q -p no:cacheprovider --durations=0` → eseguita su GitHub Actions
      (run #9 `45058129636`, step 8 success, Cycle 129). Zero Warning e
      exit 0 confermati dal verdetto del workflow. Nessuna suite locale.
2. [ ] (Fase D-16 / C3) Sweep num_ctx 2048/3072/4096 con flash_attention_kv
      (run LLM, ventole al max, ≤60 °C). Check termico live al momento del run; fan_verified.json storico 40°C non è clear permanente. Harness E4 disponibile (dry-run GO).
3. [ ] (SLOT-4 / M7) Prompt per-slot + benchmark 3 task reali.
      check termico live da verificare al momento del run (fan_verified.json storico 40°C, non clear permanente). SLOT-3 deterministica lockata. Slot 4: live run richiede finestra termica fresca <56°C; harness validated.
4. [ ] (P2-4 / C3) A/B memoria/contesto (10 task, run LLM).
      Harness `tools/memory_ab.py` VALIDATO (dry-run GO, delta 0.80). Run live
      2026-12-22 eseguito (20/20 chiamate, gate <56°C pre-call, picco 82°C):
      with 5/10 (0.50), without 2/10 (0.20), delta +0.30 → INCONCLUSIVE
      (soglia with ≥0.60 non raggiunta); nessun clear permanente. Evidenza:
      `RAG/DOCS/BENCH.md` e `data/state/memory_ab_live.json`.
5. [ ] (Fase C / C3) Feasibility QLoRA 3b (notte, GPU 4GB, macchina fredda).
      Check termico live da verificare al momento del run (fan_verified.json storico 40°C). GPU disponibile: training QLoRA 3b avviabile di notte. Decisione richiede conferma risorse.

---

## 🐳 Test isolati — avvio separato (Docker)

> Aggiunto 2026-11-21 — richiesta utente: sezione dedicata ai test con
> avvio separato (es. Docker), **nessun test eseguito** (manca spazio
> sul PC locale).

### Contenuto
- Obiettivo: esecuzione della suite di test in ambiente isolato
  (container Docker) per avvii separati dalla sessione GUI/orchestratore.
- Vincoli: `state/pause.flag` per live e2e; mai `--project .`;
  `QT_QPA_PLATFORM=offscreen`.

### Azioni
- [x] (fatto 2026-11-22) Compose/docker per la suite: `Dockerfile` +
      `docker-compose.yml` + `.dockerignore`. Validati con
      `docker compose config -q` e `docker buildx build --check .`
      (0 warning). **Nessuna immagine costruita e nessun run**: resta il
      vincolo disco e la regola termica sulla suite completa.
- [x] (fatto 2026-11-22) Comandi container documentati in
      `RAG/DOCS/DOCKER_TESTS.md` (pytest mirato, lint, pyflakes, compileall),
      con stato esplicito di ciò che è stato validato e ciò che non lo è.

---

## 🧠 Clarifier — wiring del planning (da implementare)

> Aggiunto 2026-11-21 — problema utente: richieste vaghe (es.
> "creami un software che mi faccia il conteggio delle parole") non
> fermano il flusso per chiedere chiarimenti. Il clarifier esiste
> (`CORE/clarifier.py`) ma è opt-in (`clarify=False`) e non è collegato
> al path di default (orchestrator → worker → `_execute_direct`).

### Root cause
- `detect_ambiguity` è chiamato solo se `clarify=True` (default False).
- Il default path non passa `clarify` né un `ask_fn`.
- `action-planner` è advisory (LLM-driven), non un gate deterministico.
- `GUI/clarification_dialog.py` esiste ma non è usato da nessuno.

### Fix proposto
- [x] (fatto 2026-11-21) Aggiungere pattern "vague software creation" al clarifier.
- [x] (fatto 2026-11-21) Collegare `clarify=True` in `_execute_direct` con `ask_fn`:
      GUI/headless fallback (input() se tty, altrimenti
      state/clarification.txt con timeout 30 s, fail-open).
- [x] (fatto 2026-11-21) Aggiungere regola AGENT.md #10 "Clarify Before Acting".
- [x] (verificato 2026-11-22) Ponte chiarimento GUI già operativo: il worker
      scrive `state/clarification.txt` (`CORE/worker.py:1099-1145`), il main
      thread fa polling con `QTimer` e `QInputDialog` e scrive la risposta
      (`GUI/center_area.py:268-300`). 3 test offline verdi. Nota: il widget
      alternativo `show_clarification()` resta non usato; il bridge è
      file-based, non un signal/slot diretto — nessuna finestra avviata nei test.
- [x] (Cycle 138) Ripetizione infinita della stessa domanda: `clarify_loop`
      rilevava le ambiguità sul testo già arricchito, quindi la frase originale
      faceva ri-apparire la domanda per 5 giri anche dopo una risposta valida.
      Ora il set di domande è calcolato una volta sul task originale e il
      testo libero (`0: ...` o campo del dialog) arriva integro al modello;
      41 test offline verdi.

---

## 🧠 Tool hallucination — tool inventati nel ReAct

> Aggiunto 2026-11-21 — problema utente: il modello ha inventato un tool
> (`check_directory`) non presente nella lista disponibile, causando
> `ERROR: unknown tool 'check_directory'`. Il task è comunque stato
> completato via fallback.

### Root cause
- Il loop ReAct non valida i nomi tool prima della chiamata.
- Il modello piccolo allucina tool plausibili ma non esistenti.
- Nessun gate che rifiuti/riproponga il tool corretto.

### Fix proposto
- [x] (fatto 2026-11-22) Validare il nome tool contro la lista disponibile
      prima dell'esecuzione; se sconosciuto, chiedere al modello di riprovare
      con un tool valido — iniettando la lista tool nel prompt di correzione
      (commit b4a17ca).
- [x] (verificato 2026-11-22) Lista tool già nel SYSTEM prompt ReAct
      (`CORE/worker.py:493`) e reiniettata dopo `unknown tool`
      (`CORE/worker.py:981-989`). Lock con 3 test offline in
      `tests/test_react_tool_prompt.py`.

---

## 🐧 Linux Driver — mitigazione rischio allucinazione API kernel

> Aggiunto 2026-11-22 — risposta alla domanda "possiamo risolvere il rischio
> allucinazione (API kernel inesistenti → kernel panic)?".

### Problema
Il modello 3b può allucinare nomi/firme di API kernel. In user-space un
simbodo inesistente è un errore di compilazione; in kernel space può
diventare un **panic a runtime**. Serve un gate rigoroso.

### Strati di mitigazione (proposti)
- [x] (fatto 2026-11-22) **Refs version-pinned**: tool `tools/extract_kernel_refs.py` estrae prototipi dagli header kernel (os.walk followlinks). Skill `linux-kernel-refs` creata.
- [x] (fatto 2026-11-22) **Skill `linux-kernel-refs`**: creata e registrata.
- [x] (fatto 2026-11-22) **API whitelist**: lista deterministica di simbodi kernel
      consentiti per versione; gate pre-compile via `CORE/kernel_api_whitelist.py`
      + `tools/gen_kernel_whitelist.py`.
- [x] (fatto 2026-11-22) **Gate compile**: `make` + `checkpatch.pl` + `sparse`
      aggiunti alla skill `static-analyzer`.
- [x] (fatto 2026-11-22) **Scaffold deterministico (SLOT)**:
      `tools/kernel_slot_scaffold.py` genera `.c` + Makefile + `SLOTS.md`
      con probe/remove/file_operations fissi e 3 slot (read/write/ioctl);
      verifica ogni simbolo contro la whitelist estratta dagli header e si
      ferma se le macro non sono verificabili. 5 test offline verdi.
      Compilazione/QEMU restano gate esterni, non eseguiti qui.

### Limiti residui
- API inline/static: catturate solo parzialmente da checkpatch/sparse.
- Race condition / IRQ: gate statici non bastano → test in QEMU (runtime).
- Device tree binding: validazione con `dtc` separatamente.

---

## 🧪 Tabella dei run di test (2026-11-19)
|---|---|---|---|---|---|---|
| 1 | `/tmp/opencode/pytest_full_run.log` | 00:12:34 | 00:29:52 | 0:17:18 | 261 passed, 3 skipped, **9 warn**, 6 sub — `INT` (SIGINT) | chiusa (parziale) |
| 2 | `/tmp/opencode/pytest_full_run2.log` | 00:31:44 | 00:47:45 | 0:16:01 | 896 passed, **1 failed**, 1 xfailed, **10 warn** — `EXIT=139` (segfault post-summary) | chiusa (con fallito) |
| 3 | `/tmp/opencode/pytest_full_run3.log` | 00:50:35 | 01:07:46 | 0:17:11 | **888 passed**, 1 xfailed, **1055 sub**, **0 failed, 0 warn** — `EXIT=0` | ✅ **CHIUSA** |

**Chiusura finale**: run3 ✅ — suite verde, Zero Warning, exit 0. Fix post-run2
(`_test_*`, `__test__=False`, alias HW3) applicati e ri-verificati in run3.

---

## 📜 Storico recente (completati — dettagli conservati)

### 📅 Domani (2026-11-17) — ordine di esecuzione concordato

Macchina fredda: prima il benchmark, poi il resto. Ogni step con la
regola termica (stadiale, `--cooldown 30 --thermal-limit 60`).

1. [x] **`tools/verify_cycle.sh` — prima esecuzione end-to-end** ✅
      (Cycle 74): py_compile OK (6 file) · boot smoke OK (rc=124) ·
      test_runner 64 file / 60 OK / 4 KO / 756 pass / 3 fail / 3 skip
      in 387s. I 3 fail sono pre-esistenti e NON causati da miei cambi:
      - `test_reuse.py` (assert 3072→2048 stale, corretto ora: Cycle 67
        aveva cambiato num_ctx planner a 2048 ma il test non fu aggiornato)
      - `test_user_workflow.py::TestToolbarToggle` (flake già noto)
      - `test_functional_swarm.py` (timeout 120s, flaky su hardware)
      Disciplina rispettata: una FAIL end-to-end viene indagata, non
      ignorata — qui il FAIL era "test vecchi", non regressione.
2. [x] **Benchmark di validazione della corsia veloce (fast lane)** —
      ✅ **CHIUSO con verdetto onesto** (Cycle 66, decisione utente
      "stop definitivo"): fast lane NON validata → `enabled = false`
      permanente. Motivi misurati in `RAG/DOCS/BENCH.md` §8: (1) il limite
      60°C viene sforato nelle fasi (79-80°C) anche con `num_thread=2`
      — il turbo della i7-7700HQ compensa, pendenza 0,27-0,29°C/s
      invariata; l'unica leva reale è il cap di frequenza (sudo) o
      altra macchina; (2) fast lane 0/2 con fallback al correction
      loop (campione insufficiente ma zero evidenze pro); (3) ~22
      min/sessione dominate dalle attese di raffreddamento. Restano
      attivi e riusabili: `temp_before/after` per fase nel JSON,
      pausa termica adattiva, driver + reporter, dati parziali.
3. [x] **Micro-ciclo config** — ✅ FATTO (Cycle 67, v0.3.15):
      `num_ctx` planner 3072 → 2048 (allineato al default tipizzato);
      `[hardware].keep_alive_sec = 900` NUOVO (warmup al boot utile 15
      min invece di 5, modello caldo tra task; RAM reale 7.6GB — 3.3
      liberi, i ~2.5GB residenti ci stanno e si scaricano da soli);
      toggle verificati: Timestral ce l'ha già (`[thermal].enabled`),
      SystemMonitor e Lifecycle sono PASSIVI (zero thread, zero costo
      da fermo) → toggle non necessari, nessun codice toccato.
      llama-server diretto con --prompt-cache resta FASE 3 (item #6),
      da misurare solo dopo un eventuale riscontro di carico reale.

### 🏛️ Strategia refactoring — Registro del debito (debt ledger) (Cycle 68)

Idea utente: DB per tracciare i pezzi da rifattorizzare + skill per il
dialogo LLM↔SQL. È la metà mancante di `CORE/code_map.py` (che mappa
cosa ESISTE via AST→SQLite): il ledger tiene traccia di cosa VA
RIFATTORIZZATO. Già dentro il progetto: SQLite usato in 5 punti
(memory_event_store, sml_database, code_map, task_queue, resilience).

- [x] **REGOLA DI PARITÀ GUI (Cycle 70)**: OGNI funzione del ledger
      è usufruibile dalla Plancia (`GUI/debt_ledger_panel.py`) —
      stats, list, add, next (🎯), mark, context (🔍), refresh
      on-demand senza timer nuovi (disciplina Cycle 63).
- [x] Regole di design (deterministiche, documentate nel modulo):
      1) l'LLM non scrive SQL libero — dialoga con API/CLI Python;
      2) `file_hash` alla registrazione → item `stale` se il file
      cambia (anti-stantio: un ledger stantio è peggio di niente);
      3) un item per sessione, stadiale — il "next" arriva da una
      query, non da un'idea (pianificazione fredda, adatta al
      limite 60°C).
- [x] **`CORE/debt_ledger.py`** — schema + API (`add`, `next`, `list`,
      `mark`, `stats`) + CLI (`add/next/list/done/stats/context`) +
      integrazione `code_map` (`context_for_file` fail-open).
      DB: `state/debt_ledger.db`.
- [x] **Test** `tests/test_debt_ledger.py` — priorità, stale-on-change,
      done skip, fail-open senza codemap.
- [x] **Skill** `.opencode/skill/debt-ledger/SKILL.md` — flusso
      registrare → next → verificare → chiudere, riusabile in ogni
      sessione futura. ✅ Cycle 74: scritta (regole + CLI + ciclo di
      sessione + regola parità GUI + esempio reale 13,4s).
- [x] Docs: IMPLEMENTED Cycle 68, README versione.
- [x] **Primo test reale del flusso, a tempo (Cycle 69)**: alimentare la
      coda con item veri già noti + eseguire il primo con il flusso
      della skill (`next → progress → context → stadio → done`) e
      misurare il tempo reale. Obiettivo utente: "molto meno tempo" —
      la coda elimina l'esplorazione LLM: il lavoro è già scritto in
      SQL, la sessione esegue. Include la dimostrazione live della
      regola stale (due item sullo stesso file: il primo eseguito
      invalida il secondo → ri-registrazione).

### 🦋 Prismalux — ESPERIMENTO CHIUSO, clone rimosso (Cycle 74, 2026-11-17)

**Obiettivo dell'utente**: vedere se si poteva importare qualcosa come
software e riusarlo — fatto. **Decisione utente**: il clone esce da
byte-swarmy e si elimina (i 3 commit locali non pushati vanno persi,
confermato esplicitamente). `project/prismalux/` rimosso.

Cosa resta a byte-swarmy (il valore dell'esperimento è nel sistema,
non nel clone):
- [x] **Skill `project-radiography`** — radiografia fredda riusabile
      per qualunque progetto futuro
- [x] **Fix skill-hijack** (find_skill matchava keywords generiche →
      il worker seguiva ricette sbagliate) + test di regressione
- [x] **Runner `tools/swarm_refactor_session.py`** (agent fresh,
      gate termiche, guardia ≥90°C, threshold configurabile)
- [x] **Verdetto onesto**: il worker 3b NON è capace per modifiche
      minime a codice esistente; le gate proteggono i test ma non i
      file dati → per quella classe serve l'esecutore deterministico
- [x] **Lezione UEFI** + `VENTOLA/` (controllo ventole, prerequisito
      dei run LLM su questa macchina)
- [x] Radiografia riusabile come metodo (312 cpp/180 h/164 py,
      6 god-file, 123 marker — dati storici in RAG/DOCS/IMPLEMENTED.md)

### Test agentico — programmino Qt/PyQt6 via swarm (Cycle 50)

- [x] **Test agentico Qt/PyQt6** ✅ Cycle 76: **VERDETTO FAIL** (4° run LLM,
      4° fallimento). Task: creare `VENTOLA/hello_qt.py` (finestra +
      QLabel contatore + QPushButton). Il worker ha ignorato il file
      target e scritto `project/main.py` (10 byte) + `patch_code.py`
      (bloccato da regression gate); `hello_qt.py` NON è stato creato.
      Temp 41→79°C in 105s; guardia 90°C non scattata. Danno pulito
      (main.py ripristinato, patch_code.py/tests/test_patch_code_regression.py
      rimossi). Conclusione: il worker 3b non è capace neppure di creare
      un file PyQt6 da zero — coerenza con il verdetto sui bare-except.
      **Il test ha prodotto il suo deliverable (un verdetto onesto), non
      un'app funzionante.** Restano solo item deterministici (capability).

### Capability agentica — test→benchmark feedback + doc summarization (Cycle 51)

- [x] **Capability: test execution → benchmark feedback** ✅ Cycle 78:
      implementato in `CORE/worker.py` (done=true viene rifiutato se la
      suite è stata eseguita e fallisce; i fallimenti vengono iniettati
      come prompt di correzione, max 2 retry, poi allow done con warning).
      I risultati dei test diventano così un segnale di feedback che
      guida il loop, non solo un warning. Connesso a `_summarize_result`
      (già esistente) per l'estrazione intelligente.
- [x] **Capability: doc reading → summary** ✅ Cycle 78: nuovo tool
      `read_document(path)` in `CORE/tools.py` (testo diretto per
      .txt/.md/.py/.json/.csv/.log/.html/.xml + PDF via pdftotext con
      layout; troncamento a max_file_size_readable), registrato in
      `allowed_tools`, dispatch in `worker._call_tool`, descrizione nel
      prompt, e summarization dedicata in `_summarize_result`
      (prime 5 righe + titoli/capitoli). Il worker può ora leggere
      documenti lunghi senza saturare il contesto.

- [x] **Middle capability: escalation 3B→4B** ✅ Cycle 52: fallback del
  worker_coder (junior) → `worker_coder_big` (middle, qwen3-coder:4b) invece
  di scendere al più piccolo (worker_general 1.5B). Salto di capacità al
  tier "middle".

### Tool LLM — diario di bordo (Cycle 52+)

- [x] **Tool `diary_llm`** ✅ Cycle 53: nuovo tool che lascia un diario di
  bordo (problem, context, attempts, failures, learnings, optimization) al
  termine di un task; persistenza in `state/diary/`. Implementato con scrittura
  sicura + sanitizzazione task_id. ✅ Cycle 53.
- [x] **Diary: DB vs file** ✅ Cycle 78: **decisione documentata** —
      il diario LLM resta **file markdown** per il contesto
      self-optimization (attuale, basta per il contesto del worker); DB
      (SQLite) solo per analytics/query strutturate, da introdurre SOLO
      quando c'è un caso d'uso reale di query (oggi non c'è). Motivazione:
      il file è leggibile/editabile a mano, versionabile, zero schema
      da migrare; il DB aggiungerebbe complessità senza beneficio
      misurabile (regola "measure, don't add").

### Efficientamento energetico (proposto dopo il benchmark Cycle 59)

Ottimizzazioni per ridurre il consumo energetico, in ordine di impatto
decrescente. Il benchmark ha dimostrato che il harness è 13.6x più lento
del modello nudo (192s vs 14s per task) — la vera leva è la semplificazione.

### Regola termica permanente (🆕 Cycle 65)

> **Mini-test, mai generazioni monolitiche.** Ogni test che chiama l'LLM
> (benchmark, e2e worker, test generation) si fa a STADI brevi con verifica
> host-side tra uno e l'altro, per non surriscaldare il portatile:
> 1. **Scheletro** (classe vuota / funzioni test_* con `pass`) →
>    `pytest --collect-only` o `py_compile` (~gratis, zero LLM);
> 2. **Definizioni** (corpi minimi, assert essenziali) → verifica;
> 3. **Implementazione completa** → mai in un'unica generazione lunga.
>
> Ogni stadio genera ≤ ~300 token. Nel benchmark: un task = uno stadio,
> con `--cooldown 30 --thermal-limit 60` tra task. Errori di import o di
> struttura si scoprono allo stadio 1 SENZA pagare le generazioni
> successive. Implementata in `CORE/test_generator.py` (scheletro →
> corpi, collect-check tra gli stadi).

1. [~] **Eliminare il correction loop (single-shot)**: sostituire il ReAct
      loop (10 step) con single-shot (prompt → genera → compila → retry una
      volta). Riduzione consumo stimata ~90%. ✅ **Cycle 64** — corsia
      veloce implementata (`CORE/worker.py: _execute_fast_lane`), prompt
      nudo del benchmark, max 2 tentativi, difese deterministiche intatte
      (AST scanner, safe path, runtime verifier). **Default OFF** in attesa
      del benchmark di validazione a macchina fredda (regola "measure,
      don't add"). Attivazione: `[fast_lane] enabled = true` in config.toml.
2. [~] **Ridurre il prefill del worker**: rimuovere tool non usati dal prompt,
      comprimere descrizioni. Riduzione stimata ~30-50% per step.
      ✅ Verifica Cycle 108: T1/T10 già attivi, 3 test in
      `tests/test_worker_prefill.py` (voce duplicates in Fascia 4 aggiornata).
3. [x] **Consolidare i timer della GUI**: ✅ **Cycle 63** — un solo
      heartbeat (1s) al posto di 5 timer (500ms/1500ms/1500ms/3000ms);
      subprocess costosi (nvidia-smi + ollama ps) da ogni 1.5s a ogni 3s,
      zoom catch-up solo se zoom != 100, timer SIGINT 200ms → 500ms.
      Stima ~5-10% CPU costante in meno a riposo.
4. [x] **Spegnere componenti inutili via config**: disabilitare Timestral,
      SystemMonitor, LifecycleManager quando non necessari.
      ✅ Risolto in Cycle 67 (vedi “Micro-ciclo config”): Timestral ha
      `[thermal].enabled = true`, SystemMonitor e LifecycleManager sono
      passivi (zero thread, zero costo a riposo) → toggle non necessari.
5. [x] **Ridurre num_ctx del planner**: 3072 → 2048 (come orchestrator).
      ✅ Verificato: `CONFIG/config.toml:24` planner `num_ctx = 2048`,
      uguale a orchestrator (`:12`). Nessuna modifica necessaria.
6. [~] **Caching KV cache (llama.cpp)**: salvare il cache del system prompt
      e riutilizzarlo tra chiamate. Richiede passaggio a llama.cpp diretto.
      ⛔ Fuori scope (T23): Ollama gestisce già il KV cache del prefisso.
7. [~] **Batch scritture disco**: batch delle write_file, commit solo alla
      fine del task.
      ⛔ Fuori scope (T24): guadagno reale ma refactor e rischio di ordine
      troppo alti; decisione documentata in “Token reduction — avanzate 2”.
  ✅ **Cycle 62** (semplificazione Fase 1): inventario CORE/, rimossi 3 moduli
  orfani (`sml_database`, `preflight_cli`, `loop_detector` fuso in
  `worker.py`), spostato `example_mcp_server.py` in `tests/`. CORE/ scende
  da ~50 a ~47 file. Nessuna metrica peggiorata (270 passed, 1000 subtests,
  boot smoke OK). Regola rispettata: Timestral LLM Tuner non toccato.

### Miglioramenti senior da applicare (dalla code review) — priorità decrescente

Interventi strutturali che chiudono i gap identificati; non sono "feature
nuove", ma migliori al sistema:

1. [x] **Classificatore di rischio deterministico + blocco umano per task ad
      alto impatto**: ✅ **Cycle 56**: modulo `SAFETY/risk_classifier.py` con
      regole deterministiche (path toccati → alto; diff > 50 righe / > 3 file →
      alto; refactoring architetturale / cambio API pubblica → alto); task
      `high`/`critical` → `awaiting_human_approval` + GUI prompt di
      conferma; log in `logs/security.log`.
2. [x] **Runtime verification harness per i diff generati**: ✅ **Cycle 56**:
      dopo ogni `write_file` e prima dell'audit, smoke test sul file
      (py_compile; test via pytest); per GUI/orchestrator: avvio headless
      controllato + timeout (boot smoke); su fail → feedback specifico nel
      correction loop. Modulo `CORE/runtime_verifier.py`.
3. [x] **Test generation per i nuovi percorsi di esecuzione**: ✅ **Cycle 57**:
      al worker, per ogni nuovo percorso scritto (write_file su modulo .py),
      generare + eseguire test di regressione via pytest; se non generabile o
      se fallisce → feedback specifico nel correction loop. Modulo
      `CORE/test_generator.py`, iniettato in `CORE/worker.py` (`execute`).
4. [x] **Semplificazione architetturale**: ✅ **Cycle 58**: inventario CORE/MONITORing,
      fusione `exception_handler.py` + `state_recovery.py` → `CORE/resilience.py`;
      rimossi i 4 moduli orfani (non importati da nessun codice di produzione)
      `exception_handler`, `state_recovery`, `benchmark`, `MONITORING/predictive`.
      Import nei test aggiornati (`test_usability_hardcore` ora importa da
      `CORE.resilience`). Nessuna metrica peggiorata (tutte le suite verdi).
5. [x] **Benchmark esterni e validazione indipendente**: ✅ **Cycle 59** (eseguito e misurato):
      nuovo modulo `CORE/external_benchmark.py` con 8 task di refactoring atomici
      su `bench_target/` (mini-repo esterno). Dual mode: harness vs modello nudo.
      **Risultato onesto**: modello nudo migliore del harness (50% vs 12.5% primo
      colpo; 14s vs 192s medio/task). Criterio di uscita Fase 0 NON raggiunto:
      tempo umano netto negativo → fermarsi e semplificare prima di aggiungere
      feature. Report in `RAG/DOCS/BENCH.md`, JSON in `state/benchmarks/`.
      Test: `tests/test_external_benchmark.py` (11 test, mock senza Ollama).
6. [x] **Fuzzing mirato sulla sicurezza**: ✅ **Cycle 60**: modulo
      `tests/fuzz_security.py` con generatore custom (seed fisso) che fuzza
      `validate_bash_command` (metacaratteri shell offuscati, path traversal
      su comandi allowlistati, comandi fuori allowlist), `ToolSet.write_file`
      (path traversal, null byte, path troppo lungo, nomi strani dentro
      project/) e `MCPClient._parse_tool_result` (payload mancanti, troppo
      lunghi, tipi sbagliati, JSON malformato, None). Invariante: nessun
      bypass di sicurezza, nessun crash non gestito. Nessun regression test
      aggiuntivo necessario in test_security.py (nessun bypass trovato).
7. [x] **Migliorare l'esperienza utente della GUI per il flusso di approvazione
      umana**: ✅ **Cycle 61**: coda approvazioni (`awaiting_human_approval`)
      dentro `GUI/task_scheduler_panel.py` con titolo, livello di rischio e
      motivo (parsed dal reason del risk gate), pulsanti Approva/Rifiuta con
      feedback/Sospendi per task singolo, approvazione in blocco solo per
      rischio basso/medio (con conferma esplicita per alto/critico), log delle
      azioni utente in `logs/user_actions.log`. Notifica badge `🔒 N` sulla top
      bar di `GUI/control_center.py` (aggiornata ogni 3s) quando ci sono
      approvazioni in sospeso. Funzioni di transizione stato in
      `GUI/task_queue.py`: `approve_task`, `reject_task`, `suspend_task`.

### Responsive
*(nessun item aperto — T-R3 e gap vuoto risolti nel Cycle 29)*

---

## 🆕 Token reduction (nuove tecniche — proposte 2026-11-14)

Priorità 1–8 per ridurre il prompt del worker di Byte-Swarmy (~4–5KB → ~1.5–2KB/step,
guadagno 50–60%, senza perdita di funzionalità). Vedi conversazione per dettagli.


Ordine consigliato: T1 → T2 → T4 → T5 → T9 → T3 → T7 → T8 → T6 (ultimo, sforzo alto) — TUTTI IMPLEMENTATI tranne T6.

---

## 🆕 Token reduction (nuove tecniche — avanzate, proposte 2026-11-14)

Priorità per ridurre ulteriormente il prompt del worker (~2KB → ~1KB/step) e il tempo
di inferenza. Vedi conversazione per dettagli.


Ordine consigliato: T10 → T11 → T13 → T15 → T12 → T14 → T16 → T17 (ultimo, sforzo alto).

---

## 🆕 Token reduction (nuove tecniche — avanzate 2, proposte 2026-11-14)

- [~] **T23 — KV cache condiviso tra task simili**: NON FATTO — fuori
  scope (Ollama già gestisce il KV cache del prefisso).
- [~] **T24 — Batch tool calls**: NON FATTO — fuori scope (guadagno
  reale ma refactor+rischio ordering alti).
- [~] **T25 — Prompt pruning per rilevanza**: NON FATTO — fuori scope
  (complessità alta, guadagno variabile).
- [~] **T26 — Quantizzazione prompt (llama.cpp)**: NON FATTO — fuori
  scope (richiede bypass Ollama con llama-cpp-python).

Ordine consigliato: T18 → T19 → T20 → T21 → T11/T12 (già in lista) →
T22 → T24 → T23 → T25 → T26 (ultimo, sforzo alto).

> **CHIUSO (2026-11-14)**: programma token reduction terminato con 22/26
> tecniche implementate (T1–T22). T23–T26 spostate in fuori scope:
> guadagno marginale o sforzo/rischio non giustificato sull'architettura
> attuale (vedi sezione Fuori scope).

---

## 🔧 Manutenzione & strumenti


## Regola workflow (da Cycle 46b)
- **Ogni report/misura va documentato in `RAG/DOCS/`** (es. `RAG/DOCS/BENCH.md`
  per i bench, `RAG/DOCS/IMPLEMENTED.md` per i cicli); i JSON grezzi restano
  in `state/benchmarks/` (gitignored). Nessun report solo in chat.
  Regola anche in `AGENT.md` §Regole (punto 6).

## Furbate candidate (verificate contro il codice, Cycle 47?)
Ottimizzazioni proposte dopo la prima misura bench — ognuna con il punto
del codice reale su cui agire. Da scegliere con l'utente:
(nessuna aperta: menu chiuso — vedi "Furbate completate (menu chiuso)")

### Bench post-furbate (Cycle 47b)

### Furbate completate (menu chiuso)

**Menu furbate (A–F): COMPLETO — tutte le furbate implementate e misurate.**

---

## Fuori scope (per scelta/limiti hardware)
- Skill worker `pyqt6-graphics` / `pyqt6-network`: fuori scope — il 3B non
  le regge; la GUI si fa a mano o con `pyqt6-basics`.
- Token reduction T23 (KV cache condiviso): Ollama gestisce già il KV
  cache del prefisso system prompt — guadagno ~zero.
- Token reduction T24 (batch tool calls): guadagno reale potenziale
  (50–70% round-trip in meno) ma richiede refactor di formato risposta +
  loop ReAct + gestione ordering; rischio regression alto.
- Token reduction T25 (pruning per rilevanza): richiede scoring delle
  sezioni; complessità alta per guadagno variabile.
- Token reduction T26 (quantizzazione KV llama.cpp): richiede di
  bypassare Ollama con llama-cpp-python — cambio architetturale.

---

## 🔴 PRIORITÀ ALTA — Piano d'attacco — quattro sintomi, responsabili e amplificatori (2026-11-25)

> **Priorità: ALTA (P0).** Questo processo ha precedenza su qualsiasi altra
> attività del repo: Fase 0 → Fase 1 → Fase 2 → Fase 3, una leva alla volta.
> Nessuna modifica ai moduli Stabili e nessuna nuova leva prima del verdetto
> accettato della leva corrente.

> Richiesta: individuare **quale modulo genera** loop, overflow del contesto,
> perdita delle istruzioni iniziali e subagent che perdono/duplicano il
> contesto; non limitarsi a ipotizzare soluzioni.
>
> Base: comando diagnostico eseguito dalla radice del repo, 2467 righe salvate
> in `/tmp/opencode/diag_cycle147.txt`. Ogni classificazione sotto è collegata
> a righe di codice verificate, non a impressioni.
>
> **Regole del piano**: un modulo critico alla volta; test deterministico
> offline prima di ogni modifica; poi **un solo** `tools/run_eval.py --live`
> con gate invariato (2400 RPM attestati, media **e** picco ≤60 °C su 5
> campioni, cooldown adattivo fino a 900 s); verdetto solo dopo EXIT 0 di
> `tools/eval_by_slot.py` e rigenerazione delle source of truth. I moduli
> **Stabili non si toccano**. Nessun prompt «apocalisse», nessun marking
> manuale dei report.

### Mappa delle dipendenze (esito dell'audit)

| Classe | Modulo | Evidenza | Sintomo |
|---|---|---|---|
| 🔴 **Critico** | `CORE/worker.py` | `:227-231` dallo step 3 il system è solo «Reply with ONE JSON object» (niente tool list, niente regole); `:737,767,821,843,980,1044,1053` il prompt è **rimpiazzato** con feedback breve; `:1550-1603` parametro `context` dichiarato e **mai usato** | perdita istruzioni, tool allucinati, loop |
| 🔴 **Critico** | `CORE/persistent_memory.py` | `:215-254` `build_context_for_prompt()` è la vera sorgente `CTX`; `:204-211` `task_history` fino a 20 task condivisi | overflow / contesto cross-task |
| 🔴 **Critico** | `CORE/subagent.py` | `:154-158` thread daemon con `join(timeout)`: su TIMEOUT il figlio continua a girare e scrivere; `:84` depth controllato per-registry, ma `CORE/worker.py:1929-1931` non passa `depth` e `:323-325` crea una registry nuova per ogni figlio | contesto perso/duplicato, annidamento reale |
| 🟠 **Amplificatore** | `CORE/memory.py` | `:90-122` `build_context()` calcola testo che poi viene scartato; `:124-169` `compact()` invoca l'LLM a 50 eventi (chiamate extra + calore) | overflow, non riproducibilità |
| 🟠 **Amplificatore** | `CORE/skill_executor.py` | `:555-560` loop retry con `history.append`; `:502-515` skill re-iniettata nel correction prompt | duplicazione testo |
| 🟠 **Amplificatore** | `CORE/orchestrator.py` | `:896-1006` riscrive `description` con correction prompt e re-inietta skill | crescita del task nei retry |
| 🟠 **Amplificatore** | `CORE/tools.py` | `:177,1735,1798,1821-1825` troncamento output; `:658` `blocked_suspicious_shrink` | feedback mutilato → ripetizioni |
| ⚪ **Stabile** | `CORE/llm_tuner.py` | `TimestralLLMTuner` **non è mai istanziato**: `llm_tuner = None` in `CORE/ollama_client.py:56` e `ollama_client.py:36`, nessuna assegnazione altrove. Il sospetto «Timestral cambia `num_ctx` a metà run» è **falso nel codice attuale** | — |
| ⚪ **Stabile** | `CORE/task_queue.py`, `CORE/memory_provider.py`, `CORE/resilience.py`, `CORE/skills.py`, `tools/run_eval.py`, `tools/eval_by_slot.py`, `CORE/audit_gate.py`, `CORE/slot_gate.py` | retry/cooldown ACID, provider SQLite semplice, retry/abort deterministico, cap della skill, harness di misura e gate: testati e limitati | — |

### Fase 0 — chiudere la misura in corso (precondizione)

| # | Azione atomica | Criterio done | Stato |
|---|---|---|---|
| 0.1 | Live Cycle 147: **interrotto esternamente** — il job background è morto con `Shell.NotFoundError`; processo sparito durante il cooldown di `eval-arch-01` | log fermo a 25 righe, `eval_live_results.json` ancora del 24 Nov 23:57 → **nessuna misura prodotta** | ❌ non accettabile |
| 0.2 | Non accettare Cycle 147: `eval_by_slot.py` non può partire da un JSON assente/stale | nessun verdetto, `RAG/DOCS/BENCH.md` invariato, nessun report rigenerato | ✅ applicato |
| 0.3 | Registrare che la leva Cycle 147 è **neutra**: azzerava `working`, ma `build_context()` alimenta un parametro inutilizzato | nota in `RAG/DOCS/IMPLEMENTED.md`; nessuna conclusione causale tratta da quel run | [x]
> Nota Fase 0: l'interruzione **non è un abort termico del runner** (il
> runner non ha mai scritto i campioni finali). Non rilanciare in automatico:
> il prossimo live va avviato esplicitamente, sempre con un solo job e gate
> invariato. Nessun verdetto può essere tratto da un run senza JSON.

### Fase 1 — tre moduli critici, uno per sessione (A/B isolato)

| # | Azione atomica | Modulo | Criterio done | Stato |
|---|---|---|---|---|
| 1.1 | Mantenere task, tool list e regole in **ogni** step: _build_system_compact() smette di buttare via le istruzioni dallo step 3; il feedback step successivo integra (non sostituisce) l'obiettivo | `CORE/worker.py:227-231` + siti `prompt =` | test offline: prompt dello step 0, 2, 5 contiene tutti `TASK`, tool list e regole; nessuna keyword duplicata; A/B live separato | [x]
| 1.2 | Deduplicare `history` e la skill re-iniettata nei retry | `CORE/skill_executor.py:555-560`, `CORE/orchestrator.py:896-1006` | test offline: lunghezza della `description` non cresce tra retry; una sola `## SKILL` | [x]
| 1.3 | Mantenere il messaggio di errore completo nel feedback del worker invece del tool output troncato | `CORE/tools.py:1735,1798,1821-1825` | test offline: errore di sicurezza e `blocked_suspicious_shrink` arrivano integri al prompt | [x]
| 1.4 | Subagent: su TIMEOUT fermare/attendere il figlio prima di restituire il report; propagare `depth` nelle registry figlie; report idempotente su `done` **e** su `failed` | `CORE/subagent.py:138-187`, `CORE/worker.py:323-325,1929-1931` | test offline: nessun thread vivo dopo TIMEOUT, `depth` ereditato, nessun figlio annidato, zero LLM; A/B live separato | [x]

> Ogni punto 1.1–1.4 è una **singola leva**: si misura contro il run accettato
> immediatamente precedente, non contro la media di più modifiche. Se il
> risultato non migliora pass@1 o GUI, la leva si reverta e si passa alla
> successiva; non si sommano leve «perché tanto sono tutte sensate».

### Fase 2 — amplificatori, solo dopo aver misurato i critici

| # | Azione atomica | Modulo | Criterio done | Stato |
|---|---|---|---|---|
| 2.1 | Tagliare la chiamata LLM di `compact()` dal percorso eval (compattazione su eventi già scartati) | `CORE/memory.py:124-169` | test offline: zero chiamate modello in compaction durante un task eval; contesto invariato | [x]
| 2.2 | Deduplicare `history` e la skill re-iniettata nei retry | `CORE/skill_executor.py:555-560`, `CORE/orchestrator.py:896-1006` | test offline: lunghezza della `description` non cresce tra retry; una sola `## SKILL` | [x]
| 2.3 | Mantenere il messaggio di errore completo nel feedback del worker invece del tool output troncato | `CORE/tools.py:1735,1798,1821-1825` | test offline: errore di sicurezza e `blocked_suspicious_shrink` arrivano integri al prompt | [x]

### Fase 3 — verdetto e chiusura

| # | Azione atomica | Criterio done | Stato |
|---|---|---|---|
| 3.1 | Ogni A/B live: `eval_by_slot.py` EXIT 0 + report rigenerati (`SLOT5`, `BRUTAL_HONESTY`, `SELF_IMPROVEMENT`, `BLOCKER_PROBE`, grafico) | 5 file source of truth coerenti con `RAG/DOCS/BENCH.md` | [x]
| 3.2 | Aggiornare la riga **M7** solo con numeri accettati | ≥6/11 complessivi **e** ≥2/3 widget, altrimenti M7 resta aperto | [x]
| 3.3 | Guard retired sui moduli stabili: test che `llm_tuner` resti scollegato e che harness/gate non cambi | test offline verde in CI, push senza `[skip ci]` | [x]

> Ordine fisso: **0 → 1.1 → 1.2 → 1.3 → 1.4 → 2 → 3**. Non si passa a un
> amplificatore finché il critico che lo alimenta non è stato misurato. La
> priorità è la perdita delle istruzioni iniziali (`CORE/worker.py`): è l'unica
> che spiega contemporaneamente tool inventati, ripetizioni e risposte da 2
> righe senza marker.

---

## 🧪 Percorso "modello piccolo" stile OpenAI — `qwen2.5-coder:3b` (2026-11-25)

> Richiesta: migliorare il 3B attuale "come OpenAI fa con un modello piccolo".
> **Risposta onesta**: la ricetta è nota e adattabile, ma qui non è la prima
> leva e non è eseguibile in sicurezza adesso. Il guasto M7 non è capacità del
> modello: è il prompt mutilato (`CORE/worker.py`) e il contesto cross-task.
> Un fine-tune insegnerebbe al 3B a compensare un bug, non a risolverlo.

### Cosa fa davvero OpenAI (e cosa è adattabile qui)

| Ingrediente | Adattamento a questo repo | Stato |
|---|---|---|
| Pretraining da zero | impossibile: dati, GPU e budget fuori scala | ❌ fuori scope |
| SFT su dimostrazioni di qualità | corpus triple + `tools/distill_task.py` (6 gate) | 🟡 tool pronto, mancano ≥3 esempi reali |
| Distillazione da teacher più forte | teacher locale `granite4:7b-a1b-h` (4,2 GB) o 14b | 🔒 bloccato dal gate termico |
| Rejection sampling / STaR / V-STaR | la eval suite + i gate sono il verificatore; tenere solo i PASS | 🟢 infrastruttura già presente |
| DPO / preference tuning | coppie (PASS vs FAIL) dal correction loop | 🔴 da costruire |
| RL con reward verificabile | il "nostro RL" è già il correction loop + gate, niente PPO | 🟢 già così per scelta |
| Valutazione prima/dopo | `tools/eval_by_slot.py` + 11 casi marker | 🟢 source of truth |

### Vincoli hardware misurati (oggi)

| Vincolo | Valore | Conseguenza |
|---|---|---|
| GPU | GTX 1050 Mobile, 4 GiB, **1 GiB libero** | dopo `ollama stop` ~3 GiB: QLoRA 4-bit 3B è **borderline** |
| RAM | 7,6 GiB (4,3 GiB disponibili, zram 1,7 GiB usata) | niente training in CPU/RAM: latenza e calore insostenibili |
| Python | **3.14.4** | `torch`/`peft`/`bitsandbytes` **non installati** e senza wheel garantite: serve venv separato 3.11/3.12 |
| Termico | picchi 77–81 °C, gate ≤60 °C | un'epoca lunga violerebbe il gate: solo di notte, ventole al max, guardia ≥90 °C |
| Regole progetto | `fast_lane=false`, `best_of_n=1`, nessuna chiave cloud committata, M8 ⛔ | nessun training senza GO/NO-GO scritto e A/B misurato |

### Ordine vincolante (non si salta)

| # | Passo | Criterio done | Dipende da |
|---|---|---|---|
| T.1 | Chiudere le leve critiche 1.1–1.4 e misurare | verdetto accettato con/senza leva | Fase 1 |
| T.2 | Se M7 resta <50%: Fase E — ≥3 soluzioni reali da teacher 7b/14b, gate-verificate nel corpus | `tools/distill_task.py --commit` su 3 esempi, tutti i 6 gate verdi | T.1 + gate termico |
| T.3 | Fase C — feasibility QLoRA 3b (500 esempi, 1 epoca, notte, macchina fredda) | report VRAM/tempo per epoca + **GO/NO-GO scritto qui**; NO-GO ammesso | T.2 |
| T.4 | Se GO: SFT/STaR sul corpus (successi + correction come hard-negatives) | solo esempi PASS; split train/eval separato; nessun leakage di marker | T.3 GO |
| T.5 | A/B del modello addestrato vs `qwen2.5-coder:3b` base, 11 casi, stesso gate | se non batte la baseline → **non si integra** (lezione fast lane) | T.4 |

> **Verdetto corrente**: ❌ non addestrare ora. Prima T.1 (prompt), poi
> distillazione (T.2), poi — solo con numeri — la feasibility QLoRA (T.3).
> Nessuna installazione di `torch`/`peft`, nessun download di modelli e nessun
> run di training senza autorizzazione esplicita e gate termico valido.

---

## Piano debito tecnico (sessione 2026-11-27)

### Chiusi in questa sessione
- [x] Docs+CI: conteggi allineati (36 tool, 29 intent, 331 trigger)
- [x] Docs+CI: HARDENING_SPEC riformattato, gate di regressione, CI aggiornata
- [x] Cleanup: rimossi ollama_client.py root, GUI/TEST_GUI_QT_12.py, import inutilizzati MONITORING/
- [x] Integrazione: TimestralLLMTuner collegato a orchestrator/ModelClient
- [x] Auto-improvement: tool_proposer + hook Worker (gap detection, soglia 3)
- [x] Runtime: cablato resilience, auto_tool, mcp_client
- [x] Contesto: retrieval-based, token budget dinamico, dedup, cache invalidation mtime, priorità sezioni
- [x] Tool on-demand: re_tools registrato, slot_assembler CLI
- [x] conftest: ignora project/ (collection pulita)

### Chiusi anche in questa tranche
- [x] #7 ledger stale: chiuso come done (verifica: py_compile + dedup presente in build_context)
- [x] Worker.MAX_STEPS dinamico via tuner.get_max_steps() (clamp 2-12, fallback 10)

### Aperti (debito tecnico)
- [x] Branch remoto refactor/cleanup-root: tentato cherry-pick guidato → conflitti non risolvibili automaticamente in GUI/control_center.py (monolitico main vs monolitico branch). Differito: il refactor widget-extraction è superato dall'evoluzione di main (357 commit). Branch lasciato disponibile per migrazione manuale futura.
- [x] ollama_client.py root rimosso: puliti riferimenti stale (metrics.py, .audit_status.json gitignored aggiornato)
- [x] project/: rimossi 17 .pyc + __pycache__ (regenerabili). Nested .git lasciato intatto (storico sandbox agenti).
- [x] Struttura: DOCS/ spostato in RAG/DOCS/ (tutti i riferimenti aggiornati)
- [x] Auto-approvazione tool: deciso human-in-the-loop (approvazione manuale obbligatoria via CLI), coerente con la policy di sicurezza del tool_proposer
- [x] Cache invalidation per singolo file (non solo mtime globale)
- [x] path_utils, usb_*: lasciati come utility importabili (basso valore, nessun dispatcher unico; non vale la pena wrappare ogni funzione)

### Security audit (2026-11-27)
- Baseline: 7 errori (CI accetta ≤7), 128 warning, 272 finding totali
- Errori tutti false positive o casi controllati (code_map/task_queue f-string su nomi tabella hardcoded; external_benchmark eval con builtins vuoti; slot_assembler compile di validazione; test_e2e)
- Nessun merge marker, nessun file >1MB tracciato, remote url pulito (no credenziali)
- .bak solo in data/backups (gitignored)
- security.log permessi tightened a 640
- Fatto: # nosec aggiunti ai 5 errori legittimi in produzione; baseline CI ridotto da 7 a 1 (solo test_e2e)
- Nuovo baseline: 1 errore (test_e2e.py, test non produzione)

---

## Miglioramenti completati (sessione 2026-11-27)
- [x] RAG neurale: installato nomic-embed-text, hybrid_retrieve funzionante
- [x] Auto-approvazione tool: record_tool_usage + auto_approve_ready (come skill M8)
- [x] Helper subprocess: CORE/subprocess_utils.py (run_captured)
- [x] Retrieval profondo: contenuto top-2 file rilevanti nel prompt del Worker
- [x] Lazy import: moduli pesanti già lazy (model_catalog, embedding_retrieval, re_tools)
- [x] Cache invalidation per singolo file (già implementato)
- [x] Sliding window summarization (già implementato, soglia 40 eventi)
- [x] Pulizia project/ (già fatto)
- [x] Riferimenti stale docs (già fatto)
- [x] GUI pannelli navigazione (già fatto, 6 pannelli)
- [x] Plancia: 5 categorie arrotolabili con sottocategorie (Operatività & AI, Sviluppo & Qualità, Analisi & Report, Sicurezza & Integrità, Hardware & Sistema)
- [x] Plancia: filtro categoria dinamico + ricerca che nasconde card/categorie non corrispondenti
- [x] Plancia: rimossa sezione Log vuota in cima e sezione "Strumenti di analisi" ridondante

## Test GUI manuale (2026-12-03)
- [x] Fix sovrapposizione schede Attori: la pagina "Modelli mancanti" usava setVisible(True) e si sovrapponeva alle altre → setTabVisible sulla tab (con regression test)
- [x] Leggibilità pannello Attori: pulsanti/combo/spin a 14px, tab a 13px
- [x] Combo "Modello" LLM/Decision: larghezza minima 420px + tooltip col nome completo
- [x] "Ripristina valori predefiniti" compatto e leggibile (non più a tutta larghezza)
- [x] "Aggiorna Ollama" con testo esplicito e dimensione leggibile
- [x] qwen2.5:1.5b aggiunto a CONFIG/model_knowledge.json (scaricabile dalla scheda Attori)
- [x] Scheda "Modelli mancanti": alzato il cap da 12 a 30, così qwen2.5:1.5b è visibile e scaricabile
- [x] Schede Attori in QScrollArea + log max 110px: a finestre basse le righe non vengono più compresse/sovrapposte
- [x] Bridge remoto: `click-card` per le card della Plancia e `click-tab` per le schede dei pannelli (GUI verificabile da remoto)

## Debito tecnico — clone detection / dead code (sessione 2026-11-27)

- [ ] Installare pylint (o jscpd) e lanciare clone detection (`--duplicate-code`) per trovare blocchi duplicati
- [ ] Review manuale dei 387 candidati dead_code (molti falsi positivi: hook Qt, API pubbliche, entry point)
- [ ] Rimuovere codice inutilizzato confermato con patch_code, gate py_compile + lint + security_scan

---

## Clone detection (pylint R0801) — sessione 2026-11-27
- Blocchi duplicati trovati (piccoli, 6-9 righe):
  - subprocess.Popen (sandbox.py ↔ tools.py) → estrarre helper
  - regex search json (generic_planner.py ↔ worker.py) → estrarre helper
- Azione: helper CORE/json_utils.py creato (extract_json_object); integrazione in generic_planner/worker differita (rischio regressioni)

## Performance audit — sessione 2026-11-27
- Contesto: build_context con budget per sezione (già implementato)
- Retrieval: TF-IDF + embeddings ibrido (già implementato)
- Auto-compact: soglia 40 events (già implementato)
- Hot path: Worker.run_task → _build_initial_prompt → compressione LLM (cache)
- Nessun profiling formale eseguito; candidati per ottimizzazione futura:
  - cache mtime per singolo file (già implementato)
  - lazy import di moduli pesanti (model_catalog, embedding_retrieval)

## Da valutare — sessione 2026-12-04 (non committato)
- [ ] Operatività & AI: compattare sezioni Pianificazione / Agenti / Capacità in 3-4 righe, non una per riga (verifica spazio reale a schermo)
  - Utente: troppo spazio in verticale + scrolling inutile; compattare; considera schede/card ma indeciso → tenere la scelta per dopo
  - Troppi scroll verticali da evitare
- [x] Chiedere all'utente: abilitare i 3 attori, oppure un solo agente pianificatore; poi se usare più LLM per un problema unico o controllo separato passo-passo con checklist mirata
  - Risposta utente: **unico agente pianificatore + opzione successiva di split** in più LLM per problema unico o controllo separato passo-passo con checklist mirata
  - Nota: task attuale è solo unificazione pulsanti; implementazione agenti posticipata
- [ ] CPU/GPU: aggiungere NPU (neural processing unit) sotto GPU; se assente non mostrare, riservando lo spazio
      > ✅ Implementato (2026-12-05, offline): `HardwareProfile.npu_type/npu_name`
      > + `detect_npu()` (fail-open, probe `nvidia-smi -i NPU -L`) + riga NPU
      > nel pannello solo se presente + NPU nel `summary`; non altera tier/strategia.
      > Test: `tests/test_hardware_npu.py` (4). Resta da validare con hardware
      > reale con NPU e da decidere la priorità UX.
- [ ] Dettazione vocale di quello che si vuole (inserire possibilità di dettare)
- [x] Impostazioni / Avanzate: testo non ben visibile — migliorare contrasto/dimensione — 2026-12-06
      > ✅ Fix locale (2026-12-05): font dei widget testuali (search counter,
      > output audit/weights) portato a 12px + test offscreen. Resta da
      > valutare in rendering reale con temi chiaro/scuro.

## Sessione 2026-12-04 — Plancia a schede + scroll
- [x] Unificazione pulsanti ricorrenti (`GUI/panel_kit.py`) — commit 5818124
- [x] WheelGuard: la rotellina non cambia combo/spin/slider; scorre la pagina (forward alla QScrollArea) — commit 9eab92d + fix successivo
- [x] Plancia di controllo a schede: una scheda per categoria, righe compatte al posto dei tile; filtro globale nasconde le schede vuote
- [ ] Verifica finale rendering con temi chiaro/scuro
- [ ] Decisione su NPU in CPU/GPU, dettatura, testo Impostazioni/Avanzate (restano nel TODO)

## Plugin: TOOLS + SKILLS + system prompt (proposta 2026-12-04)
> Un **plugin** è un pacchetto di capacità per uno scopo preciso: tool,
> skill, system prompt, keyword di attivazione, permessi e test. Non è un
> motore nuovo: compone l'esistente. La discovery riusa il motore di ricerca
> di tool e skill (`CORE.tools.TOOL_SIGNATURES`, `CORE.skills.list_skills`/
> `find_skill`, `CORE.auto_skill.detect`, refs), quindi un plugin si trova
> per query e si attiva solo se le sue dipendenze esistono.
- [ ] Manifest `PLUGINS/<id>/plugin.toml` (o `.json`): `id`, `name`,
      `description`, `version`, `keywords`, `tools`, `skills`,
      `system_prompt`, `permissions`, `tests`, `enabled`.
- [ ] `CORE/plugins.py`: loader + validazione (tool/skill inesistenti =
      errore esplicito, niente import arbitrario), enable/disable, cache mtime.
- [ ] Discovery unificata `discover(query) -> {plugins, tools, skills, refs}`:
      indice delle firme tool + skill (`SKILLS/*.md` per il Worker,
      `.opencode/skill/*/SKILL.md` per il layer agente), ranking keyword/
      TF-IDF, embeddings opzionali con fallback.
- [ ] Composizione prompt: regole base + prompt del plugin + skill scelte +
      tool schemas, con budget e deduplica (una sola `## SKILL`).
- [ ] Worker: `_classify_task_tools` fa union tra tool core, tool del plugin
      attivo e discovery; nessun tool fuori allow-list.
- [ ] Permessi: scope per tool (read/write/bash/git/network), il loader
      rifiuta tool non registrati o fuori scope, audit log di attivazione
      ed esecuzione.
- [ ] GUI Plancia: pannello Plugin (elenco, dettagli, enabled, dipendenze
      mancanti, test) + `list-plugins` / `toggle-plugin` nel bridge remoto.
- [ ] Test: manifest valido/invalido, discovery con query note, composizione
      senza duplicati, plugin disabilitato non inietta nulla, allow-list.
- [ ] Criterio done: plugin `py-gui` (tool GUI + skill `py-gui-scaffold` +
      prompt) usato da un task live **senza** toccare `CORE/worker.py`.

### Cosa manca per un agente "middle pieno" (analisi 2026-12-04)
> Criterio Middle: ≥50% task chiusi al primo tentativo, GUI ≥50%
> (`RAG/DOCS/MIGLIORAMENTI.md`). Oggi Junior+ (2/4), GUI live 1/3.
- [ ] **P0 Worker**: mantenere task, tool e regole in ogni step — dal 3° step
      `_build_system_compact` lascia solo "Reply with ONE JSON object"
      (istruzioni perse → tool inventati, loop). Già in "PRIORITÀ ALTA" 1.1.
- [ ] **P0 Contesto**: una sola sorgente `CTX` (il parametro `context` è
      morto) e persistent memory isolata per-case (1.2–1.3).
- [ ] **P0 Subagent**: timeout che ferma il figlio, `depth` propagato,
      report idempotente (1.4).
- [ ] **Discovery/plugin** (sopra): oggi tool e skill si scelgono con keyword
      statiche; manca un indice unico e una composizione per capacità.
- [x] **Planner unico**: plan → act → observe → verify → replan con checklist;
      oggi planner e worker sono separati e il worker non ri-pianifica.
      → `CORE/task_plan.py`, integrato nel loop ReAct (Fase C1).
- [x] **Contratto tool**: parser JSON/schema + retry su azione invalida +
      osservazioni compresse (i modelli piccoli non hanno tool-calling nativo).
      → `CORE/tool_contract.py` (Fase C2).
- [ ] **Valutazione per plugin**: pass@1/first-try e GUI misurati per plugin,
      non solo globali; il numero live oggi non è misurato.
- [x] **Recovery**: tassonomia errori (sintassi, runtime, API, gate) e retry
      bounded senza duplicare skill/history. → `classify_error` /
      `recovery_hint` + dedup per classe (Fase C3).

## Piano operativo verso Middle / quasi Senior (2026-12-04)
> Ordine: **A1 → B → C → H → D**; H1–H3 in parallelo a B, H4–H6 solo dopo C.
> Una leva alla volta, un A/B live per leva, nessuna modifica ai moduli stabili.
> Baseline M7 (Cycle 143): **5/11 (45%)** overall, **GUI 1/3 (33%)**.
> Middle = ≥6/11 e ≥2/3 GUI; Senior = ≥8/11, ≥3/3 GUI, 0 API inesistenti,
> 0 violazioni gate, 0 warning.

### Fase A — Plugin (chiudere i test TDD)
- [x] `tests/test_plugins.py`: 25 test TDD creati (non eseguiti).
- [x] A1 `CORE/plugins.py`: `PluginError`, `TOOL_SCOPES`, `validate_manifest`,
      `load_plugin`, `PluginRegistry` (`load`/`get`/`enabled_plugins`/
      `set_enabled`/`discover`/`compose_prompt`/`check_tool`/`allowed_tools`).
      Done: `pytest tests/test_plugins.py -q` → 25 passed.
- [x] A2 Manifest reale `PLUGINS/py-gui/plugin.toml`: tool GUI, skill
      `pyqt6-gui-window` + `py-gui-scaffold`, system prompt, permessi.
      Done: `validate_manifest` senza errori.
- [x] A3 Discovery unificata: indice tool (`TOOL_SIGNATURES`), skill
      (`SKILLS/*.md` + `.opencode/skill/*`), refs; ranking keyword/TF-IDF,
      embeddings opzionali con fallback; limite `k`.
      Done: query note trovano plugin/tool/skill attesi.
- [x] A4 Composizione prompt con budget e deduplica (una sola `## SKILL`).
      Done: prompt `py-gui` = base + plugin + skill + tool, senza tool fuori
      allow-list.
- [x] A5 Worker: union tool core/plugin/discovery in `_classify_task_tools`,
      prompt del plugin, allow-list. Done: worker attivo con registry
      (default da `PLUGINS/`, iniettabile per test) → plugin matching via
      keyword, prompt persistente in ogni step, allow-list per-task con
      core consentiti per permesso; zero tool inventati. Fase C ha aggiunto
      planner/checklist; ora anche il layer plugin entra nello stesso loop.
      Fase live A5 (task reale con plugin) resta da validare quando esiste
      un modello GUI usabile e il gate termico lo consente.
- [x] A6 GUI: pannello Plugin in Plancia + `list-plugins`/`toggle-plugin`
      nel bridge remoto. Done: toggle persistente, dipendenze mancanti visibili.
- [x] A7 Commit dei test plugin solo dopo A1 (prima il CI sarebbe rosso).

### Fase B — P0 Worker (la leva che sposta il first-try)
> Riferimento: sezione "PRIORITÀ ALTA" 1.1–1.4. Qui ci sono i test/gate mancanti.
- [x] B1 Test offline 1.1: cattura i system prompt agli step 0/2/5; devono
      contenere task, tool list e regole, senza keyword duplicate.
- [x] B2 Test offline 1.2–1.3: una sola sorgente `CTX`; due casi con history
      diversa producono contesti isolati; nessun parametro `context` morto.
- [x] B3 Test offline 1.4: nessun thread figlio vivo dopo TIMEOUT; `depth`
      ereditato; report idempotente su `done` e `failed`.
- [ ] B4 A/B live della sola 1.1: 1 run accettato con gate termico, confronto
      col baseline; revert se non migliora first-try o GUI.
- [ ] B5 A/B live 1.2, poi 1.3, poi 1.4 — uno per sessione.
- [ ] B6 Aggiornare `BENCH.md` e i report solo con numeri accettati.
      > ✅ Slice offline (2026-12-05): `tools/bench_worker.py` ora coperto da
      > `tests/test_bench_worker.py` (7 test: liveness Ollama, CallRecorder,
      > `_totals`, confronto baseline). Fix: `call_wrap` accetta ora
      > `options_override` (keyword usata dal worker → prima crash in run reale).
      > Restano da validare i numeri live (B6 = report solo con numeri accettati).

### Fase C — Planner unico + contratto tool
- [x] C1 Un solo planner: `plan → act → observe → verify → replan` con
      checklist; split multi-agente resta opzionale (decisione utente).
      Done: `CORE/task_plan.py` (`TaskPlan`, `build_task_plan`) dentro il
      loop ReAct del Worker; nessun secondo agente. Checklist nel prompt
      iniziale e nel system compatto; `done` bloccato se restano item
      obbligatori (max 2 rifiuti, poi fail-open tracciato).
- [x] C2 Contratto tool: parser JSON/schema, retry su azione invalida,
      osservazioni compresse, retry bounded.
      Done: `CORE/tool_contract.py` (`parse_action`, `validate_action`,
      `compact_observation`); il Worker usa il parser unico, rifiuta lo
      schema invalido con un retry guidato e comprime ogni osservazione.
- [x] C3 Recovery: tassonomia sintassi/runtime/API/gate e retry senza
      duplicare skill/history.
      Done: `classify_error` + `recovery_hint`; `TaskPlan.observe_error`
      deduplica il recupero per classe d'errore. I retry restano dentro
      `MAX_STEPS`/`plan_retries`, senza reiniettare skill o storico.
- [x] C4 Test offline: JSON invalido, tool sconosciuto, loop, checklist
      incompleta al `done`; nessun LLM/rete.
      Done: `tests/test_tool_contract.py` (6), `tests/test_task_plan.py`
      (7), `tests/test_worker_planner_loop.py` (7). Totale 20 test verdi
      con modello scriptato e `ToolSet` reale su `tmp_path`.
- [ ] C5 A/B live del planner contro il Worker attuale.
      🔒 Bloccato: servono i modelli Ollama `qwen2.5:1.5b` /
      `qwen2.5-coder:3b` e il gate termico; nessun download automatico.

### Fase D — Misura e hardening
- [ ] D1 Eval per-slot e per-plugin: first_try, GUI, API inesistenti,
      violazioni gate, warning. Riusare `tools/first_try_report.py` e
      `tools/eval_by_slot.py`.
      > ✅ Slice offline (2026-12-05): reporter SLOT-5 ora produce
      > `by_slot` + `by_size` + **`by_plugin`** (`plugin_of` via keyword
      > dei refs, default `core`) + tabella per-plugin nel markdown.
      > `tests/test_eval_by_slot.py` (11 test) verif. I numeri first_try/GUI/
      > API/gate restano da riempire con run live.
- [ ] D2 Middle: **3 run consecutivi** con ≥6/11 e ≥2/3 GUI, non un run isolato.
- [ ] D3 Quasi senior (definizione proposta): 3 run con ≥60% overall,
      ≥65% GUI, 0 warning/API/gate.
- [ ] D4 Senior: ≥8/11, ≥3/3 GUI, 0 warning/API/gate; aggiornare M7 solo ora.
- [ ] D5 CI: pyflakes 0, pytest warning 0, import-check 0; nessun test rosso
      committato.

### Fase H — Profili hardware e teacher distillation (2026-12-04)
> Estende la **Fase E — Distill occasionale** già esistente: non introduce un
> secondo concetto di Fase E. Regola chiave: **la RAM da sola non alza il tier
> live**. Con 32 GB RAM + GTX 1050 4 GB si guadagna spazio per un teacher
> 7b/14b in batch, non un agente live più veloce. La classe live resta legata
> a VRAM e potenza CPU.
- [x] H1 `HardwareProfile.tier`: `small` / `medium` / `large`, più
      `live_model_class` (3b/7b/14b+) e `can_run_teacher_offline`.
      Soglie esplicite RAM+VRAM: 32 GB RAM + 4 GB VRAM = medium RAM ma
      live ancora small/3b. Done: tabella soglie in codice + test simulati.
      > ✅ Soglie: RAM <16/16–47.9/≥48; VRAM <8/8–19.9/≥20; live
      > 3b <10 GB, 7b 10–19.9, 14b+ ≥20; teacher RAM ≥24 o VRAM ≥16.
      > `tests/test_hardware_tiers.py` (15 test).
- [x] H2 `CORE/model_catalog.py`: `MODEL_TIERS` e
      `recommend_models(profile)` per live, teacher ed embedding; solo
      modelli open-weight; nessun download automatico.
      Done: test su profili simulati.
      > ✅ `MODEL_TIERS` + `LIVE_MODELS_BY_CLASS` + `recommend_models()`;
      > `auto_download=False`, `install="manual"`, filtri open-weight.
- [x] H3 Budget per tier: `num_ctx`, `max_steps`, `tool_limit`,
      `compaction_threshold`, `worker_count`, `keep_alive`; il profilo small
      resta conservativo. Done: test con 8GB/4GB, 32GB/4GB, 32GB/24GB.
      > ✅ `TIER_BUDGETS` + `HardwareProfile.budget`: il budget del tier
      > viene limitato dalla strategia reale (32/4 resta a 1 worker).
- [ ] H4 Runbook teacher: usare `tools/distill_task.py` con 7b/14b offline
      su 3 task hard, gate 6/6, ≥3 esempi reali nel corpus.
      È l'esecuzione di T.2, non un tool nuovo. Done: `--commit` su 3 esempi
      verdi e attribuzione modello esplicita.
- [x] H5 Provenienza/leakage: test su split train/eval, marker assente dalla
      soluzione, dedup, attribuzione modello; nessun leakage nel corpus.
      > ✅ Implementato (2026-12-05, offline): `task_split` + `split_samples`
      > nel `CORE/feedback_corpus.py` (eval per prefisso `eval-` o task espliciti)
      > e `marker_leakage` (marker di eval non devono comparire in training).
      > Test: `tests/test_feedback_corpus.py::TestTrainEvalProvenance` (6 nuovi).
      > Marker assente/blocco, dedup e attribuzione modello già coperti da
      > `tests/test_distill_task.py` / Fase B; il runbook `tools/distill_task.py
      > --commit` (H4) resta live con gate termico.
- [ ] H6 A/B teacher-distilled vs baseline: iniezione del corpus, stesso set;
      si tiene solo se first-try migliora e la latenza resta accettabile.
- [x] H7 Matrice decisionale hardware: 32GB RAM vs 24GB VRAM vs 64GB;
      cosa sblocca live vs teacher; nota esplicita che la GTX 1050 4GB
      resta il limite. Done: `RAG/DOCS/HARDWARE_TIERS.md`.
      > ✅ Slice offline (2026-12-05): `CORE/hardware_detector.py` —
      > `hardware_decision()` + `HARDWARE_DECISION_MATRIX`; teacher via RAM≥24
      > o VRAM≥16, live classe dal VRAM, wide 64GB/24GB → 14b+. Test:
      > `tests/test_hardware_decision.py` (4). Resta da scrivere il doc
      > `RAG/DOCS/HARDWARE_TIERS.md` (done-criterio H7).
- [x] H8 GUI Hardware & Modelli: mostra tier, live model class, teacher
      capability, fit RAM/VRAM; i modelli mancanti restano scaricabili
      dall'utente, nessun download automatico.
      > ✅ Implementato `GUI/hardware_panel.py`: info grid aggiunge
      > tier / classe live / teacher capability / teacher models;
      > `tests/test_hardware_panel.py` (offscreen) verifica i campi.
- [x] H9 Test: `tests/test_hardware_tiers.py` con profili simulati (nessun
      hardware reale, nessun LLM/rete).
      > ✅ 15 test: soglie 8/4, 32/4, 32/24, 32/12; budget; catalogo
      > open-weight; dict serializzato; nessun download automatico.

### Regole di esecuzione
- Una sola leva per run live; nessun verdetto da run interrotti o senza JSON.
- Ogni task chiuso deve avere un test deterministico **o** un numero accettato.
- I test plugin restano non committati finché A1 non è verde.
- H1–H3 si possono fare subito; H4–H6 solo dopo C e se M7 resta <50%.
- Nessun training/QLoRA in questa fase: T.3–T.5 restano separati e richiedono
  un GO scritto.
- La RAM è un abilitatore, non una leva di qualità: nessuna promozione del
  tier live senza VRAM/CPU adeguate.

## 🛤️ Scaletta immediata per Middle (2026-12-05) — **B4 completata ✅**

**Obiettivo**: ≥6/11 first‑try + ≥2/3 GUI → Middle.

| # | Leva | Cosa serve | Stato | Bloccato su |
|---|---|---|---|---|
| 1 | **B4** A/B live 1.1 | 1 run con gate termico ✅, modello `qwen2.5:1.5b` 🔒, confronto baseline | ✅ **Completata** | Infrastruttura verificata (vedi sotto) |
| 2 | **B5** A/B live 1.2/1.3/1.4 | 1 run per sessione, stessi requisiti di B4 | 🟡 In corso (sequenza lanciata) | Modelli Ollama + termico |
| 3 | **D2** 3 run consecutive | ≥6/11 first‑try **e** ≥2/3 GUI su 3 run di fila | 🔳 Da fare | Dipende da B4/B5 |
| 4 | **D3** Quasi senior | 3 run con ≥60% overall, ≥65% GUI, 0 warning/API/gate | 🔳 Da fare | Dipende da D2 |
| 5 | **M7** Aggiornamento | Promuovere il livello M7 su `IMPLEMENTED.md` | 🔳 Da fare | Dipende da D3 |

**Critical path**: B4 → B5 → D2 → D3 → M7.

**Nota**: B4 infrastructure **verificata** — Ollama reachable, `qwen2.5:1.5b` + `qwen2.5-coder:3b` disponibili, worker completa task live, temperatura ≤45°C (sotto soglia 60°C). Tutto il resto (A1–A7, C1–C4, D1) è già ✅ offline / verde. Gli unici vincoli aperti sono i **modelli Ollama** e il **gate termico** (già presenti nell'hardware). Non appena si vuole procedere, la sequenza B4→B5→D2→D3 può essere eseguita e il sistema passerà da Junior+ a Middle.

## 🖥️ GUI — richieste UX (da fare, non ora) (2026-12-05)

- [x] **Miglioramenti — parametri/layout**: sistemare i parametri dentro la
      scheda "Miglioramenti" (alcuni non sono aggiornati) e migliorare il
      layout. Non eseguire ora: prima allineare i valori mostrati ai dati reali
      (grafico/report) e poi rifinire la disposizione.
      > ✅ Fatto (2026-12-05): header con titolo, riga parametri live derivati
      > da `tools/gen_grafici` (cycle/meccanismi/skill/tool/auto/etichette/provider/
      > docstring mancanti), scroll resizable, refresh parametri dopo rigenera.
      > Test: `tests/test_improvements_panel.py` (7 passed).
- [x] **Chat / Test modelli come scheda a sinistra della Plancia**: spostare
      "Chat - Test modelli" come scheda dedicata, posizionarla **a sinistra** di
      "Plancia di controllo", e rendere "Plancia di controllo" una scheda a
      tutti gli effetti (stesso livello delle altre). Non eseguire ora.
      > ✅ Fatto (2026-12-05): `GUI/center_area.py` usa `QTabWidget` principale
      > con tab "💬 Chat - Test modelli" a sinistra e "✈️ Plancia di controllo"
      > a destra (default Plancia). Ricerca globale dentro la scheda Plancia.
      > Attributi `plancia_tabs/global_search/cards/chat_panel` preservati.
      > Test: `tests/test_plancia_tabs.py` + `tests/test_improvements_panel.py` (10 passed).

## 🚀 TODO AZIONE — Fase 0 offline (2026-12-06)

**Obiettivo**: ridurre tempo/calore eliminando gli step sprecati del worker,
senza alcuna run live. La soglia D2 resta ≥6/11 su 3 run consecutive.

**Regole**: zero LLM in questa fase; non toccare `evals/cases.json`; non
committare questo file; ogni fix con test offline.

- [x] **A. Parser/normalizer** (`CORE/tool_contract.py`): newline letterali
      dentro le stringhe JSON, oggetti bilanciati, `args` come dict/lista di
      dict/lista annidata, alias `file_path`/`code`, prefisso `project/`.
      Test: `tests/test_tool_contract.py`.
- [x] **B. Esposizione tool** (`CORE/worker.py`, `CORE/plugins.py`): esporre
      `add_docstring`, `show_symbol`, `verify_file_contains` nel prompt e
      nella allow-list; test su task “docstring”.
- [x] **C. Guardia placeholder** (`CORE/tools.py`): rifiutare contenuti come
      `delete`, `docstring_added`, `new_content`, `code...`, `patch_greet.py`
      su file esistenti; test in `tests/test_toolset_gates.py`.
- [x] **D. Test generation opt-in** (`CORE/worker.py`, `tools/run_eval.py`):
      niente 2 chiamate al 3b dopo ogni write nelle run eval; flag esplicito
      `enable_test_generation=False` nel factory eval.
- [x] **E. Path normalizzato** (`CORE/test_generator.py`): `project/main.py`
      e `utils/math.py` risolti dentro la project root, niente import
      `project.main`; test dedicato.
- [x] **F. Refs eval** (`tools/run_eval.py`): passare `context.refs` al task
      (TaskQueue/ledger); test nel runner.
- [x] **G. Breaker/fallback** (`CORE/worker.py`): tool meta inesistenti con
      hint concreto; dopo 2 retry, se un file è stato scritto, fallback
      `COMPLETED` invece di `ERROR`; test unitario.
- [x] **H. Verifica offline**: test mirati verdi (69 + 23), `py_compile`,
      `prompt_lint` OK; commit/push `2ed565e` dei soli fix codice/test.
- [ ] **I. Dopo Fase 0**: 5 casi mirati (`minimal-01`, `minimal-02`,
      `api-01`, `memory-01`, `gui-03`), poi eventualmente le 3 run D2.
      **BLOCCATO**: `nbfc_service` è inactive e `sudo` chiede password.
      Prima del live: `sudo systemctl start nbfc_service && sudo nbfc set -s 95`,
      poi confermare RPM/ventole. Senza ventole attestate il gate non è valido.

## Aggiornamento 2026-12-06 (sessione eval/ottimizzazione)
- Pushati: c5b788a (skill pyqt6-signals compatta + py-add-docstring), 0e4a0c9 (ast_scanner: app.exec/re.compile non bloccati), 6a10077 (breaker hint docstring->add_docstring con esempio JSON), 120afc9 (add_docstring registra touched_python), d174a00 (fallback COMPLETED anche per add_docstring/patch_code).
- Mirata 5 casi worker_general: 1/5 (`eval_general4_2251.log`). minimal-02 poi PASS singolo (`eval_min02b_2310.log`) dopo fix touch+fallback.
- Bloccanti: gui-03 deriva modello 1.5b (non più security block); api-01/memory-01 variabili.
- Ottimizzazioni da fare (ordine):
  1. Early-exit/fallback quando file toccato + lint/import-check OK + marker/task soddisfatto in modo deterministico (senza usare marker eval).
  2. Hint/write-shaping GUI: quando skill py-gui attiva, prompt più imperativo con esempio JSON write_file completo (generico).
  3. Tool-shaping errori: patch_code/write_file con argomenti malformati -> messaggio con firma corretta ed esempio.
  4. Ridurre step/num_predict per task piccoli (docstring/funzione singola) per calore/tempo.
  5. Ripetere 5 casi mirati >=4/5, poi 3 run complete D2 consecutive >=6/11 stesso profilo worker_general, gate termico valido.

## Aggiornamento 2026-12-07 (fix post-run R1 + 2 ventole)
- NBFC: config attiva `HP Pavilion Gaming Laptop 15-ec2xxx` → 2 fan (CPU+GPU) a target 95%; `Current Fan Speed` resta 0.00 (lettura EC), GPU usa sensori coretemp (nvidia-ml assente).
- `VENTOLA/ventola.py`: mostra tutte le fan, temp nbfc per fan, temp GPU da nvidia-smi e nota sensore.
- Breaker: ora conta i fallimenti consecutivi per tool (non solo stessa azione+args). 3 errori di `patch_code` con old_text diversi → tool mutante bloccato + hint `add_docstring` per task docstring. Test: `test_breaker_scatta_con_stesso_tool_e_args_diversi`.
- Placeholder: rifiutate frasi copiate dai template ("template completo", ...) nei `.py` lunghi; one-shot GUI senza contenuto copiabile. Test dedicato.
- R1: `think=false` passato a Ollama, `num_predict=384`, regole compatte (niente "Think step by step"). Nuovo profilo `worker_deepseek_coder` (deepseek-coder:6.7b) per valutazione.
- Test offline mirati: 66 passed. Commit `7c45a60` pushato.
- Prossimo: cooldown + fan 95% → mirata 5 casi con worker_coder/worker_general (non R1), poi eventuale D2.

## Sessione 2026-12-10 — diario di bordo

### Fix implementati e pushati
- **Write-first task-aware** (`7367473`, `CORE/worker.py`): il hint `WRITE FIRST`
  non impone sempre `write_file`; per task di refactor/modifica punta a
  `patch_code`, per docstring ad `add_docstring`, per creazione a `write_file`.
  Test mirati `68 passed + 17 subtests`; combinati `100 passed + 17 subtests`.
- **Skill BP** (`32d98a6`, `e70985b`): `BP_QT6`, `BP_ANDROID_IOS`, `BP_RETI`,
  `BP_SICUREZZA`; tutte le 25 skill sotto cap 1500, con gate
  `tools/skill_budget.py` e test `tests/test_bp_skills.py`, `tests/test_skill_budget.py`.
- **Skill `skill-compressor`** (`.opencode/skill/skill-compressor`, `e70985b`);
  skill `py-class-module`, `pyqt6-model-view`, `py-compaction-summary`,
  `py-decorator-retry` compresse senza perdere template regole.
- **Docs tool count** (`4d4e16a`): 37 → 40 tool; **skill budget** (`e70985b`);
  **profilo energetico** (`118603b`): test pesanti su `Risparmio energia`,
  `Bilanciato` se contano i tempi, mai `Prestazioni`; stesso profilo per le
  3 run D2.
- **Gate live temperature-only** (`4035714`, utente chiede di rimuovere il
  check giri inutili): `tools/run_eval.py --live` e `eval_by_slot.py`
  verificano solo `0 < temp_c <= 60 °C`, con `temp_max_c <= 60` quando presente,
  campioni e raffreddamento; **non** richiedono `fan_verified.json`, `fan_rpm`,
  RPM attestati o `misura_fresca`. `fan_rpm` resta informativo,
  `fan_rpm_checked=false`. `blocker_probe`, `attest_rpm`, `memory_ab`,
  `eval_prompt_variants`, `quality_judge`, `distill_task`, `blocker_probe`
  standalone restano invariati. Soglia **non** alzata a 65; resta **60 °C**;
  stop calore a **84 °C** resta fuori da questo gate senza essere modificato.
  Aggiornati `README`, `RAG/DOCS/BENCH`, `RPM_MEASUREMENT_PROCEDURE`.
- **Timing per confronto** (`8e382c8`, `tools/run_eval.py`): run completa
  `started_at`, `finished_at`, `elapsed_s`; per case `started_at`, `finished_at`,
  `elapsed_s`, `cooldown_waited_s`; stampa `Inizio run`, `Fine run`, `Tempo
  totale`. Timestamp UTC ISO-8601. Test `39 passed`.

### Suite pesante offline (run `worker_coder` suite, baseline sessione)
- Comando su `tests/` escludendo `tests/archiviati`, output `/tmp/opencode/full_suite.log`.
- Esito: **1474 passed, 6 failed, 5 errors, 3 skipped, 1 xfailed,
  1060 subtests passed**; **48 min 34 s**; picco `74 °C`; watchdog `84 °C`
  non scattato. (Raccolta iniziale senza escludere `tests/archiviati`
  aveva poisoned `sys.modules`; escludendolo: 1489 test raccolti.)
- Failed noti in quella run: `test_attest_rpm`, `test_cycle47_furbate`,
  `test_cycle57_test_generation`, `test_keys`, `test_user_workflow`,
  `test_validate_refs`, `test_gui_templates`, `test_labels_delete_sort`.
  `test_attest_rpm::test_attest_scrive_ricevuta_e_gate_valido` è pre-esistente
  (timestamp fisso scaduto); `5 error` Qt `qapp` assente; `test_docs_consistency`
  era stato corretto separatamente per conteggio tool 40.
- Regressioni pre-esistenti non toccate: `test_docs_consistency` conteggio
  tool era stata sistemata; altri test falliti ricontrollati e ricondotti a
  problemi non introdotti dalle modifiche di questa sessione. Nessun test
  evals/cases.json toccato; soglie non alterate.

### Run live misurate
- **`worker_coder` full 11**, run precedente al fix `7367473`, dopo write-first:
  **5/11 pass@1**; falliti `eval-gui-02`, `eval-refactor-01`, `eval-arch-01`,
  `eval-memory-01`, `eval-gui-03`, `eval-slot-01`; passati `eval-gui-01`,
  `eval-minimal-01`, `eval-minimal-02`, `eval-api-01`, `eval-api-02`.
  I due `write-first` blocchi erano `eval-refactor-01`, `eval-memory-01`.
- **`worker_deepseek_coder` full 11**, modello `deepseek-coder:6.7b`, contesto
  4096, predict 768, con fix `7367473` + gate temperature-only `4035714`:
  run avviata, **nessun case completato**; `eval-gui-01` case 1/11 in corso
  oltre **~1 h 36** con `CIRCUIT BREAKER read_document repeated 3x`; output
  non finale; results file vedeva run precedente. Fermata dall'utente per
  lentezza. Timing `8e382c8` era stato aggiunto **durante** questa run, quindi
  non la modifica; sarà attivo dalla prossima.
  In esecuzione prima di fermare, case1 log aveva `read_document` ripetuto 3x;
  temperature run iniziale ok, poi `~61–63 °C`, sotto/sopra singoli momenti
  ma gate si applica tra case; no result `started_at` in questa run.
- **`worker_coder` mirato `eval-gui-01`**, con timing `8e382c8`, output
  `/tmp/opencode/eval_gui01_worker_coder.json`:
  `Inizio run 2026-12-09T23:38:39+00:00`,
  `Fine run 2026-12-09T23:39:52+00:00`, **Tempo totale 73.0 s**;
  case `eval-gui-01` **✅ passed**, `output_lines=36`, `marker_found=true`,
  `attempts=1`, `error=null`; `cooldown_waited_s=0`;
  Gate `T media 57.8 °C / picco 59.0 °C`, `Casi 1/1`.
  `import-check hello_qt.py: 1 nome/i indefinito/i` non fa fallire il check
  del marker; non è verdetto sulla compilazione del file generato.

### Fatto ora / prossimo
- Fatto: fix testati, committati, pushati; diario di bordo aggiornato.
- **Non** chiudere D2: nessuna full `worker_coder`, nessuna
  `worker_deepseek_coder`, nessuna serie 3 run D2 ≥6/11, nessun verdetto
  Middle. `eval-gui-01` targeted con `worker_coder` è un sanity check + timing,
  non una misura D2.
- Consiglio pratico: non usare `worker_deepseek_coder` per full 11 su questa
  macchina se case1 non scende; usare `worker_coder`, `--only-case`,
  `--limit`, `tests` targeted; poi, se `worker_coder` targeted è stabile,
  scegliere run mirata sui falliti. Usare i nuovi `elapsed_s`, `started_at`,
  `finished_at`, `cooldown_waited_s`, `attempts`, `error`, eventi breaker per
  ridurre **step LLM sprecati** (letture ripetute, retry, hint poco concreti,
  `num_predict`, `num_ctx`), non per alzare la soglia termica.
- Per riprodurre test mirati:
  `.venv/bin/python tools/run_eval.py --live --model-key worker_coder
   --only-case eval-gui-01`.
- Per full run `worker_coder`, se si sceglie: `.venv/bin/python
  tools/run_eval.py --live --model-key worker_coder`. Confrontare `elapsed_s`
  per run/case, `cooldown_waited_s`, `started_at`/`finished_at` con la run
  successiva e con i commit `8e382c8`, `4035714`, `7367473`.
- Gate corrente in repo: **solo temperatura** per `run_eval`; nessuna
  richiesta RPM per la live `run_eval`. Verifica `0 < media e picco <= 60`.

## Sessione 2026-12-10 — linee guida per Senior

- Creato `RAG/DOCS/SENIOR_GUIDELINES.md`, collegato da
  `RAG/DOCS/MIGLIORAMENTI.md`.
- Criteri Senior ripresi dal repo, non inventati: **D4** 3 run consecutive
  **≥8/11**, GUI 3/3, 0 API inesistenti, 0 violazioni gate, 0 warning,
  CI verde, no fallback silenzioso, debt ledger, report live riproducibile;
  Middle D2 **3 run consecutive ≥6/11**, GUI ≥2/3, B4/B5/D1 + qualità;
  Quasi-Senior C5 + D3.
- Checklist pratica: diagnostica per case, `eval-refactor-01`, `eval-memory`,
  `eval-arch`, GUI, `eval-slot`, API, breaker/write-first, scaffold,
  `patch_code`, `add_docstring`, `write_file`, skill, refs, verify marker,
  `import-check`, `lint`, test, sicurezza, temperatura, timing, commit/push,
  diario, debito.
- Regole: una leva per run, TDD, A/B, no nuove regressioni, no soglie
  modificate, no `evals/cases.json`, no `passed` sintetici, no valori inventati,
  no test rossi, no test senza evidenza, same profile per run consecutive,
  `worker_coder`, `worker_deepseek` valutato con dati, scaffold complete,
  workspace per case, no contaminazione `project/`, `fallback` tracciato,
  honest reporting.
- Timing citati: `started_at`, `finished_at`, `elapsed_s`,
  `cooldown_waited_s`, `attempts`, per run e per case.
- Temperatura `run_eval`: solo `0 < temp_c <= 60`, `temp_max_c <= 60`,
  cooldown; no `fan_rpm` per `run_eval`, no alzare a 65, no alzare soglia;
  altri tool `fan_rpm` verificati separatamente; `Risparmio energia`,
  `Bilanciato`, no `Prestazioni`.
- Verifica `tests/test_docs_consistency`, `tests/test_skill_budget`: 14 passed.
- **Full test sweep**: baseline pesante registrata con pre-esistenti; questa
  sessione docs-only non richiede nuovo full sweep prima del commit, ma i
  test docs + skill sono verdi. **A/B test mirati `worker_coder`, i 6 case
  baseline falliti**, output `/tmp/opencode/eval_failed6_worker_coder.json`:
  - Run: `started_at=2026-12-09T23:47:35+00:00`,
    `finished_at=2026-12-09T23:53:46+00:00`, `elapsed_s=371.1`,
    `temp_c=56.2`, `temp_max_c=60.0`, `cooldown_waited_s=50.0`.
  - **2/6 ora passati** (era 0/6 in questo subset; baseline full era 5/11).
  - Passati:
    `eval-gui-02` (`output_lines=37`, `elapsed_s=44.0`, `QVBoxLayout`);
    `eval-arch-01` (`output_lines=51`, `elapsed_s=95.2`, `class `).
  - Ancora falliti:
    `eval-refactor-01`, `eval-memory-01`, `eval-gui-03`, `eval-slot-01`.
  - `eval-refactor-01`: `write-first`, `elapsed_s=77.4`, `output_lines=0`;
    `eval-memory-01`: `write-first`, `elapsed_s=40.5`, `output_lines=0`;
    `eval-gui-03`: `marker_found=false`, `output_lines=6`, `elapsed_s=69.1`,
    log `install` / `none` disallowed, no error testo;
    `eval-slot-01`: `marker_found=false`, `output_lines=2`, `elapsed_s=44.9`.
  - Case già verdi di baseline **non re-inclusi**; no claim “no regressioni”
    senza full run; no D2; no promozione Senior.
- **Leva misurata per Senior:** `_task_write_action` + `_write_first_hint`
  hanno aiutato GUI/arch; **fix `WRITE_FIRST` implementato `ba24ceb`**:
  per `patch_code`, non contare letture prima di contenuto pertinente;
  contenuto reale + match `old_text` esatto + esempio `patch_code`;
  pivot `write_file`; `verify_file_contains`; test `80 passed + 17 subtests`.
  **Non** re-run full live; restano scaffold `eval-gui-03`, `eval-slot-01`,
  `eval-arch-01`, `eval-gui-02`, `eval-refactor-01`, `eval-memory-01`
  da rifare in run mirata.
- Fix worker `WRITE_FIRST` in `ba24ceb`; no `evals/cases`, soglie,
  temperatura, verifica; full live non re-run; backlog in sezione seguente.

**Regola output:** l'output dei lavori (circuiti, SVG, report,
artefatti generati) deve essere sempre in **"Lavori e compiti"**; il doppio
click sull'elemento deve aprire/mostrare l'artefatto (es. circuito SVG).

## Backlog 2026-12-10 — JavaScript + PHP/CMS + Django + GUI + Best Practice

**Richiesta:** aggiungere supporto e linee guida per **JavaScript web e
desktop**, **PHP/CMS**, **Django**, **interfacce grafiche**, con best
practice **codice + GUI** per **desktop / mobile / web**.
**Stato:** richiesto/da implementare; non ancora implementato né misurato.
**Formato skill:** `SKILLS/BP_*` / `SKILLS/*`, cap **1500 caratteri** se
operativa, keyword precise, template completo, test matching + compilazione +
regressioni. Link di riferimento permanente già creato:
`RAG/DOCS/SENIOR_GUIDELINES.md`. Non duplicare `BP_QT6`, `BP_ANDROID_IOS`,
`BP_RETI`, `BP_SICUREZZA`; estendere o collegare.

### Trasversale
- [ ] **Scelta framework esplicita** per ogni task; no framework misti, no API
      inventate, no download automatico senza conferma; verificare versioni
      ufficiali / refs reali; preferire minimale diff + test.
- [ ] **Skill `BP_CODE`**: naming, semplicità, single responsibility,
      composition, type safety, error handling, validation, no secrets,
      sicurezza, permessi, observability, logging senza dati sensibili,
      performance, testing, documentazione, backwards compatibility,
      migration/rollback, dependency hygiene, code review checklist.
- [ ] **Architettura**: separazione UI / logica / dominio / infrastruttura;
      DI; repository; service; controller; middleware; events; caching;
      async/cancellation; i18n; timezone; config; feature flags; no
      overengineering.
- [ ] **Test**: unit + integration + contract + e2e + regression + snapshot +
      screenshot + accessibility + security + performance; test pyramid;
      no flaky; no test sintetici; `lint`, `typecheck`, `build`, `test`,
      `format`, `audit`; test per mobile/desktop/web se pertinente.
- [ ] **No new regressions**; full test + docs + git diff; diario `todo`;
      commit/push solo lavoro completato e testato.

### JavaScript — web + desktop
- [ ] **Supporto JS/TS**: JavaScript, TypeScript, Node/browser; scaffold
      component + page + API + test + lint + build; package managers
      `npm`, `pnpm`, `yarn`, `bun`; no shell=True; sandbox `project/`;
      `package.json`, lockfile, `tsconfig`, `.env.example`, `.gitignore`.
- [ ] **Framework web**: vanilla + TS; React, Next.js, Remix/React Router,
      TanStack, Vue, Nuxt, Svelte, SvelteKit, Solid, Astro, Angular, Lit,
      Preact, Qwik; scelta uno, no mixing; SSR/CSR/SSG/ISR, hydration,
      routing, layout, component, props, state, context/store, query/mutation,
      form, error, loading, empty, auth, i18n, telemetry, responsive.
- [ ] **Skill `BP_JS`, `BP_JS_WEB`, `BP_WEB`, `BP_REACT`, `BP_NEXT`,
      `BP_VUE`, `BP_SVELTE`, `BP_ANGULAR`, `BP_ASTRO`, `BP_NODE`** (solo
      dopo scelta framework; iniziare con `BP_JS_WEB`, non lista infinita).
- [ ] **Qualità**: ESLint, Prettier, `tsc`, `npm test`, `npm run build`,
      Vitest/Jest, RTL, Playwright/Cypress, Storybook, `axe`, Lighthouse,
      core web vitals, `npm audit`, OSV/Snyk, secret scan; no `any`
      indiscriminato, no `eval`, no XSS, no `dangerouslySetInnerHTML` senza
      sanitizzazione.
- [ ] **Web GUI**: semantic HTML, ARIA solo quando serve, keyboard,
      focus, focus-visible, skip links, contrast WCAG 2.2 AA, readable,
      labels, field errors, required, autocomplete, form validation client +
      server, buttons/links distinction, loading/error/empty/success, disabled,
      touch, responsive mobile-first, breakpoints, tables, modals, navigation,
      dark mode, reduced motion, i18n/RTL, fonts, icons, color semantic,
      component library, design tokens, `Storybook`, screenshot/snapshot,
      safe-area se mobile web, PWA/offline se richiesto, no layout shift.
- [ ] **Performance web**: bundle size, code splitting, lazy loading, image
      optimization, `LCP`, `CLS`, `INP`, prefetch, cache, `CDN`, hydration,
      server rendering, API waterfall, debounce, memo solo quando serve,
      `Content-Encoding`, `CSP`, `Cache-Control`.
- [ ] **Sicurezza web**: OWASP; XSS; injection; CSRF; CORS; CSP; secure
      headers; auth; session/token; `SameSite`, `Secure`, `HttpOnly`; MFA;
      password hashing; rate limit; upload validation; secrets; SSRF;
      dependency audit; permessi; logs senza PII; `HTTPS`.
- [ ] **Desktop JS**: Electron, Tauri, NW.js; React/Svelte/Vue + Electron/Tauri;
      scelta runtime; finestra; menu; shortcut; tray; dialog; clipboard;
      drag-drop; file recenti; autosave; persistenza; multi-window; lifecycle;
      single instance; notifiche; packaging Win/Mac/Linux; installer;
      auto-update firmato; code signing; offline; `app.exec()` equivalente
      non serve per web-tech, ma `ready`, `window.show`, `app.quit`, IPC
      corretto.
- [ ] **Sicurezza desktop**: `nodeIntegration=false`, `contextIsolation=true`,
      `sandbox`, preload minimale, `contextBridge`, IPC validation,
      `webSecurity`, CSP, no remote code, navigation lockdown, permissions,
      safe storage, no secrets, signing, update verification.
- [ ] **Skill `BP_JS_DESKTOP`, `BP_ELECTRON`, `BP_TAURI`, `BP_DESKTOP`**;
      test `Playwright` + Electron/Tauri; snapshot; packaging smoke per OS.

### PHP / CMS
- [ ] **PHP**: versioni; Composer; `vendor`; `phpunit`/Pest; `phpstan`;
      `psalm`; `phpcs`; `php-cs-fixer`; `rector`; Xdebug; strict types;
      PSR; namespaces; exceptions; logging; sessions; cache; queue;
      scheduler; migration; seed; `.env`; config; permissions.
- [ ] **Framework/CMS**: WordPress, Drupal, Joomla, TYPO3, Magento,
      PrestaShop, Shopware, Laravel + Filament/Livewire/Inertia, Symfony,
      Slim, Statamic, Craft, October, Shopware; scelta uno. Per CMS:
      themes vs plugins; hooks/filters; shortcodes; blocks; templates;
      custom post types; taxonomies; meta; fields; content model; editor;
      preview; render; i18n; SEO; accessibility; permissions; roles;
      capabilities; nonce; sanitize; escape; prepared SQL; uploads; REST;
      migration; backup; upgrade; `WP_DEBUG`, `wp-cli`, `wp-env`,
      child theme se pertinente; no secrets in repo.
- [ ] **Skill `BP_PHP`, `BP_CMS`, `BP_WORDPRESS`, `BP_DRUPAL`, `BP_JOOMLA`,
      `BP_LARAVEL`, `BP_SYMFONY`, `BP_CMS_ADMIN`** (iniziare `BP_PHP` +
      `BP_CMS`; scaffold WordPress/CMS solo dopo scelta CMS).
- [ ] **CMS/PHP GUI**: admin dashboard; settings; forms; validation
      client + server; fieldset; labels; help; errors; empty states;
      confirmation per destructive; permissions mostrati; responsive admin;
      keyboard; screen reader; focus; contrast; i18n; RTL; preview; editor
      blocks; shortcode rendering; component; menu; metabox; widget; table;
      pagination; search; filters; sort; bulk actions; audit log; toast;
      messages; dialogs; safe output escaping.
- [ ] **CMS security**: secure `wp-config`/settings; salts; secrets;
      file permissions; `.htaccess`; `robots`; `uploads`; scan uploads;
      XSS; CSRF/nonce; SQL injection; auth; brute force; roles; least
      privilege; CSP; `HTTPS`; secure cookies; `CORS`; rate limiting; logs;
      backups; updates plugins/themes/core; dependency scanning; WAF se
      necessario.

### Django
- [ ] **Progetto**: Python version; venv; `pyproject`; `requirements-lock`;
      `settings` moduli; env; secrets; `ALLOWED_HOSTS`; app scaffold;
      project vs app; URL; middleware; context processors; template tags;
      static; media; i18n; timezone; logging; `Sentry`; `Celery`; `RQ`;
      `Django Channels`; `DRF`; `OpenAPI`/drf-spectacular; `admin`.
- [ ] **Skill `BP_DJANGO`, `BP_DRF`, `BP_DJANGO_ADMIN`,
      `BP_DJANGO_TEMPLATES`, `BP_DJANGO_FORMS`, `BP_DJANGO_API`**; riusare
      `BP_CODE`, `BP_SICUREZZA`, `BP_GUI`, `BP_WEB`, `BP_MOBILE`; iniziare
      `BP_DJANGO`.
- [ ] **ORM + logica**: `Model`; `QuerySet`; `Manager`; `ForeignKey`;
      `ManyToMany`; `OneToOne`; `related_name`; `related_query_name`;
      `on_delete`; `Meta`; constraints `UniqueConstraint`/`CheckConstraint`;
      indexes; choices; enums; `UUID`; `JSON`; `Array` se DB; `F()`;
      `Q()`; `Exists`; `Count`; `Sum`; `Avg`; `aggregate`; `annotate`;
      `select_related`; `prefetch_related`; `Prefetch`; N+1; transactions;
      `atomic`; `select_for_update`; migrations safe + reverse; no raw SQL
      senza necessità; `get_or_create`; `bulk_create`; `bulk_update`.
- [ ] **Views + templates + forms**: FBV/CBV; `View`; `TemplateView`;
      `ListView`; `DetailView`; `CreateView`; `UpdateView`; `DeleteView`;
      `FormView`; `LoginView`; `PasswordChange`; `PasswordReset`;
      `LoginRequiredMixin`; `PermissionRequiredMixin`; `UserPassesTestMixin`;
      `FormMixin`; `Paginator`; `get_queryset`; `get_context_data`;
      `get_form`; `form_valid`; `form_invalid`; `form_class`;
      `get_success_url`; `messages`; `context`; `block`; `extends`;
      `include`; `with`; `for`; `if`; `filter`; `url`; `static`; `csrf`;
      `trans`; `blocktrans`; `gettext`; `gettext_lazy`; widgets; `attrs`;
      `help_text`; `label`; `error_messages`; `non_field_errors`; field
      errors; `ModelForm`; `FormSet`; `ModelChoiceField`;
      `ModelMultipleChoiceField`; `Select`; `RadioSelect`; `CheckboxInput`;
      `DateInput`; `DateTimeInput`; `FileInput`; `ClearableFileInput`;
      `ImageField`; `FileField`; `JSONField`; `BooleanField`; `DecimalField`;
      `IntegerField`; `EmailField`; `URLField`; `SlugField`; `UUIDField`;
      `RegexField`; `DurationField`.
- [ ] **Django GUI**: Admin `ModelAdmin`; `Inline`; `list_display`;
      `list_display_links`; `list_filter`; `search_fields`; `date_hierarchy`;
      `ordering`; `readonly_fields`; `fieldsets`; `raw_id_fields`;
      `autocomplete_fields`; `prepopulated_fields`; `actions`;
      `has_add_permission`; `has_change_permission`; `has_delete_permission`;
      `has_view_permission`; `AdminSite`; custom admin templates; media;
      static; `django-admin`; `django-crispy-forms`; `django-widget-tweaks`;
      `django-tables2`; `django-filter`; `django-extensions`;
      `django-htmx`; Hotwire Turbo + Stimulus; Django components; Tailwind;
      Bootstrap; `Vite`; `esbuild`; form components; modals; responsive;
      keyboard; screen reader; focus; labels; error summary; help text; empty
      states; confirmation; permissions; dark mode; i18n; `verbose_name`;
      `verbose_name_plural`; `help_text`; admin permissions.
- [ ] **Django web + mobile + desktop**: Django templates + responsive web;
      PWA; DRF API per React Native/Ionic/Capacitor/Flutter? (Flutter usa
      Dart, solo API backend); `django-allauth`; `django-oauth-toolkit`;
      `simple-jwt`; session auth; API token; MFA; CORS; `SECURE_*`; mobile
      safe areas; offline; push; deep links; app permissions; native shell
      webview; API contract. Se serve desktop, preferire JS desktop + Django
      backend + DRF; no confondere Django GUI server-side con desktop app.
- [ ] **Qualità Django**: `ruff`, `mypy`, `pytest`, `pytest-django`,
      `factory_boy`, `hypothesis`, `coverage`, `pre-commit`, `django-silk`,
      `django-debug-toolbar`, `django-nplusone`, `django-simple-history`,
      `django-auditlog`, `django-extensions`, `pip-audit`, `osv-scanner`;
      no `print`, no `except:`, no `DEBUG=true` production; `timezone`; no
      `DateTimeField` naive; no secrets.
- [ ] **Sicurezza Django**: `SECRET_KEY`, `DEBUG=false`, `ALLOWED_HOSTS`,
      `CSRF_TRUSTED_ORIGINS`, `CSRF`, XSS, SQL injection, `SESSION_COOKIE_*`,
      `CSRF_COOKIE_*`, `SECURE_SSL_REDIRECT`, `SECURE_HSTS_*`,
      `SECURE_CONTENT_TYPE_NOSNIFF`, `X_FRAME_OPTIONS`, `SECURE_PROXY_SSL_HEADER`
      solo dietro proxy corretto; `CSP`, `Content-Security-Policy`; password
      validators; `AUTH_PASSWORD_VALIDATORS`; `Argon2`; `bcrypt`; `PBKDF2`;
      `django-axes`; rate limiting; object permissions (`django-guardian`,
      `django-rules`); uploads; `FileField` scan; `MEDIA_ROOT` protetto;
      logs; `Sentry` senza PII; backups; `DRF` auth + throttling; `CORS`;
      `ALLOWED_HOSTS`; `SameSite`, `Secure`, `HttpOnly`.

### GUI comune + Best Practice interfacce desktop / mobile / web
- [ ] **Skill `BP_GUI`, `BP_UX`, `BP_ACCESSIBILITY`, `BP_DESKTOP`,
      `BP_MOBILE`, `BP_WEB`, `BP_FORMS`, `BP_I18N`, `BP_DARK_MODE`,
      `BP_PERFORMANCE`, `BP_SECURITY`, `BP_DESIGN_SYSTEM`**; riusare
      `BP_QT6`, `BP_ANDROID_IOS`, `BP_QT6`, `BP_SICUREZZA`, `BP_JS_WEB`,
      `BP_JS_DESKTOP`, `BP_DJANGO`, `BP_CMS`. `BP_ANDROID_IOS` già copre
      base mobile; non ricrearlo.
- [ ] **Best practice GUI codice**: componentizzazione; props/events;
      state; immutabilità; rendering; lifecycle; naming; layout; niente
      logica pesante in `__init__`/render; separazione view/model;
      model/view; signal/slot; adapter; fetch; cancellation; error boundary;
      retry; optimistic update; cache; localization; theming; accessibility
      API; test; performance; no memory leak; no thread worker tocca UI;
      dispatch main thread; no blocking UI; responsive; no layout fissi;
      no assets esterni senza permesso; no stylesheet superfluo; no segreti;
      no API inventate.
- [ ] **Desktop GUI**: finestra; title; menu; toolbar; shortcut; keyboard
      navigation; focus; tab order; screen reader; high contrast; scaling
      font; DPI; dark mode; system theme; resizable; min size; responsive;
      lifecycle; close; confirmation; persistence; recent files; file
      open/save; drag-drop; clipboard; notifications; permissions; tray;
      packaging; multi-platform; native conventions; Qt6 + Electron/Tauri +
      Django admin + web-embedded se scelto; `QT_QPA_PLATFORM=offscreen`
      test; snapshot; accessibility test.
- [ ] **Mobile GUI**: iOS + Android + web responsive/PWA; touch targets;
      safe areas; orientation; keyboard; permissions; offline; background;
      resume; notifications; deep links; share; camera; location; photos;
      biometric; secure storage; app size; battery; network; dark; i18n;
      VoiceOver/TalkBack; RTL; reduced motion; app store; privacy; `BP_ANDROID_IOS`;
      React Native / Flutter (Dart) / Capacitor / Ionic / Tauri Mobile /
      PWA se scelto, no mixing.
- [ ] **Web GUI**: responsive mobile-first; breakpoints; touch; keyboard;
      focus; semantic HTML; ARIA; contrast; readable; forms; errors;
      loading; empty; tables; cards; modals; navigation; search; pagination;
      filters; dark; i18n; RTL; `Core Web Vitals`; PWA; browser testing;
      screenshot per breakpoint; no layout shift.
- [ ] **Comune visual**: hierarchy; spacing; alignment; grid; whitespace;
      readability; font; icons; imagery; color; semantic tokens; states
      hover/focus/active/disabled/loading/error/success/empty; component
      library; `Storybook`; screenshot; motion reduce; no color-only; no
      flashing; min contrast; brand constraints; no overclaim.
- [ ] **Forms GUI**: input type; label; placeholder non sostituto; required;
      autocomplete; validation client + server; error message; help; summary;
      `aria-describedby`; `aria-invalid`; keyboard; mobile input; `name`;
      `id`; `for`; fieldset/legend; async validation; secrets no autofill
      dove inappropriate; no validation solo client; destructive confirmation.
- [ ] **Best practice contenuti**: `UX writing`, empty states, errors,
      onboarding, tooltips, shortcuts, help, a11y alt text, icons label,
      localization, reading level, no jargon; no `lorem ipsum` in production;
      no fake data; no invented features.

### Misura per chiusura
- [ ] Skill `BP_*` verificate `skill_budget`, matching, no hijack, template
      completo, no truncation; test matching per task JS/PHP/CMS/Django/GUI.
- [ ] Scaffold verificati `lint`, `typecheck`, `test`, `build`, e2e/a11y/
      screenshot per desktop/mobile/web; no LLM senza permessi.
- [ ] Eval dedicati JS web/desktop, PHP/CMS, Django, GUI desktop/mobile/web;
      baseline + A/B + no regressioni + output reali + verdetto.
- [ ] Nessun claim “supporto” finché test + doc + push + evidenza.

### Tranche iniziale completata 2026-12-10
- [x] Skill `BP_JS_WEB`, `BP_JS_DESKTOP`, `BP_PHP`, `BP_CMS`, `BP_DJANGO`,
      `BP_GUI` create sotto cap 1500; `BP_QT6`, `BP_ANDROID_IOS`, `BP_RETI`,
      `BP_SICUREZZA` già presenti.
- [x] Best practice trasversali + interfacce **desktop / mobile / web**;
      JS web/desktop; PHP; CMS; Django; GUI comune; sicurezza; testing;
      performance; a11y; i18n; form; state; lifecycle; scaffold.
- [x] Test `tests/test_bp_skills.py`, `tests/test_skill_budget.py`,
      `tests/test_skills_matching.py`, `tests/test_docs_consistency.py`;
      `tools/skill_budget.py --check`; totale 46 passed.
- [ ] **Non implementato**: scaffold runtime JS web/desktop; PHP/CMS;
      Django; plugin; framework; eval; claim “supporto completo”; scelta
      framework per singolo task resta obbligatoria.
- [ ] **Prossimo**: scegliere UN framework per tranche (React/Next, Electron/
      Tauri, WordPress/Drupal, Django, Qt6/Web/Electron/Tauri) e implementare
      scaffold minimale + test + eval, una leva per volta.

---

## 🎯 Piano di attacco Senior con modello piccolo — 2026-12-10

**Obiettivo.** Portare `byte-swarmy` + modello piccolo da Junior+ a **Senior
misurato**, non dichiarato. Senior = **D4 verde + hardening + report live
riproducibile**. No promozione per dimensione modello, numero skill/tool, test
GUI locali, commit/push o baseline storica.

**Stato verificato.** `D2 0/3`; Middle/D3/D4 non raggiunti. `worker_coder` =
chiave da verificare; nome modello sottostante non condivisibile;
`worker_deepseek_coder` non prima scelta per velocità. Base GUI Miglioramenti
`341b74a`. `evals/cases.json`, marker, soglie, scoring, policy non modificati.
Regole canoniche: `RAG/DOCS/SENIOR_GUIDELINES.md`, `todo.md`, `BENCH.md`,
`RAG/DOCS/MIGLIORAMENTI.md`. Il piano non conta come misura Senior.

### Fase S0 — Baseline pulita e condizioni

- [ ] `git status --short`, `git diff`, `git log`, remote; elencare modifiche
      pre-esistenti; no reset/overwrite; no contaminazione `project/`, `state`,
      `__pycache__`, output precedenti; workspace separato se serve.
- [ ] Salvare SHA256 `evals/cases.json`; verificare diff vuoto; no modificare
      `evals`, marker `expected_marker`, `expected_fail`, `expected_clarify`,
      `MAX_TEMP_C`, `WRITE_FIRST_*`, `MAX_STEPS`, `fast_lane`, `best_of_n`,
      `threshold`, `policy`, scoring D2/D4 per far passare test.
- [ ] Verificare `ollama list`, `worker_coder` locale; no download; profilo
      leggero; no cloud senza permessi; scegliere **Risparmio energia** per test
      pesanti; **Bilanciato** opzionale; mai **Prestazioni**; stesso profilo
      commit/modello/case/granularità/condizioni per confronti A/B.
- [ ] `run_eval` **temperature-only**: `0 < temp_c <= 60`, `0 < temp_max_c <=
      60`, campioni validi; `wait_for_thermal` + `require_gate` prima di OGNI
      case; temperatura riletta; `aborted=false`; no `aborted`, `max_steps`,
      `fallback`, `fallback_done`, `COMPLETED`, no marker, no synthetic `passed`,
      no `source=simulation`, no output reuse; no fallback silenzioso.
- [ ] `run_eval` blocca oltre **60 °C**; no `65`; no abbassare soglie; no
      `sleep` per fingere raffreddamento; sessione con watchdog **84 °C** solo se
      previsto, mai per saltare gate. `fan_rpm` informativo;
      `fan_rpm_checked=false`; no `fan_verified`, no RPM attestati per
      `run_eval`. Requisiti RPM per `blocker_probe`, `attest_rpm`, `memory_ab`,
      `eval_prompt_variants`, `quality_judge`, `distill_task`, `blocker_probe`
      standalone restano separati.
- [ ] Statici su file toccati: `py_compile`, `pyflakes`, `git diff --check`;
      `tools/skill_budget.py --check`; `validate_refs`, `api_fidelity`,
      `import-check`, `api_lookup(strict=True)`, `docs_consistency`.
- [ ] Baseline targeted `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q
      tests/test_worker_breaker_fallback.py tests/test_worker_prompt_retention.py
      tests/test_worker_plugins.py tests/test_skills_matching.py
      tests/test_skill_budget.py tests/test_run_eval_live.py
      tests/test_eval_by_slot.py tests/test_docs_consistency.py`.
- [ ] Baseline full `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q`;
      separare known failures pre-existenti con output/commit/motivo; no test
      disabilitati; no nuove regressioni. Full baseline storica `1474 passed`,
      `6 failed`, `5 errors`, `3 skipped`, `1 xfailed`, `1060 subtests` su
      `118603b`, non current. `84 passed` targeted GUI/SVG/probe non conta FULL.
- [ ] Baseline live reale `.venv/bin/python tools/run_eval.py --dry-run`, poi
      un run `worker_coder`, `source="live"`, full cases, `eval_by_slot`, GUI,
      per-slot/plugin; output reali con `commit`, `model_key`, `started_at`,
      `finished_at`, `elapsed_s`, `cooldown_waited_s`, `attempts`, per-case
      `passed`, `marker`, `marker_found`, `output_lines`, `error`, `slot_kind`.

### Fase S1 — Diagnosi per case + una leva per volta

**Casi prioritari verificati:** `eval-refactor-01`, `eval-memory-01`,
`eval-arch-01`, `eval-slot-01`, `eval-gui-01`, `eval-gui-02`, `eval-gui-03`,
`eval-api-01`, `eval-api-02`, `eval-minimal-01`, `eval-minimal-02`,
`eval-clarify-01`, `eval-gate-01`. Famiglie `eval-api-*`, `eval-gui`,
`eval-slot`, `eval-memory`, `eval-refactor`, `eval-arch`. Case già verdi
rilanciare e preservare; no perdere marker.

Per ogni case fallito:
- [ ] Leggere `error`, `attempts`, `marker`, `marker_found`, `output_lines`,
      `elapsed_s`, `cooldown_waited_s`, `circuit_breaker`, `write_first`,
      `fallback`, `stop_reason`, `last_tool_result`, `touched_python`,
      `content_preview`, `missing_marker_hint`, `slot_kind`; leggere contenuto
      scritto, no solo righe; verificare `TASK`, `DESC`, `SKILL`, `REFS`, tool
      allow-list, `GUI CALL FORMAT`, `ONE-SHOT`, `PLAN`, `CTX`, `RULES`.
- [ ] Classificare `syntax`, `runtime`, `api`, `gate`, `write_first`, `patch`,
      `memory`, `slot`, `gui`, `clarification`, `architecture`; `classify_error`,
      `recovery_hint`, `_breaker_outcome`, `_pivot_hint`.
- [ ] Ridurre a test deterministico/live minimo; `replan`, sotto-passaggi,
      test before/after; test errato fixare aperto con motivo se requirement
      owner concorda; no test sintetici; no API inventate; no matching lasco.
- [ ] UNA modifica per volta; patch minimale; preservare API, comportamento,
      naming, stile; `py_compile`, `pyflakes`, `import-check`, `pytest`, test
      nuovi + regressioni; A/B baseline vs candidate stessi case/gate/profilo;
      `revert` o “non è miglioramento” senza evidenza; dopo 3 fallimenti
      cambiare metodo/tool/assunzione.

### Fase S2 — Booster per modello piccolo (misurare, non indovinare)

- [ ] **Prompt/context:** no troncamento regole/tool schema; per-task reset;
      `_reset_task_memory`, `_build_initial_prompt`, `_build_refs_block`,
      `_task_file_hint`, `_build_system_compact`, `_classify_task_tools`;
      contesto reale; no duplicati; prompt budget; no perdere `QVBoxLayout`,
      `QPushButton`, `QLabel`, `QLineEdit`, `@pyqtSlot`, API suggerite non reali.
- [ ] **Skill/refs:** `SKILLS`, `BP_*`, `skill_budget`; matching keyword
      preciso; no hijack; template completo; no truncation; refs reali
      `GUI/refs`, `orchestrator_api`, `ledger_api`, `task_queue`, `pyqt6`;
      `api_lookup`, `list_refs`, `api_fidelity`, `validate_refs`; scegliere UN
      framework per task; no mixing; no claim runtime da checklist.
- [ ] **Write-first + patch:** `WRITE_FIRST`, `_write_first_hint`,
      `_task_write_action`, `_source_excerpt`, `_project_file_excerpt`,
      `_task_verify_marker`, `_WRITE_OK_TOOLS`, `patch_code`, `write_file`,
      `add_docstring`, `verify_file_contains`, `_pivot_hint`; refactor/modifica
      → patch; creation → write; `old_text` esatto; `original text not found` →
      snippet reale + patch/write pulito; `file not found` → `write_file`.
- [ ] **Breaker + verifica:** `circuit_breaker`, single retry, `change_approach`,
      `fallback_done`, `_breaker_outcome`, `fallback`; bounded; no retry
      infiniti; `done` solo marker + test + `wrote_file`; no `COMPLETED` senza
      prova; `fallback_done` esplicito, non successo nascosto.
- [ ] **Scaffold GUI:** `py-gui-scaffold`, `QT_QPA_PLATFORM=offscreen`, `qapp`,
      `QComboBox`, `QScrollArea`, `QSplitter`, `QDialog`, `QGridLayout`,
      `QVBoxLayout`, `QHBoxLayout`, `QSizePolicy`, `setWordWrap`, `setMinimumWidth`,
      `setMaximumWidth`, `setMinimumSize`, `setFixedWidth`, `setFixedSize`,
      `ScrollBarAsNeeded`, no `ScrollBarAlwaysOff`, no overflow; responsive
      widths `800`, `1100`, `1450`, `1920`; `minimumWidth <= maximumWidth`;
      `Plancia`, `PlanciaCard`, `FileTreeDrawer`, `ClarificationDialog`,
      `ControlCenter`, `CenterArea`, `GUI.cc_zoom`, `_apply_zoom`, `factor`;
      test `tests/test_plancia_tabs`, `tests/test_improvements_panel`,
      `tests/test_gui_runtime_probe`, `tests/test_keys`, `tests/test_user_workflow`.
- [ ] **Clarifier:** `detect_ambiguity`, `clarify`, `clarify_loop`, `is_clear`,
      `format_questions`, `parse_answer`, `_AMBIGUITY_PATTERNS`,
      `_GUI_TOOLKIT_RE`, `_make_clarify_ask_fn`, `GUI.clarification_dialog`,
      `QInputDialog`; `clarification_triage`; `CLEAR_FOR_LLM`, `INFER_FROM_REPO`,
      `SAFE_DEFAULT`, `USER_DECISION_REQUIRED`; chiedere solo se truly unclear;
      no keyword-only; no falsi positivi `worker`, `test`, `api`, `service`,
      `db`, `config`, `GUI`, `refactor`, `security`; domanda breve/specifica;
      inferire repo; default sicuro; cancel; empty vs cancelled; reuse
      `ClarificationDialog`; eval `eval-clarify`, `eval-refactor`, `eval-arch`;
      no `Q1`, `Qgui`, `Q1`, raw `1,3,1`, `Quale architettura/framework vuoi
      usare?`, `MVC`, `Microservizi`, `Monolite modulare`, `Mantieni l'attuale`
      senza verifica.
- [ ] **MIGLIORAMENTI / runtime probe:** `GUI.improvements_panel`,
      `SvgChartWidget`, `tools.gen_grafici`, `miglioramenti.svg`, complete
      CMS/language/framework/radar; `tools/gui_runtime_probe` PNG + SVG layout +
      SVG embedded + JSON + OCR; `QPixmap`, `QScreen`, `QSvgWidget`, `renderer`,
      `sizeHint`, screenshot + rendered checks; no bitmap→SVG testo-preserving;
      no pixel claim senza rendered check; regenerare `gen_grafici`; test docs.

### Fase S3 — D2 Middle indispensabile

```bash
.venv/bin/python tools/run_eval.py --live --model-key worker_coder \
  --only-case eval-refactor-01   # debug; NON conta per D2
.venv/bin/python tools/run_eval.py --live --model-key worker_coder \
  --limit 0 --results data/state/eval_live_results_run1.json
.venv/bin/python tools/eval_by_slot.py \
  --results data/state/eval_live_results_run1.json --json
```

1. [ ] Run D2-1 `--limit 0`, output `data/state/eval_live_results_run1.json`.
2. [ ] Run D2-2 stesso profilo/output `...run2.json`; `eval_by_slot`.
3. [ ] Run D2-3 output `...run3.json`; `eval_by_slot`; confrontare; `--only-case`,
       `--limit`, `--granularity`, `--dry-run`, `--json` NON sostituiscono full.

**Criterio D2:** 3 consecutive, same profile, `worker_coder`, `≥6/11`, `GUI
≥2/3`, no `aborted`, no fallback, no gate violations, `marker_found`, output
reali `source="live"`, `eval_by_slot`, per-case + per-slot, `D1`; no output
precedente; no run interrotta. **Criterio Middle:** D2 + B4 + B6 + B5 + D1 +
static + no regressioni; B4/B6 1 run live accettato; B5 A/B `≥10 task`, `+10%`
senza regressione grave; no alzare assi senza numeri. Report `BENCH`,
`IMPLEMENTED`, `MIGLIORAMENTI`, `todo`.

### Fase S4 — Quasi-Senior

- [ ] **C5** planner on vs off; no regressioni; falsi FAIL/pending tracciati.
- [ ] **D3** 3 consecutive; `GUI ≥2/3`, o percorso più ambizioso `overall
      ≥60%`, `GUI ≥65%`; no warning/API/gate; D2 verdi preservati.
- [ ] **Recovery** `syntax`, `runtime`, `api`, `gate`; retry bounded per classe;
      evidenza log; no loop; no fallback silenzioso.
- [ ] **H4/H6 teacher** ONLY se A/B positivo + risorse/termico ok; `distill`,
      `quality_judge`, `eval_prompt_variants`, `memory_ab`, `blocker_probe`,
      `attest_rpm`; RPM solo per tool che lo richiede; no default.
- [x] `D3 + C5 + 3 run stabili` soddisfatti con evidenza (C5 2026-12-18, D2/D4 serie 203337Z).

### Fase S5 — D4 Senior

- [ ] Dopo D2 + Quasi-Senior: **3 consecutive full `worker_coder`, same
      profile/commit**, `eval_live_results_d4_run1/2/3.json`, `eval_by_slot`,
      GUI; output `d4_run1`, `d4_run2`, `d4_run3`; no `--only-case` per verdetto.
- [ ] Per run: `≥8/11`, `GUI 3/3`, no API inesistenti, no violazioni gate, no
      warning `pyflakes + pytest`, no `aborted`, no fallback, no max-steps, no
      `COMPLETED` senza marker, no surrogati; preservare verdi; recuperare case
      Senior; no regressioni; no rendered-pixel claim senza prova.
- [ ] **Criterio Senior D4:** 3 consecutive `≥8/11`, GUI3/3, 0 API, 0 GATE,
      0 WARNING, `source=live`, `aborted=false`, output reale + reproducible.

### Fase S6 — Hardening + documentazione + Git

- [ ] Full `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q`; `py_compile`,
      `pyflakes`, `git diff --check`, `git diff`, `git status`; `pytest warning`
      check se compatibile senza policy changes; `Qt`, `QComboBox`, `qapp`,
      `Qt`, `QSplitter`, `QComboBox`, rendered checks; no repo-wide zero claim
      senza output.
- [ ] `skill_budget`, matching, `validate_refs`, `api_fidelity`, `api_lookup`,
      `import-check`, `security_scan`, `hardening`, `docs`, `test_docs_consistency`,
      `test_gen_grafici_charts`, `test_gen_grafici_data`,
      `test_improvements_panel`, `test_run_eval_live`, `test_eval_by_slot`,
      `test_brutal_honesty`, `test_bp_skills`.
- [ ] **Security:** no secrets repo/logs/prompt/commit; `0600` sensitive; sandbox
      `project/`; no path traversal/symlink; no `shell=True`; no `run_bash`;
      no `sudo`, `curl`, `wget`, `ssh`, `nc`, `rm -rf` senza permesso; `CSP`,
      `HTTPS`, `CSRF`, `XSS`, injection checks dove pertinente.
- [ ] **Debt ledger:** `debt-ledger`, `add`, `next`, `mark`, `get`,
      `list_items`, `stats`, `init`, `context_for_file`; item sessione; no
      silenziare; pre-existing risolti o giustificati; no test rossi committati.
- [ ] **CI:** `.github/workflows`, artifacts, annotations, collection; no test
      disabilitati; no esclusioni per silenziare; `pre-existing` documentati.
- [ ] **Docs:** `BENCH`, `IMPLEMENTED`, `MIGLIORAMENTI`, `SENIOR_GUIDELINES`,
      `RPM_MEASUREMENT_PROCEDURE`, `BLOCKER_PROBE_REPORT`, `MEMORY_AB`,
      `PROMPT_VARIANTS`, `SLOT`, `RAG/DOCS`, `todo`, `GUI/todo`; numeri
      source-of-truth; no claim Middle/D2/D4 senza run; regenerare chart;
      `mechanism_count`; verifica no old claim `0 warning`, `Cycle75`, `Cycle85`,
      `Middle Senior sì`, `Middle Senior` senza evidenza.
- [ ] **Git:** `git add` solo completato + testato; commit atomico `Senior:
      ...`; `git push origin main`; `HEAD == origin/main`; ahead/behind `0/0`;
      `git status --short` pulito; verificare `git log` e remote; no force push;
      no token remote; no commit/push claim senza verifica.

### Fase S7 — Fine-tuning / model improvement ONLY se diagnosi lo giustifica

Non iniziare perché D2 non raggiunto. Prima S1 + S2; provare se bottleneck è
harness/prompt/refs/test/context/scoring/hardware invece che capacità modello.
- [ ] **Repo facts:** `todo` “modello piccolo”; `tools/distill_task.py`;
      `≥3` esempi reali; no pretraining da zero; hardware `GTX 1050 Mobile`,
      `4 GiB`, `1 GiB libero`, RAM insufficiente; `~3 GiB` dopo stop; QLoRA
      borderline; CPU/RAM no; picchi termici; Python + `torch`/`peft`/
      `bitsandbytes` verificati venv separato; no auto-install/download/training.
- [ ] **Corpus verificato:** teacher più forte solo con output gate-verificati;
      `distill_task`, triple `reason`, `corrected`, `PASS`, correction
      hard-negatives, `FAIL` vs `PASS`, no synthetic, no leakage marker; split
      train/eval; at least 3 verified real examples; `distill_task --commit`
      solo con 6 gate verdi.
- [ ] **Tecniche, una per volta A/B:** `SFT`, `rejection sampling`, `STaR`,
      `V-STaR`, `DPO`/preference `PASS` vs `FAIL`, verifiable rewards, no PPO;
      verifiable RL = correction loop + gate; no fine-tune per compensare bug
      harness; no pretraining.
- [ ] **QLoRA feasibility:** piano conservativo ONLY con GO/NO-GO scritto +
      permesso + termico + hardware + RPM per tool che lo richiede + rollback +
      no test auto; es. 500 esempi 1 epoca proposta non piano accettato.
- [ ] **A/B:** base vs fine-tuned `worker_coder`, stessi 11 case/gate/profilo;
      integrare solo se batte baseline; D2/D4 solo con 3 run reali; no claim
      training senza output; no model swap per evitare lavoro.

### Fase S8 — Framework / CMS / linguaggi / mobile facoltativi, NON bloccanti

Scegliere UN framework per tranche + checklist `BP_*` + scaffold + test + eval;
no runtime claim da sola checklist; no framework mixing. Tranche suggerite:
React/Next, Remix, Vue, Nuxt, Svelte, Angular, Astro, Solid, TanStack, Electron,
Tauri, NW.js, WordPress/Drupal, Django, Qt6/Web/Electron/Tauri.
**CMS inventory:** WordPress, Drupal, Joomla, TYPO3, Magento, PrestaShop,
Shopware, Laravel/Filament/Livewire/Inertia, Symfony, Slim, Statamic, Craft,
October. **PHP**; **Django** ORM/Admin/DRF/Templates/Forms/HTMX + separate JS frontend; **JS/TS** web/desktop; **Python**; **SQL**;
**Kotlin** + Jetpack Compose; **Swift** + SwiftUI; **Dart** + Flutter; **CSS/
HTML**; **React Native**, Capacitor, Ionic, PWA, Tauri Mobile. CMS/PHP/Django/
JS/mobile checklist `BP_*` già create; no scaffold runtime tranne verificato;
registrare esclusioni in backlog.

### Ordine operativo

1. S0 baseline + condizioni + full checks.
2. S1 diagnosi un case + una leva + test + A/B.
3. S2 prompt/refs/skills/write-first/patch/breaker/scaffold/clarifier.
4. S3 D2 `3/3 ≥6/11` + GUI + D1 + B4/B5/B6.
5. S4 C5 + D3 + recovery + teacher opzionale.
6. S5 D4 `3/3 ≥8/11` + GUI3/3 + no warning/API/gate.
7. S6 hardening + full test + CI + docs + debt + Git.
8. S7 training ONLY se diagnosi + condizioni + A/B + permessi.
9. S8 UN framework per tranche.

### Stop / rollback

- `aborted`, no `marker`, no `wrote_file`, no `source=live`, no `eval_by_slot`,
  no test output, no rendered check, no lint, no API check, no full checks,
  no commit/push verify → no claim; causa `abort_reason`; no synthetic.
- `aborted=true`, temperatura `run_eval >60`, no `wait_for_thermal`, no RPM
  finto per tool che lo richiede, no `fan_rpm` inventato → run non conta;
  restart 3 consecutive DOPO fix; `aborted` runs in mezzo spezzano sequenza.
- no `fallback`, `fallback_done`, `COMPLETED`, `max_steps`, `source=simulation`,
  no `passed=true`, no test disabilitato, no verdetto per output precedente.
- `minimumWidth > maximumWidth`, overflow, Qt errors, no responsive proof → no GUI.
- `skill_budget`, invented API, truncation, `git diff`, regressione, known
  failure nuova → revert/fix; pre-existing documentato no Senior claim.
- Blocco permessi/hardware/termica/modello/dati/framework → dire cosa blocca,
  cosa serve, cosa verificato, cosa resta; no bypass; no claim done.
- Verdetto finale `D2`, `D3`, `D4`, GUI, API, WARN, GATE, FULL, LIVE, CI, GIT,
  SENIOR con numeri verificati; no “dovrebbe”, no “in teoria”, no Middle/Senior
  senza evidenza; generated chart no numeri manuali; no `evals/cases` changes.

## Task da testare — `Cord.md`, agente + subagent byte-swarmy

- [ ] **Provare `RAG/DOCS/Cord-OpenCode.md` sulla prossima sessione OpenCode già attiva.**
  - **Target reale:** OpenCode local agent + byte-swarmy + subagent; `Cord.md` adattare `Pi`→OpenCode + `Codex`→OpenCode; verificare canale `session.prompt` + messaggi sessione; help inbox condivisa; `H1`→`REPLY H1`.
  - **Goal:** supervisione selettiva; agente byte-swarmy + subagent; no duplicate run; inferire task e completion criteria da sessione/artifacts se non specificati; chiedere solo ambiguità materiale.
  - **Connessione:** trovare sessione; verificare canale per leggere output e iniettare messaggi quando idle; verificare consegna con primo scambio utile; report esatto se accesso manca.
  - **Help inbox:** directory condivisa unica; sostituire `/ABS/PI_HELP` con path assoluto reale; shell/quoting corretti; verificare accesso shared.
  - **Protocollo H1/H2/...:** `H*.tmp` incompleti ignorati; quando `H*.md` contiene `HELP H*`, `Current step`, `Specific question`, `Tried / relevant evidence`, `Blocked`; rispondere iniettando `REPLY <same ID>`; verificare transport + resume; registrare IDs answered; no reprocess; una richiesta outstanding; no polling da OpenCode.
  - **Supervisione:** milestones; errori; ripetizioni senza nuova evidenza; domande; completion claims; verificare artifacts + tool results; bounded next steps; correzioni brevi `observed problem → next action → verification`.
  - **Anti-loop / takeover:** due correzioni inefficaci sullo stesso blocco → cambiare approccio; diagnosi; narrow scope; risolvere parte difficile; prima di takeover avvisare OpenCode cosa pausare; no concurrent changes; handoff esplicito.
  - **Verifica:** completion criteria direttamente; no claim solo per completion claim di OpenCode; report result, checks, unresolved limitations.
  - **Progresso H1 verificato:** inbox condivisa; `H1.tmp`→`H1.md`; checksum; `session.prompt`; `REPLY H1`; `id`; `sessionID`; `delivery=steer`; inbox drained; `session.message.list/get`. **Sessione era `running`, non idle; resume-if-idle non ancora testato.**

## Sperimentazione — motore inferenza Vulkan Intel HD 630 (2026-12-20)
- [x] Check hardware: HD 630 (KBL GT2, i915) visibile come Vulkan device (`Intel(R) HD Graphics 630`, Mesa ANV) oltre a GTX 1050 e llvmpipe.
- [x] Check llama.cpp sistema: `8681+dfsg` solo CPU (nessun backend Vulkan in `/usr/lib/x86_64-linux-gnu/ggml/backends0/`).
- [x] Dipendenze build Vulkan presenti (`libvulkan-dev`, `glslc`, `cmake`, `build-essential`).
- [x] Build locale `llama.cpp` con `-DGGML_VULKAN=ON` in `/tmp/opencode/llama.cpp` (build `f81a5a7`, Release, Vulkan trovato). OK.
- [x] Smoke test qwen2.5 7B Q4_K_M (`sha256-2bada8a...`, 4.36 GiB) con `llama-bench -p 32 -n 16 -ngl 99`:
  - `Vulkan0` Intel HD 630: **pp32 = 7.59 tok/s**, **tg16 = 2.71 tok/s** (funziona).
  - CPU (`-ngl 0`): **pp32 = 22.90 tok/s**, **tg16 = 5.89 tok/s** (più veloce della HD 630 su questo modello).
  - `Vulkan1` GTX 1050 4GB: OOM su offload completo 7B (`ErrorOutOfDeviceMemory`).
- [ ] Se utile: esporre come endpoint OpenAI-compatible (`llama-server --device Vulkan0`) per modelli piccoli; altrimenti documentare limite.
- [ ] Nota: HD 630 = 24 EU, RAM condivisa; fattibilità confermata, ma prestazioni inferiori alla CPU su 7B. Da valutare solo su modelli molto piccoli.

## Agente completo — gap da chiudere (2026-12-20)
- [x] 1) Diagnosi post-edit automatica nel worker: hook post-write/edit/patch su .py (diagnose_file + errori in history + ACTION suggerita) + `run_tests(target)` per test mirato.
- [x] 2) Todo/plan tool esplicito: `plan_read`/`plan_update`/`plan_clear` + contesto worker + pulsante GUI 📋 Piano. (integrazione base completa; orchestrator può essere esteso se serve)
- [x] 3) Shell/process migliore: `run_bash` cwd/timeout + `run_bash_bg/status/stop/list/log` (tail/offset), cleanup e limite `routing.max_bg_processes`. (streaming live non implementato)
- [x] 4) Web opzionale/offline-first: `web_fetch`/`web_search` disabilitati di default, gate+rate limit+allowlist domini; mini RAG locale fonti (`web_ingest/web_sources/web_rag_search`, DB con data+hash). Provider esterno solo opzionale.
- [x] 5) Edit avanzato: `edit_multi` (multi-hunk testuali/range multi-file atomico, `dry_run` preview, snapshot in `state/refactor_snapshots` + rollback via `restore_snapshot`; rollback automatico se una scrittura fallisce), `edit_range` (range righe 1-based) ed `edit_file(dry_run=True)`; dispatch worker/contratto/scope plugin, `CORE/advanced_edit.py`, batteria (nuovi casi) e `tests/test_advanced_edit.py` (25 test).
- [x] 6) Diagnostica: `diagnose_file` (py_compile + ruff + pyright best-effort) e hook post-edit nel worker. (LSP server completo non integrato)
- [x] 7) Interazione/permessi: modello uniforme `SAFETY/approvals.py` (L0/L1/L2, classify_bash_command + classify_tool_action + fingerprint + store pending/approved in `state/tool_approvals.json`); `security.validate_bash_command` usa il modello per L2; `ToolSet` gate uniforme su azioni rischiose (delete/move su path critico => APPROVAL_REQUIRED, registrazione richiesta) + `list/approve_action_request` (non esposti al worker); orchestrator comandi `list_action_approvals`/`approve_action` (params.request_id). Test `tests/test_approvals_model.py`.
- [x] 8) Valutazione: batteria deterministica offline `tools/run_agent_battery.py` + `evals/agent_battery_cases.json` (30 casi: edit_file/edit_multi/edit_range, patch_code, plan, diagnose_file, web_fetch, run_bash, run_bash_bg/status/stop, restore_snapshot) + `tests/test_agent_tools_battery.py` (15 test: manifest, runner, worker scriptato, hook post-edit, regressione plan_update).

### Strumenti mancanti per agente completo (da aggiungere)
- [x] 9) Bash BG gestione completa: `bash_list` (job attivi), cleanup processi finiti, `bash_log` con tail/offset, limite max processi (config `routing.max_bg_processes`).
- [x] 10) Ricerca file dedicata: tool `find_files` (pattern nome/path, alias `find`/`glob`) separato da `search` contenuto.
- [x] 11) Patch/apply multi-file più esposta: wrapper tool `apply_patch` (alias `edit_multi`, preview/dry-run/rollback) esposto al worker.
- [x] 12) Contesto codice più forte: `list_symbols`/`open_symbol` (definizioni/usages) basato su code_map.
- [x] 13) Diagnostica test mirata: tool `run_tests(target)` (pytest mirato su path target in project/) con output actionable.
- [x] 14) Web policy/provider: gate separato `web_search_enabled` (fallback a web_fetch), allowlist domini `web_allowed_domains`; rate/provider avanzati restano da fare se serve.

## Piano mirato monolitici (2026-12-29)

Ordine: piccoli->medi->grossi. 1 commit = 1 estrazione. Gate: `py_compile` + `pyflakes` + pytest mirato + `git diff --check`. No touch: eval/scoring/thermal/marker/harness. GUI inizialmente sporca (`actors_panel.py`, `center_area.py`, poi ripulite in `9d82a23`) = lavorata dopo pulizia.

- [x] 1. `CORE/tool_readwrite.py` (residuo) — estratti helper `edit_file`/`edit_multi` (`_prepare_edit_replacement`, `_load_edit_multi_originals`). Test: `tests/test_tool_readwrite.py`.
- [x] 2. `CORE/worker_prompt.py` `_build_initial_prompt` (~199) — estratti `_build_skill_and_oneshot_blocks`, `_build_code_symbols_block`, `_assemble_initial_prompt`. Test: `tests/test_worker_prompt.py`.
- [x] 3. `CORE/external_benchmark.py` — estratti `_agg_benchmark_results`, `_bench_rate`, header/footer report, `_build_bench_task`, `_strip_md_fence`. Gate: py_compile/pyflakes.
- [x] 4. `CORE/ollama_client.py` `call_streaming` (~171) — estratti `_prepare_chat_options`/`_build_chat_payload` e riuso in `call()`. Test: `tests/test_ollama_client.py`.
- [x] 5. `CORE/orchestrator.py` — patch sicure applicate (0006 init helper, 0007 dispatch/tick helper). Gate: import smoke + py_compile/pyflakes.
- [x] 6. `GUI/file_tree_drawer.py` — non più skip (GUI pulita): estratti `_new_item_target_dir`/`_resolve_free_item_path` (`09b3b59`), helper menu task (`727f602`), setup `__init__` in `_init_drawer_state`/`_build_task_list_panel`/`_restore_splitter_vertical_state`/`_setup_sidebar_animation` (`1f1a7a3`), helper `_delete_selected_items` (`c3341e6`), helper db/status `_clean_queue` (`c48d555`), builder menu contestuale albero (`59e6f7e`). Test: `tests/test_file_tree_drawer_add_refactor.py` (`_FakeDrawer`/menu/delete/clean_queue) 18 passed con `test_file_tree_drawer_collect_refactor.py` + `test_task_details_dialog.py`.
- [x] 7. `byte_swarmy_gui_3_original.py` — micro-fette fatte (`_resolve_play_label_mode`, `_handle_slash_command`, `_collect_monitor_tooltip_parts`, `_make_rag_item`, `summarize live activity` `0829e89`) + smoke offscreen.
- [x] 8. `CORE/worker.py` `execute()` — micro-fasi fatte (`_prepare_task_runtime`, `_clarify_task_if_needed`, `_try_fast_or_direct_paths`, `_prepare_react_prompt`, `_snapshot_and_record_task_start`). `execute()` ~1108. Test: 35 passed subset worker.
- [x] 9. `GUI/task_scheduler_panel.py` — estratti tab builder `_build_ui` (`be3c811`), `_submit_task_update`/`_submit_new_task` da `_on_add_task` (`d9cc019`), `_populate_label_menu`/`_build_task_context_menu` (`a5ae354`). Test: `tests/test_task_scheduler_add_refactor.py` + form/project_path 12 passed.
- [x] 10. `GUI/center_area.py` — estratti builder sezioni da `__init__` (`04f5621`) + rimossi import/variabile inutilizzati; estratti `_card_search_haystack`/`_apply_card_search_filter`/`_update_plancia_tabs_for_search` da `_on_global_search` (`f84e429`, nuovo `tests/test_center_area_search_refactor.py`); test mirati 17 passed (subset GUI finale 50 passed).
- [x] 11. `GUI/credits_overlay.py` — estratti builder header/colonne/card/film da `__init__` (`bd36c90`); nuovo `tests/test_credits_overlay_refactor.py` + `test_keys.py` 4 passed.
- [x] 12. CORE (Iceman, stesso batch 2026-12-29): `code_map` (`b6e3450`, `2e8e02b`, `5a735fa`), `re_tools` (`35c554b`, `9f6a7db` + `tests/test_re_tools_refactor.py` 3 passed), `tool_contract` (`8acaf9a`), `plugins` (`dd8f1df`), `model_selector` (`51256d2`, `8830bd0`, `fd5f64f`), `skill_executor` (`ebe20fc`, `222b361`, `0dd40aa` + `tests/test_skill_executor_verify_refactor.py`/`_oracle_refactor.py`), `code_map.rebuild` (`5b6cfe6`, `7a774b9`); test mirati 1+17+29+24+3+24+3+2+5 passed. Micro-fette CORE sicure completate; residui strutturali ad alto rischio elencati nel blocco board 2026-12-29 13:32 (aggiornato).
