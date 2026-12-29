# 📈 Miglioramenti implementati — Cycle 70 → 123 (v0.3.18 → v0.3.34)

![Grafico miglioramenti](grafici/miglioramenti.svg)

> Rigenera il grafico con: `.venv/bin/python tools/gen_grafici.py`
> (deterministico, zero LLM — stesso input → stesso SVG byte-per-byte)

---

## 🎯 Il Goal: sistema a livello Middle Senior

Il modello (qwen2.5-coder:3b) **non diventerà un senior** — il verdetto
del Cycle 72 è sperimentale e chiaro (4 run / 4 fallimenti su creazioni
PyQt6). Il goal dichiarato è che il **SISTEMA** (modello + gate +
executor deterministico + refs + clarifier + test) operi **almeno a
livello middle senior, o quanto più vicino possibile**.

**Linee guida operative per Senior**, con criteri D2/D3/D4, checklist per
case, fix, test, sicurezza e performance: [`SENIOR_GUIDELINES.md`](SENIOR_GUIDELINES.md).

Scala (grafico D, criteri misurabili):

| Livello | Criterio | Stato |
|---|---|---|
| **Junior** — 1/4 | 3b nudo senza sistema: 0/4 task GUI, modifiche minime fallite, requirements sovrascritto | baseline (C72) |
| **Junior+** — 2/4 | Sistema v0.3.34: 42 meccanismi documentati/implementati (fast lane disabilitata: `enabled=false`, `best_of_n=1`), gate per-slot + assembler + import-check, corpus feedback, auto-skill/auto-tool validati, self-improvement misurabile. ⚠️ Zero Warning: 0 pytest warning al run3 2026-11-19, ma **pyflakes oggi in rosso** (conteggio nel [Brutal honesty](BRUTAL_HONESTY_REPORT.md)) | **◀ siamo qui** |
| **Middle** — 3/4 | ≥50% dei task chiusi al primo tentativo (senza correction), task GUI ≥50% | target intermedio |
| **Middle Senior** — 4/4 | **≥70% al primo tentativo; task GUI ≥75%; 0 simboli API inesistenti nei file scritti (gate import-check); 0 violazioni gate; 0 warning (pyflakes + pytest)** — ⚠️ **non raggiunto**: il tasso del corpus è su fixture interne, task GUI live non misurato, pyflakes in rosso | ★ GOAL |

Come si misura: la stessa suite (`verify_cycle.sh` + test di parità +
benchmark di sessione). Ogni meccanismo della sezione B è un gradino
verso il goal; il progresso è un numero, non un'impressione.

### Radar per asse (grafico E) — dove siamo deboli

| Asse | Oggi | Goal | Gap → azione (todo.md) |
|---|:-:|:-:|---|
| Task GUI (creazione) | 2/4 | 3/4 | E3: 4 template in `GUI/refs/templates/` + skill `py-gui-scaffold`, snapshot offscreen verdi; 3/4 richiede 1 task GUI live 🔒 termico (SLOT-3) |
| Mobile iOS/Android (creazione) | 2/4 | 3/4 | F1: template SwiftUI + Kotlin Compose, ref statici in `GUI/refs/mobile/`, skill `mobile-scaffold`, gate strutturale offline; **build non verificata** (SDK assenti), 3/4 richiede task live 🔒 termico |
| Modifiche minime | 3/4 | 4/4 | best-of-N **configurabile ma runtime disabilitato** (`fast_lane.enabled=false`, `best_of_n=1`), executor + disciplina |
| Refactoring mecc. | 4/4 | 4/4 | E1: `tools/refactor_guard.py` — AST + API pubblica + behavioral diff, 8/8 refactoring atomici verdi |
| Gate / verifica | 4/4 | 4/4 | punto di forza: gate per-slot + import-check |
| Fedeltà API | 4/4 | 4/4 | E2: ref `json`/`csv` generati e validati, 0 simboli indefiniti con `api_lookup(strict=True)` su 7 usi; costanti reali verificate come valori |
| Chiarimenti ambigui | 3/4 | 4/4 | clarifier esteso (3 pattern nuovi) |
| Architettura | 2/4 | 3/4 | SLOT: gate + assembler pronti, planner v2 (SLOT-3) |
| Memoria / contesto | 3/4 | 4/4 | A2–A3 triple con `reason` + `corrected`, A4 retrieval chiamabile, C2 report (copertura 100% = solo presenza di testo indicizzabile, **non** qualità del retrieval), E4 harness A/B pronto (10 task, soglie): impatto live resta 🔒 termico (C3) |

---

## 🧾 Brutal honesty — verifica dei report (Cycle 100)

> Report deterministico: [`RAG/DOCS/BRUTAL_HONESTY_REPORT.md`](BRUTAL_HONESTY_REPORT.md).
> Rigenera con `.venv/bin/python tools/brutal_honesty_report.py --out RAG/DOCS/BRUTAL_HONESTY_REPORT.md`.
> Stato dei blocchi M2–M6 misurato da [`RAG/DOCS/BLOCKER_PROBE_REPORT.md`](BLOCKER_PROBE_REPORT.md),
> rigenerabile con `.venv/bin/python tools/blocker_probe.py --out RAG/DOCS/BLOCKER_PROBE_REPORT.md`.
> Nessun LLM: i numeri vengono dal codice, dal TOML e dal corpus.

| Voce | Correzione applicata |
|---|---|
| Zero Warning | **Storia onesta**: il run3 2026-11-19 ebbe 0 pytest warning; al Cycle 100 pyflakes era riaperto con 23 finding. Ora (Cycle 102) è **0 finding sul codice attivo**, verdetto ✅ nel [report deterministico](BRUTAL_HONESTY_REPORT.md). |
| First-try 0.958 | Il numero è su **fixture interne** (test/adversarial/regressioni), non task utente. Il task GUI live è ora **misurato** (1/3, 33%): sotto soglia, nessun asse alzato. |
| Copertura retrieval 100% | Significa solo “testo indicizzabile presente”, non qualità del retrieval. |
| Best-of-N | Configurabile, ma `fast_lane.enabled=false` e `best_of_n=1`: **non attivo a runtime**. |
| 41 meccanismi | Sono **documentati/implementati**; non tutti abilitati o runtime, e alcuni sono report/harness. |
| Radar | I valori restano **giudizi espliciti** in `tools/gen_grafici.py`: qui correggiamo le frasi, non alziamo gli assi. |
| Blocchi M2–M6 | La sonda `tools/blocker_probe.py` misura sensori/nbfc/hardening/credenziali/CI e **non scrive** `fan_verified.json` se non ci sono RPM reali e ≤60 °C. Cycle 104: daemon nbfc attivo ma tachimetro non leggibile (0.00 anche al 100%): il gate resta chiuso, nessun valore inventato. |
| Mobile (F1) | Nuovo asse a **2/4** solo per scaffold strutturale offline: **non** build, **non** live. Non è una prova che il Middle sia raggiunto. |

---

## A. Audit robustezza Cycle 85 — i 15 difetti corretti, per categoria

