# Refactoring BYTE-SWARMY — Report consegna

**Data**: 2026-12-29 · **Base**: `c566565` (origin/main) · **Branch**: `refactor/leva-file-tree-drawer`
**Metodo rispettato**: 1 leva alla volta → `py_compile` + `pyflakes` + test mirati → commit atomico.

## 📦 Come applicare le patch

```bash
cd byte-swarmy
git checkout -b refactor/leva-file-tree-drawer
git am patches-byte-swarmy/*.patch     # in ordine 0001 → 0008
# oppure, in un colpo solo:
git am patches-byte-swarmy/0001*.patch patches-byte-swarmy/0002*.patch ...
```

Ogni patch è un commit atomico con messaggio nella convenzione del repo
(`refactor(gui):`, `refactor(core):`, `test:`, `fix(gui):`).

---

## ✅ Fatto (8 commit)

| # | Commit | Contenuto |
|---|--------|-----------|
| 1 | `01b8f50` | `refactor(gui): estrai _current_target_dir` — dedup ~20 righe identiche in `_add_text_file`/`_add_folder` (`GUI/file_tree_drawer.py`) |
| 2 | `6c61db5` | `refactor(gui): estrai _resolve_name_conflict` — unifica il blocco "nome esistente → suggerimento (N)" di file e cartelle (parità comportamento verificata: `note (1).txt` / `src (1)`) |
| 3 | `b31bc74` | `refactor(gui): scomponi init file_tree_drawer` — estratti `_build_task_list_section` e `_restore_splitter_vertical_state` |
| 4 | `e52d18b` | `test:` 5 test comportamentali per `_resolve_name_conflict` (nome libero, suffisso (1), salto suffissi occupati, cartella senza estensione, rifiuto utente → None) |
| 5 | `d13298e` | `refactor(gui): estrai _build_task_context_menu` da `_on_task_context_menu` |
| 6 | `e61cb38` | `refactor(core): scomponi init orchestrator` — `__init__` 210 → ~35 righe; 10 helper (`_check_context_budget`, `_init_lifecycle`, `_init_core_components`, `_init_monitoring`, `_setup_timestral`, `_setup_llm_tuner`, `_setup_thermal_gate`, `_setup_hardware_strategy`, `_init_scheduler_and_dispatcher`, `_init_mcp_client`, `_init_runtime_state`, `_start_warmup`) |
| 7 | `42a7b96` | `refactor(core): estrai dispatch residuo da _tick` — `_tick` 210 → ~40 righe; 5 helper (`_handle_direct_task`, `_handle_planning_task`, `_passes_risk_and_boot_gates`, `_audit_gate_blocks`, `_execute_with_model_fallback`) |
| 8 | `17a7157` | `fix(gui): completa le 3 tab dello scheduler` — vedi "Scoperte" sotto |

### Riscontro meccanico

| File | Prima | Dopo |
|---|---|---|
| `GUI/file_tree_drawer.py` `__init__` | 86 righe | ~50 righe |
| `_add_text_file` + `_add_folder` | 140 righe (≈50% duplicate) | ~85 righe, zero duplicazione |
| `CORE/orchestrator.py` `__init__` | 210 righe | ~35 righe |
| `CORE/orchestrator.py` `_tick` | 210 righe | ~40 righe |
| `GUI/task_scheduler_panel.py` `_build_ui` | 50 righe + 3 tab morte | 60 righe con 3 tab funzionanti |

---

## 🔍 Scoperte (da revisionare)

### 1. 🟡 Bug sospetto pre-esistente: boot smoke non blocca l'esecuzione
In `CORE/orchestrator.py`, `_passes_risk_and_boot_gates` (ex `_tick`): dopo un
`BOOT_FAIL` il task viene marcato `failed` ma **il tick prosegue e il worker lo
esegue comunque** (manca un `return` dopo `self.queue.mark_failed(...)`).
Il risk gate invece ritorna correttamente. Nessun test copre questo caso.
**Comportamento preservato al 100% nel refactoring** (commento NOTA aggiunto
in codice). Da decidere se è intenzionale (fail-open volontario) o un bug.