| Categoria | N. | Dettaglio |
|---|---:|---|
| **Funzionalità silent-dead** | 6 | persistent_memory mai importata (contesto nel prompt sempre vuoto), `run_test_suite` dead-on-arrival, path host nel sandbox (bandit/mypy/lint), combo modelli (`_ollama_installed` inesistente), `__main__` di center_area, `def embed` orfano |
| **NameError mascherati** | 4 | `proj_name` (tooltip barra), `subprocess` (fallback sensors), `log` nel fallback tomli, doppio import + riga morta (`temps`) |
| **Anti-allucinazione (ref/docs)** | 2 | cross-contamination ref Qt (pyside+QApplication → pyqt6.md), semantica errata `toolset_api.md` |
| **Infra test / collection** | 2 | `tests/archiviati` (file troncato tracciato rompeva l'exit code), TestToolbarToggle auto-start nei test |
| **Parità GUI (back_btn)** | 1 | DebtLedgerPanel e FanPanel senza via di ritorno alla Plancia |

Commit: `4a1cb1a` (12 difetti) · `0bb4998` (parità GUI) · `72e1b71` (toolbar).

---

## B. I 42 meccanismi di robustezza e anti-allucinazione documentati/implementati

| # | Meccanismo | Introdotto |
|--:|---|---|
| 1 | Regola di parità GUI (ogni funzione del ledger → controllo in Plancia) | v0.3.18 (C70) |
| 2 | Runner v2 + fix keyword skill (anti-hijack) | v0.3.20 (C72) |
| 3 | `verify_cycle.sh` — verifica end-to-end completa | v0.3.22 (C75) |
| 4 | Hard cap wall-clock `--max-run-sec` + ventole prerequisito | v0.3.24 (C77) |
| 5 | `PROTECTED_FILES` (requirements, config, .gitignore, ...) | v0.3.25 (C79) |
| 6 | Guardia anti-shrink sospetto (≥500 byte → <20% bloccato) | v0.3.25 (C79) |
| 7 | Suite gate toolset (14 test `test_toolset_gates.py`) | v0.3.25 (C79) |
| 8 | `GUI/refs/` cheat sheet + tool `list_refs()` | v0.3.26 (C81) |
| 9 | Iniezione condizionale refs nel prompt (soglia ≥2 keyword) | v0.3.26 (C82) |
| 10 | Ref WM espliciti (tkinter, pyside6) + matching word-boundary | v0.3.27 (C83) |
| 11 | Clarifier: GUI senza toolkit → domanda (ask-if-vague) | v0.3.28 (C84) |
| 12 | Mutua esclusione famiglie Qt nei ref | v0.3.30 (C85) |
| 13 | `conftest.py` root: collection ermetica (archiviati ignorati) | v0.3.30 (C85) |
| 14 | `_sandbox_argv`: traduzione path host→sandbox (bandit/mypy/test) | v0.3.30 (C85) |
| 15 | `run_test_suite` reale: test del progetto nel sandbox + fallback pytest | v0.3.30 (C85) |
| 16 | Test toolbar ermetici (mai subprocess dai test) | v0.3.30 (C85c) |
| 17 | Metrica "primo colpo %" (queue.db.first_try + report tool) | v0.3.31 (C85i) |
| 18 | Gate per-slot (pyflakes/AST sul frammento prima dell'assembly) | v0.3.31 (C85j) |
| 19 | Assembler deterministico (marker `# @@slot` / `# @@imports`) | v0.3.31 (C85j) |
| 20 | Gate import-check (0 allucinazioni API, retry ≤2) | v0.3.31 (C85j) |
| 21 | Corpus di feedback (Triple JSONL + hook worker + curate CLI) | v0.3.31 (C85k) |
| 22 | Best-of-N con gate come giudice (fast lane) | v0.3.32 (C85l) |
| 23 | Watchdog backoff escalato + guardia crash-loop | v0.3.32 (C85l) |
| 24 | Refs interni (orchestrator/ledger/scheduler) + validate_refs.py | v0.3.32 (C85l) |
| 25 | Clarifier esteso (test runner, handler sistema, formato config) | v0.3.32 (C85l) |
| 26 | Zero Warning (Cycle 85): pyflakes 474 → 0 **all'epoca**; riaperto al Cycle 100 (23 finding), richiuso al Cycle 102 (0 finding) — vedi [Brutal honesty](BRUTAL_HONESTY_REPORT.md) | v0.3.32 (C85m) |

---

## C. Crescita della suite di test (run completa)

| Metrica | Cycle 75 (v0.3.22) | Cycle 85 (v0.3.30) |
|---|---:|---:|
| Test passati | 756 | **789** |
| Subtests passati | non tracciati | **1050** |
| Fallimenti | 3 (pre-esistenti) | **0** |
| Durata run | 387 s | 1134 s |

La durata è cresciuta **perché i gate ora eseguono veri comandi sandbox**
invece di morire istantaneamente su NameError: più lento, ma finalmente
reale. Nessun flake residuo: `test_functional_swarm` passa da solo
(7 passed, 21 min — lento ma verde), `TestToolbarToggle` corretto.

---

## D. Versione per versione

| Versione | Cycle | Cosa è stato implementato |
|---|---|---|
| v0.3.18 | 70 | Ledger integrato nella GUI, regola di parità |
| v0.3.19 | 71 | Skill `project-radiography`, coda ledger per-progetto |
| v0.3.20 | 72 | Root-cause skill-hijack provata + fix keywords, runner v2 |
| v0.3.21 | 73 | Lezione UEFI, sweep MCP (57 conversioni bare except) |
| v0.3.22 | 75 | `verify_cycle.sh` end-to-end, skill `debt-ledger` |
| v0.3.24 | 77 | Ventole in Plancia, `--max-run-sec`, gate termica coretemp |
| v0.3.25 | 79 | `PROTECTED_FILES`, shrink guard, test gate |
| v0.3.26 | 81 | `GUI/refs/` + `list_refs()` |
| v0.3.26+ | 82 | Iniezione condizionale cheat sheet nel prompt |
| v0.3.27 | 83 | Ref WM espliciti (tkinter, pyside6) |
| v0.3.28 | 84 | Clarifier ask-if-vague per GUI |
| v0.3.30 | 85 | Audit robustezza: 15 difetti corretti, test ermetici |
| v0.3.33 | 86 | Chat = banco di test (tools/skill on-off), client cloud Groq/Gemini/OpenRouter, sorting Archivio, dettaglio task a 2 colonne, scan segreti |
| v0.3.34 | 86 | Auto-skill + **auto-tool** per parole chiave; fix 403 Groq (User-Agent Cloudflare); test cloud live (11 modelli, 0,78 s) |
| v0.3.34 | 86 | Dotfile `.editorconfig`, `.gitattributes`, `.env.example` (variabili cloud documentate, `.env` gitignored) |
| v0.3.34 | 86 | Riordino `TOOLS/REVERSE_ENGINEERING/` (refuso corretto, 14 riferimenti), regola cartelle in `AGENT.md` #11 + README, 0 file senza docstring in `CORE/GUI/tools` |
| v0.3.34 | 86 | Fix dialog **Dettagli task** (`QWidget` non importato): la finestra si apre di nuovo; errori e task mancanti ora avvisano invece di fallire in silenzio; 4 test di regressione offscreen |
| v0.3.34 | 86 | Fix eliminazione etichette (tombstone default) e ordinamento Archivio (header `sectionsClickable`): 5 test offscreen, logica delete unificata |
| v0.3.34 | 86 | Skill `codice-morto` + tool `find_dead_code` (AST deterministico, report-only): registrato in firme/allowlist/dispatch/auto-tool, 7 test dedicati |
| v0.3.34 | 86 | Qualità: W011 (segnali header non cliccabili), fixture `qapp` condivisa, firme/versioni API verificate, `api_lookup(strict)`, rename in anteprima con snapshot/rollback, skill `refactoring-mecc` |

---

## E. Novità Cycle 86 — banco di prova modelli e organizzazione GUI (Nov 2026)

### Banco di prova modelli (Chat)

| Componente | File | Cosa fa |
|---|---|---|
| Pannello Chat | `GUI/chat_panel.py` | sezione collassabile in Plancia; source combo, models combo, tool/skill pickers, chiave API |
| Contesto selezionabile | `CORE/chat_context.py` | elenca tool (`TOOL_SIGNATURES`) e skill (`.opencode/skill/*/SKILL.md`), salva la selezione in `state/chat_tools_skills.json`, costruisce il blocco di system prompt (max 12k char) |
| Auto-skill | `CORE/auto_skill.py` | 27 skill con keyword IT/EN (23 al Cycle 86, 26 al Cycle 100), matching su parole intere, max 4 skill per prompt; anteprima live mentre si scrive; keyword extra da `state/auto_skill_keywords.json` |
| Auto-tool | `CORE/auto_tool.py` | 36 tool di `TOOL_SIGNATURES` (30 al Cycle 86) con keyword IT/EN, stesso motore di matching, max 4 tool per prompt; anteprima separata 🛠️; keyword extra da `state/auto_tool_keywords.json` |
| Client cloud | `CORE/cloud_client.py` | provider OpenAI-compatibili (Groq, Gemini, OpenRouter), `list_models`, `pick_default_model`, `chat`, chiavi in `state/cloud_api.json` (0600); User-Agent esplicito per aggirare il blocco Cloudflare 1010 |
| CLI di test | `tools/test_cloud_api.py` | `--save-key`, `--list`, `--prompt`, misura latenza e stampa la risposta |

Le skill restano **solo** in `.opencode/skill/`; le chiavi API non entrano mai
in git (`state/` → `data/`, entrambe gitignored) e il dialog usa
`EchoMode.Password`.

### Organizzazione GUI

| Miglioramento | Effetto |
|---|---|
| Toggle "Seleziona/deseleziona tutti" | glifo e stato coerenti (☐ vuoto / ☑ pieno) |
| Archivio — click su **Name** | ordine alfabetico A→Z, secondo click Z→A — click collegato e header reso `sectionsClickable` (prima il segnale non veniva emesso) |
| Archivio — click su **📄** | raggruppa per estensione; secondo click inverte cartelle/file; freccetta di ordinamento sull'header |
| Guardia W011 | il lint segnala `sectionClicked.connect` senza `setSectionsClickable(True)`: il bug non può più tornare silently |
| Dettaglio task | due colonne: metadati/log a sinistra, **Risultato** e **Progetti** a destra |
| Codice prodotto | click sul file → codice effettivo nel viewer (con ▶ Esegui) |
| Etichette | pallini colore nel menu contestuale, settings, completer `#`, colori rapidi |
| Rinomina etichetta | pulsante ✏️ accanto a 🎨 Cambia colore e 🗑️ Elimina; `GUI/label_actions.py` aggiorna registro e task in un unico posto |
| Dotfile di configurazione | `.editorconfig` (stile = `tools/lint_style.py`), `.gitattributes` (LF + binari + `linguist-generated`), `.env.example` (variabili cloud debug/sandbox; `.env` gitignored) |
| Regola delle cartelle | contenitori di primo livello in MAIUSCOLO, una cartella per categoria, nessun refuso o duplicato — `AGENT.md` guardrail #11 e README |
| Riordino tool RE | `REVERSE_ENGEREENING_TOOLS/` → `TOOLS/REVERSE_ENGINEERING/`; 14 riferimenti aggiornati, `$ROOT` nella copia di setup corretto |
| Docstring di modulo | 0 file senza docstring in `CORE/GUI/tools` (completati i 3 `__init__.py` vuoti) |
| Dettagli task | dialog ripristinato (`QWidget` importato); errori/task assenti mostrano un avviso; `tests/test_task_details_dialog.py` (4 test offscreen) |
| Elimina etichetta | conferma "Sì" ora elimina davvero: tombstone `state/labels_deleted.json` impedisce la ricreazione dei default; logica unificata in `delete_label_everywhere()` usata da 4 pannelli |
| Test regressione | `tests/test_labels_delete_sort.py`: 5 test offscreen (tombstone, ri-creazione, task, conferma dialog, click header) |

### Sicurezza dei segreti

| Controllo | Dettaglio |
|---|---|
| `tools/security_scan.py` S030 | rileva token/credenziali nell'URL dei remote git (`.git/config`) |
| `tools/security_scan.py` S031 | rileva token reali (GitHub/Groq/Gemini/OpenRouter/AWS/Slack) nei file **tracciati** e nel diff staged |
| mascheramento | il finding mostra solo i primi 4 caratteri (`ghp_…(40 char)`), mai il token intero |
| remote git | URL pulito `https://github.com/wildlux/byte-swarmy.git`; credenziali nel credential helper dell'utente (`~/.git-credentials`, 0600, fuori dal repo) |

### Novità 2026-11-22 — inventario regex e subagent

| Meccanismo | Dettaglio | Gate |
|---|---|---|
| Inventario regex | `tests/test_regex_inventory.py` scansiona con AST il registro (`DEFAULT_PATTERNS` + `LANG_HINTS`) e le chiamate `re.*` letterali in `CORE/`, `GUI/`, `tools/`: 24 pattern, 130 usages, 148 file, 0 invalidi/duplicati. Report: `RAG/DOCS/REGEX_INVENTORY.md` | 4 test verdi, `pytest -q -s` stampa tutto |
| Subagent 1-livello | `CORE/subagent.py` + tool `spawn_subagent`/`get_subagent_report`/`list_subagents`: figli con `AgentMemory` e ruoli modello esistenti, profondità ≤1, max 4, zero LLM in `spawn()`, gate ≤60 °C/`pause.flag`, cap wall-clock. Policy: `RAG/DOCS/SUBAGENTS.md` | 8 test offline verdi, zero rete/LLM |
| Verità della verifica (A1) | `verification_status` esplicito: `not_tested` non vale `verified`; richiede `run_test_suite` o override tracciato; marker nel report, non nel result | 7 test (-integrazione), contratto `execute()` invariato |
| Corpus verificabile (A2–A3) | `reason` popolato e troncato a 4000 char, `failed_definitively` nel corpus, curatore con `done` + `corrected` stratificati e `--only-done` | 11 test offline, dedup invariato |
| Retrieval nel loop (A4) | `retrieve_similar_task` in mapping/prompt/allowlist/dispatch/auto-tool, chiamabile ma non automatico | 4 test con retriever finto |
| Best-of-N configurabile (B1) | `OrchestratorConfig.best_of_n` tipizzato e clampato 1..8; `judge_candidates` puro: primo candidato che passa il gate, `all_rejected` esplicito. Loop live resta a 1 | 8 test + 55 regressioni, zero LLM |
| Skill proposer con gate (B2) | Auto-approvazione dopo 3 successi SOLO se gate deterministico verde; gate rosso = bozza intatta + report in `failures.json` + CLI `--gate`; backup `.backup.md` e metadati su ogni approvazione | 14 test + 22 regressioni, zero LLM |
| Override guard (B3) | `CORE/override_guard.py`: chiavi note, max 4 keyword, dedup accent-insensitive, null/duplicati/JSON rotti scartati con codice+report; collegato a entrambi i loader | 10 test + 4 subtest + 26 regressioni |
| Coerenza docs (C1) | MAX_STEPS=10 e baseline security=7 unica in `AGENT.md`/`SPECIFICATIONS`/`verify_cycle.sh`; `GUI/IMPLEMENTED.md` ridotto a stub; symlink `state→data/state` dichiarato | 4 test di coerenza, zero codice runtime toccato |
| Report self-improvement (C2) | `tools/self_improvement_report.py`: corpus/verdetti/first-try, gate skill, override invalidi, copertura retrieval; snapshot rigenerabile in `RAG/DOCS/SELF_IMPROVEMENT_REPORT.md` | 6 test + 6 subtest, zero LLM |
| Prompt lint (D1) | `tools/prompt_lint.py`: misura struttura del prompt reale (regole, tool, frasi, lingua, 1 azione/turno, tono); snapshot `RAG/DOCS/PROMPT_LINT_REPORT.md`. Ipotesi: struttura sì, tono no | 6 test, zero LLM; A/B live resta 🔒 termico |
| Refactor guard (E1) | `tools/refactor_guard.py`: AST + API pubblica invariata + behavioral diff (snapshot stdin→stdout); WARN se snapshot non conclusivo, FAIL su comportamento/sintassi/API | 8/8 casi atomici + 4 negativi, zero LLM; report `RAG/DOCS/REFACTOR_GUARD_REPORT.md` |
| API fidelity eval (E2) | `tools/api_fidelity_eval.py`: AST → `api_lookup(strict=True)` (stesso gate del worker) + ref `json`/`csv` validati; `strict` accetta costanti reali come valori, blocca callabili non introspettabili e simboli inventati | 7/7 simboli verificati, 0 indefiniti, 22 firme; 8 test, zero LLM; report `RAG/DOCS/API_FIDELITY_REPORT.md` |
| Scaffolding GUI (E3) | `GUI/refs/templates/`: 4 template PyQt6 (finestra, layout, segnali, QThread con `DirectConnection` per `quit`); skill `py-gui-scaffold` + keyword auto; i simboli Qt si verificano con `api_lookup` non-strict (le classi C++ non hanno firma) | 7 test offscreen con snapshot struttura/segnali/thread; zero LLM; 3/4 resta 🔒 termico |
| A/B memoria (E4) | `tools/memory_ab.py`: 10 task congelati (`5e6051bfc33d`), retriever/solver finti, due bracci con/senza contesto, soglie GO ≥0.60 e delta ≥0.20 fissate prima del live; gate termico `fan_rpm>0` e ≤60 °C | 8 test offline + report `RAG/DOCS/MEMORY_AB_REPORT.md`; il dry-run NON alza il radar, 4/4 richiede LLM live 🔒 termico |
| Scaffold mobile (F1) | `GUI/refs/templates/mobile_ios.swift.tpl` + `mobile_android.kt.tpl`, ref statici `GUI/refs/mobile/`, skill `mobile-scaffold` + keyword auto, `tools/mobile_scaffold_check.py`; `api_lookup` non applicabile a Swift/Kotlin | 6 test offline + report `RAG/DOCS/MOBILE_SCAFFOLD_REPORT.md`; build NON verificata (SDK assenti), nuovo asse Mobile 2/4, 3/4 🔒 termico |

### Novità 2026-12-05 — circuit-lab, RAG documenti, UX GUI

| Meccanismo | Dettaglio | Gate |
|---|---|---|
| Circuit-lab (solver + SVG) | `tools/circuit_solver.py` (DC serie, Ohm/Kirchhoff, LED/switch) + `tools/circuit_svg.py` + pannello GUI `Circuiti SVG` + skill `.opencode/skill/circuit-lab/SKILL.md`; output registrato in "Lavori e compiti" e apribile con doppio click | test offline solver/SVG/panel verdi, deterministico |
| RAG documenti locale | `CORE/rag_store.py` (ingest/list/read/search TF-IDF, stdlib) + `tools/rag_docs.py` + pannello GUI `RAG Documenti` + skill `rag-docs`; storage `RAG/ingested/` (gitignored) | test `test_rag_store.py` verdi, no LLM |
| Chat allegati/registrazione | Pulsanti `🎙️ Registra` e `📎 Allega file` accanto a Invia (chat + command bar); allegati/registrazioni inviati al RAG | py_compile + smoke |
| UX Plancia/Impostazioni | Schede dirette (Chat/Plancia/RAG/Circuiti/Miglioramenti/Sistema), layout compatti 2 colonne, no scrollbar orizzontale, Live Activity spostata nel log | `test_plancia_tabs.py` verde, py_compile |

---

*Documento aggiornato il 2026-12-05: il grafico legge ciclo e
conteggio meccanismi dai documenti, quindi basta premere 🔄 Rigenera nella
Plancia (oppure `.venv/bin/python tools/gen_grafici.py`). I valori del radar
restano giudizi espliciti in `tools/gen_grafici.py`.*

---

## F. Novità Dic 2026 — Fasi A/C/D/H e misure (implementazioni recenti)

> Contesto del ciclo corrente: la Fase C (planner unico + tool contract) si era
> chiusa con `f1b7b95`; da lì le leve adiacenti sono state portate avanti con
> slice offline (TDD red → green → commit → push), ciascuna con test dedicati.

| Leva | Area | Commit | Stato |
|---|---|---|---|
| A5 | Worker: registry plugin iniettabile, matching keyword, union tool core/plugin, prompt persistente, allow-list per-task | `baf5978` | ✅ offline (`tests/test_worker_plugins.py`); task live con plugin 🔒 |
| C1–C4 | Planner unico + tool contract + recovery + checklist nel loop ReAct | `f1b7b95` | ✅ offline (20 test) |
| H8 | GUI Hardware & Modelli: tier / live class / teacher capability / teacher models | `062500d` | ✅ offline (`tests/test_hardware_panel.py`) |
| H5 | Corpus feedback: split train/eval + `marker_leakage` (no leakage) | `cab5066` | ✅ offline (`tests/test_feedback_corpus.py`) |
| D1 | Eval per-slot **e per-plugin**: `by_plugin`, `plugin_of`, markdown | `637e32b` | ✅ offline (`tests/test_eval_by_slot.py`) |
| NPU | Rilevamento NPU + pannello (solo se presente) + summary | `22922eb` | ✅ offline (`tests/test_hardware_npu.py`) |
| Bench | Coverage `bench_worker` (liveness/recorder/totals/compare) + fix `call_wrap` (`options_override`) | `4d8cba7` | ✅ offline; numeri live B6 🔒 |
| H7 | Matrice decisionale hardware live/teacher | `1fbfcea` | ✅ offline (`tests/test_hardware_decision.py`) |
| UX | Font impostazioni leggibili (12px) | `2e7a363` | ✅ offline (`tests/test_settings_text_readability.py`) |

> Leva live 🔒 rimanenti: C5 (A/B planner), B4–B5 (A/B Worker P0), H4–H6
> (distillazione teacher), D2–D4 (Middle → Senior), B6 (report BENCH solo con
> numeri accettati): servono modelli Ollama e gate termico (2400 RPM, ≤60 °C).

---

## ✅ Stato finale verificato — Cycle 85n (2026-11-19)

- **Suite pytest completa**: `888 passed, 1 xfailed, 1055 subtests passed, 0
  failed, 0 warning, EXIT=0` (1031 s) — run finale **pulita** (nessun segfault,
  nessun fallito, nessun warning).
- **pyflakes**: 0 warning su CORE/GUI/tools/scripts/SAFETY/INTENT/tests
  (baseline 474 → 0).
- **Regola Zero Warning**: raggiunta (errori + warning = 0).
- **Grafico miglioramenti**: rigenerato deterministico (`tools/gen_grafici.py`).

Prossimi gradini verso Middle Senior (todo.md): Fase D-16, SLOT-3/4/5, P2-4,
Fase C/E/G/H, P3-8 — tutti richiedono run LLM (ventole al max, ≤60 °C) o GPU
notturna.

---

## 🩺 Analisi 2026-12-10 — Chiarimenti troppo aggressivi + larghezza GUI

**Richiesta:** quando si avvia un task, le domande di chiarimento non dovrebbero
partire perché ci sono keyword; dovrebbero partire **quando la richiesta è
troppo poco chiara per l'LLM**. La domanda “quale architettura/framework vuoi
usare?” / “come si dovrebbe procedere?” è considerata sbagliata. Inoltre
alcune schermate, in particolare **Plancia di comando**, usano troppo spazio in
larghezza; si valutano anche **screenshot / schermate simili**.

### 1. Chiarimenti: verifica reale del flusso

**Componenti letti e verificati offline:** `CORE.clarifier.detect_ambiguity`,
`clarify_loop`, `clarify`, `format_questions`, `parse_answer`, `_is_real_answer`,
`CORE.worker.Worker.execute`, `_make_clarify_ask_fn`, `GUI.center_area`
polling, `GUI.clarification_dialog`, `GUI.clarification_dialog` test,
`CORE.skill_executor`; test `tests/test_clarifier.py`,
`tests/test_clarifier_gui_bridge.py`, `tests/test_refs_injection.py`,
`tests/test_worker_planner_loop.py`; eval `evals/cases.json`.

**Cosa fa oggi**
- `detect_ambiguity()` usa **regex deterministiche** su `title` + `description`.
  Scatta su parole/keyword, **non** su un test reale `is_too_unclear_for_llm`,
  `can_infer_from_repo`, `safe_default`, `user_decision_required`.
- `Worker.execute()` chiama il clarifier **prima** di qualunque reasoning LLM
  e prima della scelta direct/fast-lane/ReAct. Non verifica prima se l'LLM può
  leggere i file, inferire framework/DB/stile corrente, applicare una minima
  modifica o scegliere un default sicuro.
- Esempio `Q1` reale: `Quale architettura/framework vuoi usare?`; opzioni
  `Mantieni l'attuale`, `MVC`, `Microservizi`, `Monolite modulare`, `Altro`.
  È troppo ampia e fa sembrare obbligatorio un how-to-proceed quando il task
  potrebbe procedere con `Mantieni l'attuale`.
- Pattern rumore verificati con probe offscreen/testo:
  - `Fix bug in CORE/worker.py` → chiede **modello di concorrenza** perché
    matcha `worker`, anche senza problemi concurrency.
  - `Scrivi test per clarifier` → chiede **runner/marker di test**, anche se
    pytest di default sarebbe una scelta sicura.
  - `Crea servizio di log` → chiede **formato API** perché matcha `servizio`.
  - `Modifica config file` → chiede **formato config**, invece di leggere
    il file esistente.
  - `Crea una app per gestire i task` → può non chiedere nulla, pur essendo
    il target GUI/framework da inferire o chiarire.
- Eval reali attuali che chiedono clarimento:
  - `eval-refactor-01` `Estrai metodo da funzione lunga` → Q1 perché matcha
    `refactor`, anche se “mantieni attuale” può procedere.
  - `eval-arch-01` `Refactorizza... pattern CLASS... stato condiviso` → Q1
    perché matcha `refactor`, non perché serve un framework esterno.
  - `eval-clarify-01` `Crea un'interfaccia grafica per gestire i task` →
    `Qgui Quale toolkit GUI/window manager vuoi usare?`; questo è il caso
    realmente ambiguo tra PyQt6/PySide6/tkinter.
- **Falso trigger vs chiarimento vero:** in eval, `eval-clarify-01` è l'unico
  caso chiaramente “servono chiarimenti”; `eval-refactor-01`, `eval-arch-01`,
  `eval-gui-*`, `eval-minimal-*`, `eval-memory-*`, `eval-api-*` non richiedono
  obbligatoriamente una scelta utente.
- **Wording:** `Ho bisogno di chiarire alcuni punti prima di iniziare` +
  `Rispondi con i numeri...` presume sempre blocco. Meglio:
  `Non posso scegliere da solo senza cambiare il risultato; quale direzione
  vuoi?` o `Cosa manca per procedere in sicurezza?`; `Q1` va riformulata
  con punto concreto (`Framework GUI: non specificato; quale vuoi?`) e con
  opzione `Lascia scegliere al LLM con default sicuro` / `Mantieni l'attuale`.
- **Fail-open:** se non arriva risposta, `clarify_loop` procede **senza
  enrichment**; `answer == ""` non è `cancelled`. `_cli` cattura
  `KeyboardInterrupt/EOFError` e restituisce `""`, quindi procede. In GUI
  `QInputDialog` cancellato scrive `ans=""`, poi `ans_path=""`, e il worker
  procede. Solo `clarify_loop` ricevendo `EOFError/KeyboardInterrupt`
  dalla `ask_fn` imposta `cancelled=True`; `GUI` non lo usa. **Cancellare**
  spesso **non ferma il task**. `clarify_loop` verifica le domande una volta,
  ma `Worker` usa le domande originali `_qs` per logging, ok.
- **GUI reale:** `GUI.center_area._poll_clarification` legge testo formattato
  scritto da `_make_clarify_ask_fn`, mostra `QInputDialog.getText` di **una
  sola riga**, richiede risposta `1,3,1`. Non usa le opzioni radio di
  `GUI.clarification_dialog.ClarificationDialog`, che **esiste** (opzioni
  numerate + `0 Altro`, campo libero, `exec_and_get_answer`, test smoke) ma
  `RAG/DOCS/IMPLEMENTED` sgnala che resta non usato. `QInputDialog` min width
  500 nella classe alternativa `ClarificationDialog`, non `QInputDialog`.
- **Policy corretta da implementare:** trasformare `detect_ambiguity` in
  **triage del chiarimento**, non scansione keyword. Stati proposti:
  `CLEAR_FOR_LLM`, `INFER_FROM_REPO`, `SAFE_DEFAULT`, `CLARIFY_USER`.
  - Chiedere **solo** se `CLARIFY_USER`.
  - Condizioni: scelte con letture molto diverse, rischio, dato obiettivo
    mancante non deducibile da repo/tool, scelta di proprietà dell'utente;
    **non** chiedere per `worker`, `test`, `api`, `db`, `refactor`, `GUI`
    isolati.
  - Se LLM può scegliere, **procedere e dichiarare la scelta**.
  - Se c'è un default sicuro e reversibile, usarlo e dichiararlo.
  - Se repo/config/file permettono di ricavare framework/db/stile, leggerli.
  - La domanda, se serve, deve essere **breve e specifica**, non menu generico.
  - `fail-open` non deve saltare chiarimenti veramente necessari; fallback
    applicabile solo dopo tentativo di scelta sicura o cancellazione esplicita.
- **Test da aggiungere:** `Fix bug in CORE/worker.py`, `Scrivi test per
  clarifier`, `Crea servizio di log`, `Modifica config file`, `eval-refactor`,
  `eval-arch`, `eval-memory`, `eval-gui`, `eval-minimal`, `eval-api` non
  chiedono; `eval-clarify` chiede. Caso `UNCLEAR_NO_REPO_DEFAULT` chiede una
  domanda specifica; caso `INFER_FROM_REPO` non chiede; caso `SAFE_DEFAULT`
  non chiede e registra scelta; caso `USER_DECISION_REQUIRED` chiede; cancel
  cancella; risposta vuota non cancella; risposta `1`/free; `Q1` wording.
- **GUI da migliorare:** riusare `ClarificationDialog` (radio + campo libero +
  Conferma/Annulla); per domande numeriche non chiedere `1,3,1` a memoria;
  `QInputDialog` → dialog con opzioni; `Annulla` deve poter fermare, non
  procedere; `cancelled` propagare al worker; empty vs cancelled distinti.
- **Modalità** proposta: `clarify=off|safe|always`; default `safe`
  (chiedi solo `CLARIFY_USER`); `always` per task ambigui; `off` esplicito
  solo se l'utente vuole che l'LLM proceda con scelte. Fail-open documentato
  ma non usato per mascherare clarification missing.

### 2. Larghezza GUI — Plancia di comando e schermate simili

**Nota verifica:** non posso leggere immagini/screenshot in questo modello
(`read` PNG → `Cannot read image... model does not support image input`). Le
misure seguenti sono **Qt offscreen reali**, non occhi su screenshot.

**Componenti letti:** `GUI.panels.build_plancia_categories`, `PLANCIA_CATEGORIES`,
`GUI.plancia_card.PlanciaCard`, `GUI.center_area`, `GUI.control_center`,
`GUI.cc_zoom._apply_zoom`, `GUI.file_tree_drawer`, `GUI.test_suite_panel`,
`GUI.credits_overlay`, `GUI.clarification_dialog`, test `test_plancia_tabs`,
`test_docs_consistency`, `test_usability_hardcore`, `test_keys`,
`test_user_workflow`, `GUI/todo.md`, docs `MIGLIORAMENTI` / `IMPLEMENTED`.

**Plancia di comando oggi**
- `GUI.panels` crea `QTabWidget`, `QGridLayout`, **2 colonne per
  sottocategoria**, `grid.addWidget(row, i // 2, i % 2)`, `PlanciaCard(row=True)`.
- `PlanciaCard`: `setMinimumWidth(120)`, `QSizePolicy.Expanding`, no
  `setMaximumWidth`, no `max-width`, no `setMinimumWidth(0)`, no elision;
  `title_lbl` e `sub_lbl` hanno `setWordWrap(not row)`. Con `row=True`, titolo
  e sottotitolo **non vanno a capo**, ma possono accorciarsi; tooltip full text
  c'è. Badge `_make_badge` no max width oltre `QSizePolicy.Maximum`.
- `GUI.panels` `QScrollArea` **fuori** (in `CenterArea`): `widgetResizable=True`,
  verticale `ScrollBarAsNeeded`, **horizontal `ScrollBarAlwaysOff`**.
  Contenuto con `sizeHint` > larghezza disponibile può restare tagliato, non
  scrollare orizzontalmente. `MIGLIORAMENTI` dice “no scrollbar orizzontale”,
  ma va verificato se significa davvero contenuto non tagliato.
- `ControlCenter`: `setMinimumSize(1100, 700)`, `resize(1450,900)`;
  `drawer minimumWidth=300`; `drawer` anche `maximumWidth=500`
  in `FileTreeDrawer`, poi `ControlCenter` `setMinimumWidth(300)` rimette
  min 300 ma max resta 500. Left pane può consumare 300+ a min width.
- `CenterArea`: `search_category minimumWidth=190`, `global_search` expanding,
  margins `16`, spacing `8`; pagina `Chat` + `Plancia`; sezioni `QGridLayout`.
- `ClarificationDialog`: `setMinimumWidth(500)`, no max, opzioni non scrollate;
  `QInputDialog` alternativo può avere larghezza dialog auto/500.
- `CreditsOverlay`: `QGridLayout` 2 colonne; `TestSuitePanel`: `QGridLayout`
  2 per riga + `QCheckBox`; `FileTreeDrawer` min 300 max 500; `GUI/cc_zoom`
  `drawer.setMinimumWidth(max(260, int(300 * factor)))`.
- Condizioni **layout troppo largo**: fixed 2 columns indipendentemente dalla
  larghezza; card/celle expanding senza max reading width; label in row senza
  wrap/elide; badge+testo+sottotitolo insieme; `setMinimumWidth` alti;
  `ScrollBarAlwaysOff`; window `setMinimumSize(1100)`; `setMinimumWidth(420)`
  in `GUI.actors_panel`; `GUI.file_editor_widget` min width; `panel_kit`
  min width; `QSizePolicy.Expanding`. Zoom scala font e size hint senza
  risporre sempre con layout.

**Misure Qt offscreen reali (window height 900, plancia tab `plancia_tabs`)**
- Finestra `window sizeHint=1256x890`, `minimumWidth=1100`, `maximumWidth`
  libero; finestra iniziale `1450x900`; splitter `sizeHint=922`, sinistra
  `file_tree_drawer min=300`, `max=500`; `plancia_tabs.sizeHint.width=1158`.
- Finestra `width=1100`: `plancia_tabs.width=967`, `sizeHint=1158`,
  left `300`; `width=1200`: `plancia_tabs.width=896`, `sizeHint=1158`,
  left `300` (dopo resize senza resettare splitter salvato; verificare con
  splitter default `[350,700]`); `width=1450`: `plancia_tabs.width=1104`,
  `sizeHint=1158`, left `300`; `width=1600`: `plancia_tabs.width=1223`,
  left `331`, `sizeHint=1158`; `width=1920`: `plancia_tabs.width=1476`,
  left `398`, `sizeHint=1158`.
- A `window=1100`, serve `plancia_tabs ~1158`, dato ~967. A `window=1450`,
  dato ~1104. Non è prova di pixel tagliati senza screenshot, ma `sizeHint`
  supera larghezza allocata.
- **Zoom** misurato (`_apply_zoom`, `plancia_tabs.sizeHint`, drawer min/max,
  window min; max window non settato qui):
  - zoom `100`: drawer min 300 max 500; plancia hint `1158`; window min 1100.
  - zoom `150`: drawer min 450 max 500; plancia hint `1659`; window min 1100.
  - zoom `170`: drawer min **510** max **500**; plancia hint `1762`;
    window min 1100.
  - zoom `200`: drawer min **600** max **500**; plancia hint `2016`;
    window min 1100.
- **Bug concreto:** a zoom `170%`, `drawer.setMinimumWidth(510)` mentre
  `drawer.setMaximumWidth(500)`; a `200%`, min `600` max `500`.
  **minimumWidth > maximumWidth**. Qt può essere in coerenza tra min/max,
  larghezza effettiva e contenuto tagliato; almeno la richiesta di layout è
  impossibile. `ControlCenter.setMinimumSize(1100)` non scala con zoom/font;
  `plancia_tabs` size hint scala verso ~2016 a zoom 200%; `ScrollBarAlwaysOff`
  non risolve.
- Conteggi/cardi più insidiosi: `Sicurezza & anti-manomissione` titolo 32;
  sottotitolo 60; `Sicurezza & Integrità`; `Ventole` sottotitolo 111;
  `Registro del debito` sottotitolo 115; `Clean & Architecture Code` titolo
  27; `Modelli → Attori`, `Code Task`, `Test Suite`, `Audit Progetto`,
  `Backup Code — Git Logs`, `Log — Diario di Bordo`, `Hardware & Modelli`.
- `GUI/todo.md` ha già `Minimi verticali Plancia` (altezza); `MIGLIORAMENTI`
  ha `UX Plancia` no horizontal scrollbar; `IMPLEMENTED Cycle24` responsive
  cards; nessun finding scritto fino adesso per **responsive columns /
  max-width / zoom min-max / horizontal always off**.

### Miglioramenti da implementare (non ancora fatti)

**Chiarimenti**
1. Sostituire keyword match con `clarification_triage`; solo `CLARIFY_USER`.
2. Inferire framework/architettura/DB da repo/config/package/file; `Mantieni
   l'attuale` richiede verifica repo, non domanda automatica.
3. Scegliere default sicuro e reversibile; dichiarare scelta in una riga.
4. Ridurre `Q1` in domanda concreta; rimuovere opzione `MVC/Microservizi` se
   non richiesta; includere `Lascia scegliere al LLM con default sicuro`.
5. Wording `Cosa manca per procedere in sicurezza?`, non `Quale
   architettura/framework vuoi usare?` per ogni `refactor`.
6. `Cancel` / `Annulla` ferma task; `cancelled` propagato; `empty` distinto.
7. Riusare `GUI.clarification_dialog.ClarificationDialog`; dialog numerico;
   radio + campo libero; non `QInputDialog` testo `1,3,1`.
8. `clarify=off|safe|always`; default `safe`, no ask unless `CLARIFY_USER`.

**Plancia / schermate**
1. `QGridLayout` responsive: `columns = 1` sotto larghezza ~800-1100; `2`
   solo se ogni cella ha min/max sicuri; eventuali `3` solo su schermi larghi;
   verificare `PlanciaCard`, `TestSuitePanel`, `CreditsOverlay`.
2. `PlanciaCard(row=True)`: `title_lbl.setWordWrap(True)`, `sub_lbl.setWordWrap
   (True)` **o** elision + tooltip; `setMinimumWidth(0)`, `setMaximumWidth`
   reading width; riservare spazio per badge; non forzare `sizeHint=1158`.
3. `ScrollBarAsNeeded` solo fallback; **non** `ScrollBarAlwaysOff` se contenuto
   non sta. Cap reading width senza lasciare larghezza inutile.
4. Sidebar `FileTreeDrawer`: `minimumWidth <= maximumWidth` sempre, anche a
   zoom; `min=max(260, int(300 * factor))` va reso `min(maxW, ...)` o max
   scalato; scalare `ControlCenter.setMinimumSize` / window min con zoom.
5. `ClarificationDialog`: max width + scroll su opzioni; dialog responsive.
6. **Test offscreen** a widths 800, 1100, 1450, 1920; zoom 50/100/150/170/200;
   assert `minimumWidth <= maximumWidth`, nessun `sizeHint` > allocato senza
   scroll, nessuna cella tagliata, title/tooltip, horizontal scrollbar solo
   quando necessario, no overflow; snapshot chiaro/scuro.
7. Sweep schermate con `setFixedWidth`, `setMinimumWidth`, `setMaximumWidth`,
   `QGridLayout i%2`, `ScrollBarAlwaysOff`, `setWordWrap(False)`, expanding
   labels, badge + testo, `QDialog setMinimumWidth`, `setMinimumSize`.

**Refactoring / stabilità (2026-12-29, da completare con cautela)**
Contesto: i monoliti sono stati ridotti a micro-fette sicure, ma restano blocchi strutturali dove una estrazione frettolosa può cambiare side-effect, ordine controlli o wiring Qt. Qui sotto i miglioramenti sono ordinati per rischio crescente: prima helper puri, poi split con state esplicito, infine QA desktop.

1. `CORE/worker.py execute()` (~1050+): oggi contiene ancora preparazione stato, loop ReAct, streaming, fallback, parse/dispatch tool, retry/circuit-breaker e finalizzazione nello stesso blocco. Miglioramento: introdurre un piccolo `loop_state` (dict/dataclass) e spostare in metodi separati solo blocchi con input/output chiari (`parse/dispatch`, `handle_done`, `handle_tool_error`, `finalize`). Regola: nessun cambio a marker, scoring, thermal, MAX_STEPS, WRITE_FIRST_* o semantica del done.
2. `GUI3/control_center` split moduli: le classi GUI restano grandi e mescolano costruzione pagina, stato, callback e I/O. Miglioramento: estrarre builder pagine, handler RAG/task/file e monitor/live in moduli dedicati; lasciare `MainWindow` come wiring di segnali/slot. Gate minimo: py_compile, pyflakes, smoke offscreen; gate reale: QA manuale desktop.
3. `CORE/code_map.rebuild`: la funzione è più piccola ma ancora accoppia scan filesystem, cache, DB e prune. Miglioramento: separare `scan -> upsert -> prune -> cache store` con test caratterizzazione su file invariato, file cambiato, file rimosso, force rebuild.
4. `CORE/skill_executor.verify_runtime`: la verifica runtime decide pass/fail su stdout/stderr/exit/timeout. Miglioramento: estrarre builder errore/diagnostica e mantenere test su traceback ANSI, marker mancanti, oracle check, timeout GUI.
5. `CORE/config_model` / `CORE/security` / `CORE/task_queue`: moduli medi con logica sensibile. Miglioramento: solo micro-estrazioni dove riducono duplicazione o nesting; evitare nuovi layer astratti. Ogni leva con test mirato.
6. Test suite: la suite completa contiene test Qt/import pesanti e può crashare in ambiente headless/instabile. Miglioramento: separare run “core non-Qt” e “Qt/GUI”, aggiungere marker/target (`pytest -q tests` per batch), e tenere una lista di smoke test rapidi post-refactor.
7. Logging/error handling: molti `except Exception: pass` sono fail-open utili ma poco osservabili. Miglioramento: classificare per rischio; nei path critici (write, queue, config, model call, subprocess) loggare errore+contesto senza segreti; lasciare silenziosi solo i fallback UI/non critici.
8. GUI width/zoom: a zoom alto emergono vincoli incoerenti (`minimumWidth > maximumWidth`) e contenuto potenzialmente tagliato. Miglioramento: calcolare min/max coerenti con fattore zoom, scalare min window, usare scrollbar “as needed” solo come fallback reale.
9. 3D bridge: oggi è solo avvio esterno (Blender/FreeCAD/KiCad). Miglioramento: definire manifest JSON file-based con input/output path, stato e allowlist tool; IPC locale solo se serve davvero.
10. Documentazione viva: ogni micro-leva deve lasciare traccia verificabile (hash, file, test, rischio). Miglioramento: aggiornare `todo.md`, `docs/LLM_BOARD.md`, `RAG/DOCS/IMPLEMENTED.md`/BENCH solo con evidenza reale.

**Logging / error handling / sicurezza (giallo)**
Obiettivo: rendere i fallimenti osservabili senza rompere i flussi fail-open voluti. La priorità non è “togliere tutti i try/except”, ma distinguere cosa va ignorato (fallback UI) da cosa va tracciato (dati persi, comando sbagliato, path errato, stato coda incoerente).

1. Inventariare `try/except/pass` e `print()` in CORE/GUI/tools; classificare ogni occorrenza come critico/silenzioso/CLI.
2. Sostituire `print()` con logger dove il messaggio è diagnostico; lasciare print solo negli entrypoint CLI (`__main__`) o comandi esplicitamente interattivi.
3. Nei path critici (file write, queue, config, model call, subprocess) loggare eccezione+contesto (path/task/model/comando) senza segreti né payload sensibili.
4. Subprocess: usare argomenti lista, timeout, cwd esplicito, allowlist tool; evitare `shell=True`; audit periodico di `os.system`/`subprocess.*`.
5. File-open: validare path e tipo file prima di aprire con viewer esterni; mai aprire path non fidati fuori policy.

**Sysadmin / eval / D4 (giallo-rosso)**
Obiettivo: rendere la verticale sysadmin affidabile e misurabile, senza comandi distruttivi e senza dipendere da root reale.

1. Collegare `tools/sysadmin_route.py` al routing orchestrator come hint (fail-open, nessun lock-in hard).
2. Aggiungere fixture sandbox mancanti (permessi/utente-gruppo/disco pieno simulato, log realistici) per test riproducibili.
3. Eseguire 3 run consecutivi sysadmin >=8/10 a freddo; salvare evidence pack (log, comando, diff, verifica post-fix).
4. Escalation modello solo se misurata: 3B per diagnosi L0, modello grande per fix complessi, con gate termico.

**QA/CI (giallo)**
Obiettivo: evitare regressioni silenziose, soprattutto su GUI e suite mista Qt/non-Qt.

1. QA desktop manuale: avvio GUI3, create/run/cancel task, drag/drop, dialog info/log, pulsanti 3D, apertura file.
2. Separare test Qt da non-Qt (`pytest -m "not gui"` o batch per cartella) per evitare segfault del full run.
3. Checklist pre-push: py_compile, pyflakes, diffcheck, pytest mirato, smoke offscreen GUI.
4. Mantenere aggiornata la classificazione stabile/sperimentale/deprecato in docs.

**Verticalizzazione programmazione+matematica (rosso, misurato)**
Obiettivo: far diventare l’agente forte in programmazione e matematica con prove ripetibili, non con prompt più lunghi.

1. Programmazione: chiudere checklist con evidenza reale (debug, test, TDD, refactor, patch minimale) usando toolchain verificabile.
2. Matematica: mantenere eval simbolica+numerica e aumentare casi (derivate, integrali, limiti, algebra, identità) con verifica deterministica.
3. Corpus/refs: esempi piccoli ma verificati (no truncation), indicizzati per dominio; rispettare budget skill.
4. Eval Senior-compatible: baseline + 3 run consecutivi, casi reali, no synthetic pass; report in `RAG/DOCS/BENCH.md`.
5. Diario/git: ogni leva con hash, test, rischio in `IMPLEMENTED.md`/board/todo.

**Roadmap opzionale (rosso, solo dopo gate)**
Questi punti vanno aperti solo dopo gate verdi e metriche stabili.

1. Certificazioni (Cisco/MS/Apple/Mobile/Linux): skill/refs/eval per dominio, senza claim non testati.
2. Multimodale (screenshot/video): pipeline locale, redaction privacy, limiti formato/dimensione, nessun upload non richiesto.
3. Modelli grandi opzionali (es. Qwen4-35B): prova a freddo, 1 caso, misura temp/tempo/pass; mai default.
4. Preferenze persistenti: verifica live end-to-end (scrittura, persistenza, riavvio, iniezione prompt) con evidenza.

### Priorità
1. `clarification_triage` + test anti-falsi-positivi + wording `CLARIFY_USER`.
2. Riusare `ClarificationDialog`, cancel, empty/cancelled.
3. Plancia `responsive columns + word-wrap/elide`, test offscreen.
4. Fix zoom `min <= max` + window responsive + `ScrollBarAsNeeded`, test.
5. Sweep `Plancia`-simili (test suite, credits, dialog, panelli) con
   regole comuni `BP_GUI` / `BP_QT6`.

---

## 🖥️ Implementato 2026-12-10 — Runtime GUI probe completa (PNG + SVG + JSON + OCR)

**Richiesta:** avere un supporto runtime completo per testare schermate in un
secondo momento, inclusa conversione screenshot bitmap in formato più leggibile,
in particolare SVG. Trovata memoria di libreria non identificata; verificato
cosa repo/sistema hanno già. **Nessun nuovo pacchetto pip richiesto.**

**Nuovo tool:** `tools/gui_runtime_probe.py`. Zero LLM, offline per scenari
integrati, non modifica repo. **Nuovi test:** `tests/test_gui_runtime_probe.py`.

### Uso

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python tools/gui_runtime_probe.py \
  --component plancia \
  --widths 800,1100,1450,1920 --height 900 \
  --zooms 100,150,170,200 \
  --out /tmp/opencode/gui-runtime --ocr --json
```

Scenari `--component`: **`simple`**, **`plancia`**, **`control-center`**,
**`clarification`**. `--ocr` usa `tesseract` se installato. `--json` stampa
metriche; `--widths`, `--height`, `--zooms`. Zoom `_apply_zoom` verificato su
`plancia` / `control-center`. Clarification ha solo width/height. `simple` probe
ha widget `QLabel` + `QPushButton`. Per test runtime esterni:

```python
import tools.gui_runtime_probe as grp

result = grp.capture_state(
    root, "/tmp/opencode/gui-runtime", name="mia_schermata",
    width=1450, height=900, zoom=None, max_depth=30, ocr=True,
)
```

Scenari CLI usano `_app()` **QApplication offscreen Fusion**, `root.show()`,
`app.processEvents()`, `QWidget.grab()`, `app.processEvents`. Output nomi unici
per width/height/zoom; non sovrascrive stati di width diversi.

### Output per stato `<name>`

- `<name>.png` — screenshot bitmap reale PNG.
- `<name>.layout.svg` — **SVG vettoriale nativo ricostruito da Qt**:
  rettangoli widget + titoli, geometrie `rect`, `sizeHint`, `min/max`,
  `layout`, scrollbars, wordWrap, testo, type/objectName, enabled/visible;
  geometrie mappate al root. `QGridLayout` row/column/stretch. Non è screenshot
  bitmap; serve lettura LLM anche senza visione pixel. Bitmap embedded `.svg`
  separato.
- `<name>.svg` — SVG contenitore con **PNG embedded base64** (`href data`),
  renderizzabile; **non** conversione bitmap→SVG vettoriale.
- `<name>.json` — `widgets`, `window_metrics`, `checks`, `artifacts`,
  `requested`, `actual`, `component`, `widget_count`. Checks:
  `minimumWidth_lte_maximumWidth`, `minimumHeight_lte_maximumHeight`,
  `minimum_violations`, `size_hint_overflows`, `size_hint_overflow_count`.
- `<name>.ocr.txt` — testo OCR opzionale `tesseract <png> stdout`, UTF-8;
  `ocr_available` / `artifacts.ocr` se richiesto.

### Verifica eseguita

- `tests/test_gui_runtime_probe.py`: **10 passed**. Copre PNG firma, SVG XML,
  escape testo, embedded PNG, JSON metriche, `simple`, `plancia`, `clarification`,
  `control-center`, zoom, nomi output, OCR mock + OCR reale precedentemente,
  CLI.
- Regressioni `tests/test_plancia_tabs`, `tests/test_circuit_svg`,
  `tests/test_docs_consistency`, `tests/test_gui_runtime_probe`:
  **29 passed**.
- `.venv/bin/python -m py_compile`, **pyflakes 0**, `git diff --check`.
- Qt offscreen reali `simple`, `plancia`, `clarification`, `control-center`;
  SVG `.layout.svg` e `.svg` renderizzati con **Inkscape**; OCR reale
  **tesseract**: `simple` legge `Esempio GUI`, `Conferma`. Questo modello non
  legge pixel immagine; usare `.layout.svg` / `.json` / `.ocr.txt`.
- **Plancia** `plancia_tabs`, `PlanciaCard`, `QGridLayout`, `QScrollArea`
  verificati. Width `800/1100/1450/1920`, height `900`:
  `800` `size_hint_overflow_count=8`, `1100` `8`, `1450` `0`, `1920` `0`;
  `minimum_violations=[]`. A `1450` `sizeHint` width ~1154 ma allocato ~1104,
  non prova automatica di taglio; con `ScrollBarAlwaysOff` serve rendered check.
- **Zoom 170% ControlCenter** verificato: `file_tree_drawer` `kind=width`
  `minimum=510`, `maximum=500`; **minimumWidth > maximumWidth**. `checks` lo
  espone. Root `minimumWidth_lte_maximumWidth` non basta: scansione tutti i
  widget.

### Limiti verificati

- **Bitmap→SVG automatica non inclusa.** Tentativo `Inkscape object-trace` con
  argomenti `4,true,false,true,5,10,3`, `select-all`, export: produce path ma
  non testo leggibile verificabile OCR; output può conservare `<image>` originale;
  serve rimozione manuale `<image>`, OCR separata o vectorizer dedicato
  (`vtracer` / `potrace` non presenti verificati). **SVG embedded** non vettoriale;
  `.layout.svg` è la conversione utile verificata. No claim conversione
  bitmap→SVG testo-preserving.
- Sistema ha **Inkscape 1.4.3**, **ImageMagick**, **tesseract 5.5.0**,
  `libpotrace0`, **no `potrace` binary verificato**, no `vtracer` verificato.
  Inkscape `object-trace` presente ma insufficiente per testo. Nessun renderer
  interno aggiunto. Inkscape `object-trace` syntax verificata `ACTION:ARG`, non
  `ACTION(ARG)`.
- `size_hint_overflows` e `size_hint_overflow_count` sono **heuristica**, non
  prova screenshot tagliato; servono test width + scrollbar + rendered pixels.
  `ScrollBarAsNeeded` fallback; `ScrollBarAlwaysOff` no scroll senza prova no
  overflow. Screenshot non implica screenshot input per modello.
- Nessuna modifica layout `GUI.panels`, `GUI.plancia_card`, `GUI.cc_zoom` in
  questo incremento; solo runtime testing. Finding Plancia / clarifier restano
  **proposte/da implementare** nella sezione precedente. No full suite claim.
- Full runtime per test futuri: `QT_QPA_PLATFORM=offscreen`, output `/tmp`,
  screenshot + layout SVG + OCR + JSON + test offscreen; no need LLM vision.
  Cattura tema chiaro/scuro si può aggiungere chiamando `QApplication.palette`
  / `app.setStyleSheet` prima di `capture_state`, snapshot per width/zoom.
- **BP_GUI / BP_QT6** best practices checklists; non runtime support extra.

---

## 📊 Scheda GUI `Miglioramenti` rifatta — Reality Check SVG (2026-12-10)

**Richiesta:** aggiornare scheda software GUI `miglioramenti`, quella con grafici
SVG, con informazioni verificate; se non era buona **rifarla da zero**;
richiesto **brutal honestly** + **accattivante**. Fatto.

**Sostituzione:** vecchia `tools/gen_grafici.py` / `GUI/improvements_panel.py`
non più Cycle 70→147 `A–G`, `CHART_A/B/C`, radar voti, Cycle 75/85, claim
`0 warning`, `tutti corretti`, `Middle Senior sì`, `GOAL`, conteggi test
storici come prova corrente. Nuova **Reality Check** deterministica zero LLM.

**Scheda `GUI.improvements_panel.ImprovementsPanel`:** header
`Miglioramenti · Reality Check`; strip verdetto **D2 0/3 · Middle non
raggiunto · Senior no · full suite known failures · richiede 3 consecutive
≥6/11 stesso profile**; renderer `SvgChartWidget`; no `setFixedSize`; no
`ScrollBarAlwaysOff`; `ScrollBarAsNeeded`; `widgetResizable`; aspect ratio;
`sizeHint`; `minimumWidth=0`; `maximumWidth`; `minimumWidth <= maximumWidth`;
responsive width; `QScrollArea`; scroll verticale invece di contenuto tagliato;
`back_btn`; `🔄 Rigenera`; output/error; `_refresh_params`; `_regenerate`.
**Regen** esegue `tools/gen_grafici.py`; output `RAG/DOCS/grafici/miglioramenti.svg`.
`MIGLIORAMENTI` top image collegata resta.

**SVG `build_svg`:** hero `byte-swarmy · Miglioramenti` `no fake Senior`;
**D2 0/3** `0/3`; `D2_REQUIRED_RUNS=3`, `D2_REQUIRED_CASES=6`,
`D2_TOTAL_CASES=11`, `≥6/11`;
`3 consecutive valid runs`, `same profile`, no `aborted`, no synthetic passed,
no evals/cases changes. `D2_CURRENT=0`, `D2_HISTORICAL_BEST=5`, historical
5/11 full `worker_coder` after `22cd34b`, **not current HEAD**; no D2
promotion; no Senior. **Middle/D2 target** `D2/D4/D3/Senior/Middle-Senior`
non alzati senza misure live.

**Metriche repo-derived:** `mechanism_count` documentati non verificati
runtime; `skill_count` incluse `BP_*`; `tool_count`; `auto_skill_count`;
`auto_tool_count`; `label_count`; `cloud_provider_count`;
`missing_docstring_count=0`; `latest_cycle` historical `Cycle147`; actual
counts regenerated. **Metriche misurate sessione:** `TARGETED_PASSED=84`
(`84 passed` test combinati); `GUI_PROBE_PASSED=10`; rerun targeted `41 passed`;
regression suite `84 passed`; `py_compile`; `pyflakes`; `git diff --check`;
Inkscape render no warning; Qt offscreen widths `800`, `1100`, `1450`, `1920`
no horizontal overflow + aspect ratio; no rendered-pixel screenshot input.

**Full baseline verificata ma non current:** `FULL_BASELINE` commit `118603b`,
`1474 passed`, `6 failed`, `5 errors`, `3 skipped`, `1 xfailed`, `1060
subtests`; `FULL_BASELINE passed` + failed/error; full suite known failures
`test_attest_rpm`, `test_cycle47_furbate`, `test_cycle57_test_generation`,
`test_keys`, `test_user_workflow`, `test_validate_refs`, `test_gui_templates`,
`test_labels_delete_sort`, `Qt qapp`, `QComboBox`, timestamp/freshness,
eventuali regressioni. **No full after `ba24ceb`.** No full after runtime
probe. No full current for GUI redo. No full test suite claim. No full screenshot
claim. **No test ⇒ no claim; no screenshot ⇒ no pixel claim.**

**Miglioramenti reali non equivalenti a Middle:** `WRITE_FIRST`, `write_file`,
`patch_code`, `add_docstring`, `_write_first_hint`, `_task_write_action`,
`_source_excerpt`, `_project_file_excerpt`, `_task_verify_marker`, `_pivot_hint`,
real source, `verify_file_contains`, `_WRITE_OK_TOOLS`, `patch-aware`,
`ba24ceb` `80 + 17`, `Circuit breaker`, `single retry`, `change_approach`,
`fallback_done`, `circuit_breaker_blocked_retry`, `circuit_breaker_stop`,
`_breaker_outcome`, `22cd34b`, `80f0ecb2`, `run_eval`, `eval_by_slot`,
`worker_coder`, temperature `60`, `84` stop context not changed, no run_eval
fan claims, `BP_*`, `SKILLS`, `skill-compressor`, `skill_budget=0 over`,
`runtime probe`, `gui_runtime_probe`. No runtime JS/PHP/CMS/Django/mobile;
BP checklists only. No clarifier trigger improvement; no responsive Plancia
GUI patch; no GUI.cc_zoom fix; no bitmap→SVG testo-preserving. Those are
roadmap findings in preceding section.

**Roadmap:** `clarification_triage`, `CLEAR_FOR_LLM`, `INFER_FROM_REPO`,
`SAFE_DEFAULT`, `USER_DECISION_REQUIRED`, short `CLARIFY_USER`, no keyword-only,
no `Q1`, `Qgui`, `QInputDialog`, raw `1,3,1`; use `ClarificationDialog`;
cancel; empty vs cancelled; responsive Plancia `columns`, `QGridLayout`,
`PlanciaCard`, `title`, `subtitle`, `badge`, `word-wrap/elide`, `QSizePolicy`,
`setMinimumWidth`, `setMaximumWidth`, `setMinimumSize`, `_apply_zoom`, `factor`,
`FileTreeDrawer`, `ClarificationDialog`, `ControlCenter`, `TestSuite`, `Credits`;
tests `tests/test_gen_grafici_charts`, `tests/test_improvements_panel`,
`tests/test_gui_runtime_probe`, `tests/test_plancia_tabs`, `tests/test_keys`,
`tests/test_user_workflow`, `tests/test_docs_consistency`, Qt `qapp`, Inkscape.

### 🕸️ Radar capacità completo + grafico a ragno (2026-12-10)

Ripristinato `radar_section`; `_render_spider`. **Scoring `0..4` esplicito**:
`0 assente`, `1 checklist/backlog`, `2 scaffold/parziale`, `3 testato minimale`,
`4 runtime verificato`; `oggi`, `goal`, `senior`, `goal middle senior`,
`target senior`. No claim D2/Senior; per voci nuove `oggi=1`, `goal=3`,
`senior=4`, salvo mobile/core indicati; **documentato non verificato runtime**.
**Gruppi renderizzati:** `CORE_RADAR_AXES` originale 9 assi + `CMS_NAMES` +
`JS_FRAMEWORKS` + `JS_DESKTOP` + `DJANGO_COMPONENTS` + `MOBILE_PLATFORMS` +
`LANGUAGES`; output test verifica nessun nome mancante.

**CMS `CMS_NAMES` (16, verificati nel backlog `todo.md`, non implementati):**
WordPress, Drupal, Joomla, TYPO3, Magento, PrestaShop, Shopware, Laravel,
Filament, Livewire, Inertia, Symfony, Slim, Statamic, Craft, October.
`BP_CMS` + `BP_PHP` checklist; `BP_WORDPRESS`, `BP_DRUPAL`, `BP_JOOMLA`,
`BP_LARAVEL`, `BP_SYMFONY`, `BP_CMS_ADMIN` **proposed**; no plugin; no theme;
no scaffold; no runtime; scelta UN CMS/framework per task. CMS/PHP admin GUI +
security + content model + migration + backup + upgrade restano da verificare.

**JavaScript `JS_FRAMEWORKS` (15) + `JS_DESKTOP` (3):** JavaScript, TypeScript,
Node/browser; React, Next.js, Remix/React Router, TanStack, Vue, Nuxt, Svelte,
SvelteKit, Solid, Astro, Angular, Lit, Preact, Qwik; vanilla + TS; Electron,
Tauri, NW.js; `BP_JS_WEB`, `BP_JS_DESKTOP` checklist; `BP_JS`, `BP_WEB`,
`BP_REACT`, `BP_NEXT`, `BP_VUE`, `BP_SVELTE`, `BP_ANGULAR`, `BP_ASTRO`,
`BP_NODE`, `BP_ELECTRON`, `BP_TAURI`, `BP_DESKTOP` proposed; no scaffold;
no `package.json` runtime generated; no mixing; `npm/pnpm/yarn/bun` backlog.
**JS desktop:** contextIsolation, sandbox, preload, contextBridge, IPC,
packaging Win/Mac/Linux, signing, auto-update, offline restano non verificati.

**Django `DJANGO_COMPONENTS` (14):** Django, ORM, Admin, DRF, Forms, Templates,
HTMX, Hotwire Turbo, Stimulus, Django components, Tailwind, Bootstrap, Vite,
esbuild; `BP_DJANGO` checklist; `BP_DRF`, `BP_DJANGO_ADMIN`,
`BP_DJANGO_TEMPLATES`, `BP_DJANGO_FORMS`, `BP_DJANGO_API`, `BP_MOBILE`,
`BP_WEB`, `BP_CODE` proposed/reused; no runtime Django; Django Admin + web +
mobile + desktop = API backend + separate shell, no confusion; **Django Channels,
Celery/RQ, OpenAPI/drf-spectacular, Django GUI** restano backlog.

**Mobile `MOBILE_PLATFORMS` (11):** Android, iOS, Kotlin + Jetpack Compose,
Swift + SwiftUI, React Native, Flutter, Dart, Capacitor, Ionic, Tauri Mobile,
PWA; `BP_ANDROID_IOS` + `mobile-scaffold`; SwiftUI + Kotlin Compose templates +
gate strutturale; **build SDK NON verificata**; no React Native/Flutter/Capacitor/
Ionic/Tauri/PWA runtime; `BP_FLUTTER`, `BP_MOBILE`, `BP_ACCESSIBILITY`, etc
proposed. Flutter/Dart = backend API possible, not Flutter app runtime.

**Linguaggi `LANGUAGES` (10):** Python, JavaScript, TypeScript, PHP, SQL,
Kotlin, Swift, Dart, HTML, CSS. Core `Python` runtime + tests; Qt6/PyQt6;
PHP/CMS checklist; SQL `sql-writer` checklist no full DB claim; Kotlin/Swift
scaffold no SDK; Dart backend API only; HTML/CSS web GUI checklist; `BP_CODE`
proposed. Linguaggi/framework verificati nel backlog ma **non** lista infinita;
scelta esplicita UN framework per nuova task.

**Skill reali `BP_*` create:** `BP_JS_WEB`, `BP_JS_DESKTOP`, `BP_PHP`,
`BP_CMS`, `BP_DJANGO`, `BP_GUI`, `BP_QT6`, `BP_ANDROID_IOS`, `BP_RETI`,
`BP_SICUREZZA`; skill conteggio repo aggiornata. **No full supporto.**

**Checklist rapida (ordine consigliato)**
| Priorità | Azione | Gate minimo | Evidenza |
|---|---|---|---|
| 🟢 | Doc/policy/changelog piccoli | `git diff --check` | commit + file |
| 🟡 | Micro-refactor 1 funzione | py_compile + pyflakes + pytest mirato | hash + N passed |
| 🟡 | Fix GUI3 | smoke offscreen + QA desktop | log + screenshot/note |
| 🟠 | Split worker.execute per blocchi | test `test_worker_*.py` subset/completi | nessuna regressione semantica |
| 🔴 | Eval/D4/benchmark | 3 run a freddo, no synthetic | report BENCH + log |
| 🔴 | Modelli/certificazioni/multimodale | misura termica/tempo/pass | evidence pack |