### 2. 🔴 Fix incluso: le 3 tab dello scheduler erano vuote
Il commit `2c9e74d` (2026-11-27) ha rimosso la navigazione a combo e creato
`QTabWidget` con 3 tab — mai riempite: form, coda e approvazioni finivano tutti
nello scroll esterno e la barra delle tab occupava spazio a vuoto.
**Completato con il tuo ok**: form → tab "➕ Nuovo", lista → "📋 Coda"
(scroll interno), approvazioni → "🔒 Approvazioni" (scroll interno).
Rimossa `_on_nav_changed` orfana (residuo della combo cancellata).
Nuovo test `test_build_ui_popola_le_tre_tab` a tutela della struttura.

### 3. 🟡 Test pre-esistente in rosso (non causato dal refactoring)
`tests/test_labels_delete_sort.py::test_header_clicks_are_connected` fallisce
**anche su HEAD pulito** (`c566565`) con PyQt6 6.12.2 **e** 6.11.0 (versione
pinnata nel lock). Il test simula due click sull'header e si aspetta inversione
dell'ordinamento (`_sort_desc` True); il secondo click non viene registrato.
Verificato via `git stash`: fallisce prima delle mie modifiche. Probabile
interazione click-header/offscreen piattaforma-dipendente — da indagare su
macchina reale.

---

## 🧪 Gate eseguiti

- `py_compile` + `pyflakes` puliti su ogni file toccato
- Test mirati verdi a ogni leva: drawer/wiring/details/labels (22), scheduler (27),
  orchestrator/risk/execute/cycle47 (57), worker-breaker/scheduler/monthly-audit (53)
- **Suite completa su branch refactor: in corso al momento della stesura**
  (vedi aggiornamento sotto); comando usato:
  `QT_QPA_PLATFORM=offscreen python -m pytest -q tests/ --ignore=tests/archiviati`

## ⏳ Mancano (prossimi passi suggeriti, in ordine)

1. **`CORE/worker.py` `execute` (1191 righe, 🔴 alto rischio)** — richiede micro-fasi
   con test mirati/funzionali e la suite D2 live con Ollama (non eseguibile in
   sandbox: qui non c'è Ollama). Suggerimento di attacco: iniziare dai blocchi
   più isolati — "CIRCUIT BREAKER CHECK/STATE", "MARKER GATE", "QUALITY CONTROL" —
   ognuno già delimitato da commenti di sezione.
2. **16 moduli CORE medi** (`worker_prompt`, `context_budget`, `skill_executor`,
   `ollama_client`, `tool_readwrite`, `config_model`, `plugins`, `security`,
   `model_selector`, `re_tools`, `code_map`, `skill_proposer`, `thermal_manager`,
   `tool_contract`, `task_queue`, `external_benchmark`) — estrazioni meccaniche.
3. **`GUI/center_area.py` e `GUI/actors_panel.py`** — il tuo todo li segna "sporchi
   in worktree" con estrazioni locali non committate sulla tua macchina: non
   visibili da GitHub, vanno risolti lì prima.
4. **Analisi senior** del todo: logging uniforme (meno `try/except/pass` e `print`),
   sorgente verità GUI (copie `CLAUDE/`, root), CI/packaging.

---

| Complessità | ✅ Fatte | ⏳ Mancano | Note |
|---|---:|---|---|
| 🟢 Facile | 5 | 0 | estrazioni meccaniche GUI/CORE completate |
| 🟡 Media | 2 | 4 | tab scheduler completate; restano worktree sporco + 2 verifiche |
| 🔴 Complessa | 0 | 2 | worker.execute 1191 righe + analisi senior |
| **Totale** | **7** | **6** | **base `c566565`, 8 commit** |

**≈ 60% meccanico ✅** (del piano "Refactoring monoliti") · 🛡️ 3 scoperte documentate
(1 bug sospetto preservato, 1 bug fixato con approvazione, 1 test rosso pre-esistente)
· ⏳ `worker.execute` + moduli CORE medi da fare con validazione live D2.
