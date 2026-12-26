# 📊 BENCH REPORT — BYTE-SWARMY

Regola: **ogni report/misura va documentato qui** (o in `IMPLEMENTED.md`
per i cicli). I JSON grezzi restano in `state/benchmarks/` (gitignored,
runtime); qui vanno le tabelle, il metodo e la lettura onesta.

Comando: `.venv/bin/python tools/bench_worker.py` — confronto automatico
con `state/benchmarks/bench-baseline.json`; `--save-baseline` per fissare
una nuova baseline DOPO un'ottimizzazione.

---

## 2026-11-15 — Pre-T1 vs baseline (prima misura)

**Metodo**: worktree al commit `b9bb4e6` (codice PRIMA di T1–T22) vs
baseline attuale. Stesso hardware, stesso modello (`worker_coder` =
qwen2.5-coder:3b), stessi 2 task (bench-create, bench-patch, 10 step
l'uno). ⚠️ 1 campione per task: tempi rumorosi, il segnale forte è la
correttezza degli artifact.

| | pre-T1 | baseline (T1–T22) | delta |
|---|---|---|---|
| system prompt per step (dopo il 1°) | 2516 ch **costanti** | 668 ch | −73% |
| contesto ripetuto per step | task+stato interi | ~140 ch | −94% |
| token input totali (20 step) | ~15.300 | ~4.240 | **−72%** |
| token generati totali | ~845 | ~1.170 | +38% |
| artifact corretti | **0/2** | **2/2** | — |
| wall totale | 48,2s | 74,6s | n.c. |

**Lettura onesta**:
- pre-T1 i task FALLIVANO entrambi (prompt gonfio → il 3B gira in tondo
  su `read_file`, circuit breaker, nessun file scritto). Il wall minore
  riflette solo che NON ha fatto il lavoro.
- Con il prompt compatto gli stessi task si completano 2/2: il guadagno
  misurabile è la CORRETTEZZA, non la velocità.
- La velocità di generazione (tok/s) resta invariata come previsto.
- Il wall cresce perché i passi ora producono contenuto reale.
- Il primo step della baseline (15,7s) include il load del modello in
  Ollama; i passi successivi (1,9–5,5s) sono il costo reale per step.

---

## 2026-11-15 — Post-furbate (Cycle 47) — bench automatico dentro `verify_all`

Dopo l'implementazione delle furbate (warmup/keep_alive, sticky, audit gate,
watchdog), il bench post-furbate è girato contro la baseline del 2026-11-15
(01:12:58) e confrontato automaticamente:

| metrica | baseline | ora | delta |
|---|---|---|---|
| wall totale (s) | 74,59 | 70,53 | **−5,4%** |
| token prompt (stima) | 4240 | 4240 | +0,0% |
| token generati (stima) | 1349 | 1349 | +0,0% |
| chiamate LLM | 20 | 20 | +0,0% |
| bench-create: wall | 40,39s | 36,52s | **−9,6%** |
| bench-patch: wall | 34,2s | 34,01s | −0,6% |

Il claim: il warmup (A) ha ridotto il primo step (bench-create −9,6% ≈ load
cold 8–15s → ~0); i token usati sono IDENTICI (4240/1349), quindi niente
regressione di prompt e nessun costo aggiuntivo. Wall −5,4% totale su 2 task.

Nota: i test di compile segnalano 1 errore pre-esistente in
`tests/archiviati/TEST_GUI_SEPARATA/TEST_GUI_QT_7.py` (da commit
`3312ad4`, non toccato in questa cycle).

---

## 2026-11-15 — Post-furbate E: num_ctx A/B (8192 → 4096) — **nessun win netto (probabile noise)

Bench con `[models.worker_coder].num_ctx = 4096` vs baseline 8192 (stesso task,
stesso modello, stesso prompt version, 1 campione/task come sempre):

| metrica | 8192 (baseline) | 4096 | delta |
|---|---|---|---|
| wall totale | 74,59s | 71,06s | −4,7% |
| bench-create | 40,39s | 36,76s | −9,0% |
| bench-patch | 34,2s | 34,3s | +0,3% |

Token invariati (4240 in / 1349 out / 20 chiamate) → la KV cache ridotta NON ha
ridotto i token usati (context effettivi ~140ch ripetuti, già piccoli).

**Lettura onesta**: lieve miglioramento di wall (−4,7%) dentro il rumore del
campione singolo; stesse dimensioni di guadagno del bench post-warmup
(−5,4%). Probabile che parte di questo delta sia noise, non il num_ctx in sé.
**Conclusione**: con prompt già compatti (post T1–T22), la riduzione num_ctx
non dà un win misurabile sul 3B oggi. Valutare solo per worker_coder_big
(modello 4B, context più grande) in futuro bench separato.
Config ripristinata a `num_ctx = 8192` (non committata come cambiamento).

---

## 2026-11-15 — Furbata D: env Ollama KV cache q8_0 + flash attention

Applicazione env al servizio ollama (`systemctl set-environment
OLLAMA_KV_CACHE_TYPE=q8_0 OLLAMA_FLASH_ATTENTION=1` + `systemctl restart
ollama.service`), poi bench post-applicazione.

| metrica | baseline (01:12:58) | ora (q8_0 + FA, 01:50:32) | delta |
|---|---|---|---|
| wall totale | 74,59s | 72,72s | **−2,5%** |
| bench-create wall | 40,39s | 34,91s | **−13,6%** |
| bench-patch wall | 34,2s | 37,81s | +10,6% (rumore) |
| token prompt in | 4240 | 4166 | −1,7% |
| token generati | 1349 | 1362 | +1,0% |
| chiamate LLM | 20 | 20 | 0,0% |

Lettura: guadagno wall misurato **−2,5%** (task create −13,6%); token invariati
nell'ordine. Flash attention era già attivo via drop-in; il delta attivabile è
il KV cache `q8_0`. Applicazione persistita via manager env (runtime).

**Chiusura furbate**: A, B, C, E, F e D — **tutte completate e misurate**.

---

## 2026-11-15 — Benchmark esterno (Cycle 59)

**Obiettivo**: sapere se byte-swarmy, così com'è oggi, produce valore misurabile su task di refactoring esterni e non progettati da noi (Fase 0 del piano d'attacco senior).

**Bersaglio**: `bench_target/` — mini-repo Python di 4 file (utils, core/processor, core/validator, models/user).
**Task**: 8 specifiche di refactoring atomiche e verificabili (type hints, estrazione funzioni pure, logging, docstring, ...).

| metrica | harness (con correction loop + audit) | naked (modello nudo) | delta |
|---------|--------------------------------------|----------------------|-------|
| successo al primo colpo | 12% (1/8) | 50% (4/8) | -75% |
| successo dopo correction loop | 25% (2/8) | 50% (4/8) | -50% |
| falsi negativi gate (bloccati) | 0 | 0 | n.c. |
| errori di esecuzione | 0 | 0 | n.c. |
| wall totale (s) | 1536.67 | 113.05 | n.c. |
| wall medio/task (s) | 192.08 | 14.13 | n.c. |

**Criterio di uscita (Fase 0):** se il tempo umano netto e' negativo o nullo (supervisione >= lavoro manuale), fermarsi e semplificare prima di aggiungere feature. Se positivo anche solo del 20%, si ha qualcosa su cui costruire.

**Tempo umano netto:** campo da compilare a mano dall'utente (ore di supervisione vs ore di lavoro manuale). Non e' misurabile automaticamente dal sistema.

**Metodologia riproducibile:** i JSON grezzi sono in `state/benchmarks/` (gitignored). Eseguire con: `.venv/bin/python -m CORE.external_benchmark --run` (richiede Ollama). Test senza Ollama: `pytest tests/test_external_benchmark.py`.


--- Modello: worker_coder ---

---

## 2026-11-16 — Benchmark esterno (Cycle 59)

**Obiettivo**: sapere se byte-swarmy, così com'è oggi, produce valore misurabile su task di refactoring esterni e non progettati da noi (Fase 0 del piano d'attacco senior).

**Bersaglio**: `bench_target/` — mini-repo Python di 4 file (utils, core/processor, core/validator, models/user).
**Task**: 8 specifiche di refactoring atomiche e verificabili (type hints, estrazione funzioni pure, logging, docstring, ...).

| metrica | harness (con correction loop + audit) | naked (modello nudo) | delta |
|---------|--------------------------------------|----------------------|-------|
| successo al primo colpo | 12% (1/8) | 50% (4/8) | -75% |
| successo dopo correction loop | 25% (2/8) | 50% (4/8) | -50% |
| falsi negativi gate (bloccati) | 0 | 0 | n.c. |
| errori di esecuzione | 0 | 0 | n.c. |
| wall totale (s) | 1454.74 | 113.61 | n.c. |
| wall medio/task (s) | 181.84 | 14.2 | n.c. |

**Criterio di uscita (Fase 0):** se il tempo umano netto e' negativo o nullo (supervisione >= lavoro manuale), fermarsi e semplificare prima di aggiungere feature. Se positivo anche solo del 20%, si ha qualcosa su cui costruire.

**Tempo umano netto:** campo da compilare a mano dall'utente (ore di supervisione vs ore di lavoro manuale). Non e' misurabile automaticamente dal sistema.

**Metodologia riproducibile:** i JSON grezzi sono in `state/benchmarks/` (gitignored). Eseguire con: `.venv/bin/python -m CORE.external_benchmark --run` (richiede Ollama). Test senza Ollama: `pytest tests/test_external_benchmark.py`.


--- Modello: worker_coder_big ---

---

## 2026-11-16 — Benchmark esterno (Cycle 59)

**Obiettivo**: sapere se byte-swarmy, così com'è oggi, produce valore misurabile su task di refactoring esterni e non progettati da noi (Fase 0 del piano d'attacco senior).

**Bersaglio**: `bench_target/` — mini-repo Python di 4 file (utils, core/processor, core/validator, models/user).
**Task**: 8 specifiche di refactoring atomiche e verificabili (type hints, estrazione funzioni pure, logging, docstring, ...).

| metrica | harness (con correction loop + audit) | naked (modello nudo) | delta |
|---------|--------------------------------------|----------------------|-------|
| successo al primo colpo | None (0/0) | None (0/0) | n.c. |
| successo dopo correction loop | None (0/0) | None (0/0) | n.c. |
| falsi negativi gate (bloccati) | 0 | 0 | n.c. |
| errori di esecuzione | 0 | 0 | n.c. |
| wall totale (s) | 0 | 0 | n.c. |
| wall medio/task (s) | 0 | 0 | n.c. |

**Criterio di uscita (Fase 0):** se il tempo umano netto e' negativo o nullo (supervisione >= lavoro manuale), fermarsi e semplificare prima di aggiungere feature. Se positivo anche solo del 20%, si ha qualcosa su cui costruire.

**Tempo umano netto:** campo da compilare a mano dall'utente (ore di supervisione vs ore di lavoro manuale). Non e' misurabile automaticamente dal sistema.

**Metodologia riproducibile:** i JSON grezzi sono in `state/benchmarks/` (gitignored). Eseguire con: `.venv/bin/python -m CORE.external_benchmark --run` (richiede Ollama). Test senza Ollama: `pytest tests/test_external_benchmark.py`.

## Regola termica: mini-task stadiali (🆕 Cycle 65)

I task dei benchmark futuri si progettano a STADI brevi, non come
generazioni monolitiche — il portatile surriscalda sotto carico LLM
continuo (limite utente: 60°C, mai di più):

1. **Scheletro** — chiedere SOLO la struttura vuota (classe vuota,
   firme dei metodi, funzioni `test_*` con `pass`). Generazione breve
   (~150-250 token).
2. **Verifica host-side** tra gli stadi: `py_compile` /
   `pytest --collect-only` — gratis (zero LLM). Scova subito gli errori
   di import e di struttura, il guasto più comune su modelli 3B, senza
   pagare le generazioni successive.
3. **Definizioni/corpi** — riempire SOLO i corpi mantenendo la struttura
   verificata. Generazione breve (~300-500 token).
4. **Implementazione completa**: mai in un'unica generazione lunga;
   se serve, è l'ultimo stadio, dopo che la struttura è già verificata.

Nel runner del benchmark: un task = uno stadio, con `--cooldown 30
--thermal-limit 60` tra task (già implementato in `external_benchmark.py`,
flag `thermal_abort` su superamento). Se la temperatura sale comunque,
ridurre i task (2-3), aumentare il cooldown (60s), abbassare il limite
(55°C) o cambiare macchina.

Implementazione di riferimento della regola in codice:
`CORE/test_generator.py` (stadio scheletro → collect-check → stadio corpi).

---

## 🎯 PIANO D'AZIONE — Cycle 66 (dati attuali, pre-driver) ⏳ LIVING DOC

> **Nota d'uso**: questo piano è scritto SUI DATI ATTUALI e va AGGIORNATO
> al termine del driver delle sessioni fredde (`tools/bench_cold_sessions.py`,
> log `/tmp/opencode/bench_cold_sessions.txt`). I campi `⏳` sono i
> segnaposto da riempire. Niente feature nuove prima: measure, don't add.

### 1. Dati certi a oggi (misurati, non ipotesi)

**Baseline benchmark (Cycle 59)** — stessa macchina, stessi 8 task:

| metrica | harness (correction loop) | naked | delta |
|---------|---------------------------|-------|-------|
| successo 1° colpo | 12.5% (1/8) | 50% (4/8) | **naked vince** |
| wall medio/task | ~192s | ~14s | **13× più lento** |

→ L'harness COM'ERA era un costo puro: il correction loop scalda 3× per
arrivare a meno successi. Da qui la fast lane (single-shot, max 2 tentativi)
e la decisione "deterministico prima, LLM come riserva".

**Fisica termica (Cycle 66, limite utente 60°C DURO)**:

| condizione | misura | conseguenza operativa |
|------------|--------|----------------------|
| idle fredda | 44°C | finestra di partenza utile: 44-46°C |
| salita da freddo | 49→78°C in 107s (~0,3°C/s) | segmenti continui ≤ ~35s |
| salita da caldo | 51→75°C in 21s (~1°C/s) | NESSUN segmento riparte da caldo |
| pausa adattiva | 78→51°C in 90s | funziona, ma 51°C non basta per ripartire |

→ **Regola operativa**: ogni sessione di benchmark parte da macchina
fredda (≤45.5°C); nessun carico LLM oltre 60°C; mai due sessioni di fila
senza raffreddamento naturale. Benchmark completo in una sessione:
IMPOSSIBILE su questo hardware (2/2 aborti confermati).

**Hardware e modelli**:
- 4GB RAM → qwen2.5-coder:7b (4.7GB) NON entra; swap = morte termica
- unico candidato "LLM potente" locale: `granite4:7b-a1b-h` (MoE, ~1B
  parametri attivi, 4.2GB) → FASE 4
- fast lane: implementata, elegibilità fixata (8/8 task elegibili,
  chiave `file` autorevole), **`enabled = false` finché non validata**

### 2. Decisione presa (utente, Cycle 66)

**Opzione A: sessioni fredde** — 1 task per sessione, driver automatico
aspetta ≤45.5°C prima di ogni sessione, 60°C mai sforato. Utente: la
fast lane "è di un'utilità disarmante" → va validata a tutti i costi
termici, non aggirata alzando il cap.

### 3. Stato attuale del piano

| FASE | cosa | stato |
|------|------|-------|
| 0 | driver 8 sessioni fredde ext-01..08 in background | ✅ **CHIUSO con verdetto §8** (2/8 fatte, stop definitivo utente) |
| 1 | tabella 8 task fast lane vs naked + verdetto | ✅ **FATTO** (tabella compilata 2/8, verdetto §8: fast lane NON validata → OFF) |
| 2 | `temp_before`/`temp_after` per fase nel JSON benchmark | [x] **FATTO Cycle 66 parte 3** (in entrambi i runner, ogni sessione registra i propri picchi) |
| 3 | micro-ciclo config: `num_ctx` planner 3072→2048, toggle Timestral/SystemMonitor, `keep_alive_sec` | [ ] config-only, zero Ollama → **prossimo lavoro** |
| 4 | benchmark granite4:7b-a1b-h, regola stadiale, stesso protocollo sessioni fredde | ⛔ **BLOCCATO dallo stesso muro termico** (60°C sforato nelle fasi) — solo con cap di frequenza (sudo) o altra macchina |
| 5 | architettura 3 modelli (vedi §5) | decision deterministico-first resta la direzione; implementazione locale non validata |

### 4. Criteri di verdetto PRE-SCRITTI (l'aggiornamento sarà meccanico)

Al termine del driver si compila la tabella ⏳ e si applica la PRIMA
regola verificata (ordine = priorità):

| # | condizione (su 8 task) | verdetto `fast_lane.enabled` |
|---|------------------------|------------------------------|
| 1 | ≥40% 1° colpo E <60s/task medio | `true` → subito FASE 2 |
| 2 | ≥40% ma ≥60s/task | `true` + FASE 3 ottimizzazione (keep_alive KV cache) |
| 3 | <40% MA ≥ naked (50%) su qualche metrica | resta `false`, analisi prompt fast lane, 1 retry |
| 4 | < naked | resta `false` DEFINITIVO, fast lane archiviata (risultato onesto) |
| 5 | >2 sessioni in thermal abort | protocollo rivisto: cold start 45°C, resume-offset 16 |

Tabella da compilare ⏳ — **COMPILATA con i dati reali (verdetto §8)**:

| task | fast lane 1° colpo | wall | naked 1° colpo | wall | temp picco |
|------|--------------------|------|----------------|------|------------|
| ext-01 | NO (fallback loop, attempts=3) | 95.25s | SKIPPED (max wait 900s scaduto) | - | 79.0°C |
| ext-02 | NO (fallback loop, attempts=3) | 94.19s | NO | 21.41s | 80.0°C |
| ext-03..08 | — sessioni mai eseguite (utente: stop definitivo) — | | | | |

## 8. VERDETTO FINALE — fast lane NON validata (🆕 Cycle 66 chiusura)

**Decisione utente (16/11/2026 ~13:10): stop definitivo del benchmark
su questo hardware.** Ragioni misurate, non opinioni:

1. **Il limite 60°C è inviolabile e i picchi lo sforano sempre**:
   79-80°C durante le fasi anche con `num_thread=2` — su i7-7700HQ il
   turbo compensa (meno thread = frequenza per core più alta = stessa
   potenza, pendenza 0,27-0,29°C/s INVARIATA). L'unica leva reale è il
   cap di frequenza (sudo) o altra macchina: leve non disponibili ora.
2. **Fast lane 0/2 con fallback al correction loop** (attempts=3):
   campione insufficiente per un verdetto statistico, MA zero successi
   primo colpo — nessuna evidenza pro.
3. **Costo tempo**: ~21-23 min/sessione (dominati dalle attese di
   raffreddamento al mezzogiorno), 8 sessioni ≈ 3h+ per un campione
   minimo, con est-01 naked perso (max wait 900s).

**Esito**: `fast_lane.enabled = false` (rollback permanente finché non
cambino le condizioni: cap di frequenza, altra macchina, o giornata
fresca). Regola "measure, don't add" rispettata: l'idea
"deterministico-first" della FASE 5 resta la direzione, ma questa
implementazione locale non è validata — NON si usa in produzione.

**Cosa resta di utile** (non buttato):
- `temp_before`/`temp_after` per fase nel JSON: ogni sessione registra
  i propri picchi (strumento attivo per qualunque test futuro)
- Pausa termica adattiva + fisica documentata (0,27-0,29°C/s sotto
  load LLM su questa CPU, turbo compreso)
- `tools/bench_cold_sessions.py` + `tools/progress_reporter.py`
  riusabili per il prossimo tentativo (cap di frequenza / altra macchina)
- Dati parziali in `state/benchmarks/` (baseline harness-completo
  est-01/02 delle 11:xx + fast lane fallback est-01/02 delle 12:xx)

### 5. Architettura 3 modelli (direzione confermata dall'utente)

| ruolo utente | implementazione attuale | prossima mossa |
|--------------|------------------------|----------------|
| **1. Timestral** — controllo termico in loop | `thermal_manager` (gate reattivo + history 662KB) + `llm_tuner` (parametri ridotti da caldo) | già suono e a costo 0; ⏳ opzione: farlo campionare ANCHE durante i benchmark (ora il benchmark bypassa l'orchestrator e la sua history si ferma) |
| **2. Decision model** — divide i problemi | planner 1.5b, atomizer, risk classifier, euristica elegibilità fast lane | deterministico-FIRST: l'euristica a costo ~0 decide, l'LLM di decisione resta riserva. È già la direzione presa |
| **3. LLM potente** — implementazione | worker_coder 3b, escalation 4b | FASE 4: granite4 MoE. Se insufficiente → vertice mancante: esecutore REMOTO via API (il calore lo fa altro silicio); costo: internet/soldi — decisione utente |

### 6. Cosa NON fare (vincoli permanenti)

- Mai sopra 60°C. Nessuna eccezione, nemmeno per finire un benchmark.
- Mai generazioni LLM monolitiche: stadi brevi con verifica host-side.
- Nessuna feature nuova non misurata; `enabled = false` finché valido.
- Nessun lavoro CPU-heavy mentre il driver gira (inquinerebbe le misure).

### 7. CorrezioneCycle 66 parte 3 — cosa è cambiato prima del rilancio

Le prime 2 sessioni (ext-01, ext-02) hanno evidenziato 2 problemi:

1. **Fast lane era OFF nel driver** (rollback fatto prima del lancio →
   il driver ha ereditato `enabled=false` e ha girato il correction
   loop completo: wall 190s/117s, attempts=3). Le 2 sessioni valgono
   come baseline "harness completo" ma NON misurano la fast lane.
2. **La fisica reale è più severa del previsto**: la generazione LLM
   scalda ~1°C/s da QUALSIASI partenza (il dato 0,3°C/s includeva il
   setup). Anche da 46°C freddi, un naked di 14-21s → 65-66°C, e il
   correction loop → 78-82°C. Il limite 60°C veniva sforato DURANTE
   i task (la guardia ferma solo dopo).

**Fix prima del rilancio (opzione confermata dall'utente)**:
- `num_thread = 2` iniettato SOLO in memoria per il benchmark
  (CLI `--num-thread`, config.toml intatto): ~metà del calore,
  inferenza più lenta ma sotto i 60°C. Stessa condizione per fast
  lane e naked → confronto equo.
- `fast_lane.enabled = true` (per la validazione).
- `temp_before`/`temp_after` per fase nel JSON (verifica empirica del
  fix: se una sessione supera 60°C, si vede subito e si abbassa a 1).
- Le prime 2 sessioni restano nei JSON come baseline harness-completo.

---

## Robustezza #8 — pytest-xdist (verdetto: NO-GO per la suite completa, 2026-11-18)

- **Baseline (non-Qt subset, 78 test)**: -n1 1.5s · -n2 1.4s · -n4 1.4s
  (speedup ~0: i test sono troppo veloci per beneficiare del parallelismo).
- **Instabilità**: `TestClarificationDialogSmoke::test_dialog_creation` (Qt
  QApplication per worker) crasha sotto xdist (worker crash) con -n2/-n4.
  Confermato in 3 run consecutivi.
- **Verdetto: NO-GO** per la suite completa (fail-open onesto, come da
  criterio). Il parallelismo non porta beneficio misurabile e instabilizza
  i test Qt. Mantenere `pytest` seriale per la suite intera.
- **Uso ammesso**: sottoinsieme puramente non-Qt (es. i nuovi test
  deterministici) con `-n 2/4` per feedback rapido in sviluppo, mai in CI
  sulla suite completa.

---

## Fedeltà API (E2) — Cycle 97, verdetto deterministico (2026-11-22)

| Metrica | Valore |
|---|---:|
| Librerie fuori cheat sheet | `json`, `csv` (2) |
| Simboli usati negli eval case | 7 (`dumps`, `loads`, `JSONEncoder`, `reader`, `DictWriter`, `QUOTE_MINIMAL`, `excel`) |
| Simboli verificati con `api_lookup(strict=True)` | 7/7 |
| **Simboli indefiniti** | **0** |
| Ref generati e validati | 2 (`GUI/refs/json_api.md`, `GUI/refs/csv_api.md`) |
| Firme confrontate via `inspect.signature` | 22 (8 + 14), 0 discrepanze |
| Test | 8 offline, zero LLM/rete/GPU |

Comando: `.venv/bin/python tools/api_fidelity_eval.py --out RAG/DOCS/API_FIDELITY_REPORT.md`
(exit 0 = PASS). Nota: `strict=True` ora verifica le costanti reali come
valori (`csv.QUOTE_MINIMAL`) senza accettare simboli inventati; i callabili
con firma non introspettabile restano bloccati. Nessuna misura live: il
verdetto riguarda la fedeltà delle API, non la qualità delle risposte LLM.

---

## Scaffolding GUI (E3) — Cycle 98, struttura verificata (2026-11-22)

| Metrica | Valore |
|---|---:|
| Template PyQt6 curati | 4 (`finestra`, `layout`, `segnali`, `thread`) |
| Snapshot offscreen | 4 (titolo/dimensioni, gerarchia layout, segnali, thread) |
| Test E3 | 7 (6 template/GUI + 1 skill/keyword), zero LLM/rete/GPU |
| Task GUI chiusi al primo colpo con LLM | non misurato — 🔒 ventole da verificare (≤60 °C) |

Nota: `api_lookup(strict=True)` blocca le classi C++ di PyQt6 (firme non
introspettabili); per i simboli Qt la verifica deterministica è `api_lookup`
senza `strict` (esistenza) + `GUI/refs/pyqt6.md`. Il passaggio da 2/4 a 3/4
dell'asse Task GUI richiede un task reale con modello, non questo gate.

---

## Memoria/contesto (E4) — Cycle 99, harness pronto (2026-11-22)

| Parametro | Valore |
|---|---|
| Task set congelato | `5e6051bfc33d` — 10 task, 8 con contesto utile, 2 senza |
| Bracci | `with_context` vs `without_context`, stesso solver e stesso task set |
| Soglia GO | tasso with ≥ **0.60** e delta ≥ **0.20** |
| Soglia NO-GO | delta ≤ 0 |
| Esito dry-run | solver finto: 0.80 vs 0.00 — **simulazione, non verdetto reale** |
| Test | 8 offline, zero LLM/rete/GPU |
| Esecuzione live | 🔒 bloccata: serve `data/state/fan_verified.json` con `fan_rpm > 0` e `temp_c <= 60` |

Comando di preparazione: `.venv/bin/python tools/memory_ab.py --dry-run --out
RAG/DOCS/MEMORY_AB_REPORT.md`. Le soglie sono state scritte **prima** di qualsiasi
run live: il passaggio di Memoria/contesto da 3/4 a 4/4 richiede il verdetto
reale sui 10 task, non il dry-run.

---

## Varianti prompt (Fase G) — Cycle 116, harness pronto (2026-11-22)

| Parametro | Valore |
|---|---|
| Strumento | `tools/eval_prompt_variants.py` + `tests/test_prompt_variants.py` (9 test) |
| Varianti | `baseline`, `refs_off`, `refs_first`, `plan_compact` |
| Task set congelato | `182ae2a82284` — 11 casi della eval suite con `expected_marker` |
| Regola PROMOTE | tasso ≥ **0.60** e delta ≥ **0.20** rispetto a baseline |
| Regola REJECT | delta ≤ 0 |
| Esito dry-run | `refs_off` REJECT, `refs_first`/`plan_compact` INCONCLUSIVE — **simulazione, nessuna promozione** |
| Report | `RAG/DOCS/PROMPT_VARIANTS_REPORT.md` (rigenerato dal tool, non scritto a mano) |
| Esecuzione live | 🔒 bloccata: serve `fan_verified.json` (`fan_rpm > 0`, `temp_c ≤ 60`) e un solver reale passato dal chiamante |

Il solver del dry-run assegna l'HINT per hash del `case_id`: serve solo a
esercitare le diramazioni della regola, **non** è una misura di qualità. Nessun
prompt viene promosso finché non arriva un esperimento reale con gate termico.

---

## Eval per-slot (SLOT-5) — Cycle 117, reporter pronto (2026-11-22)

| Parametro | Valore |
|---|---|
| Strumento | `tools/eval_by_slot.py` + `tests/test_eval_by_slot.py` (9 test) |
| Casi classificati | 11 con `expected_marker`; 2 casi gate/chiarimento esclusi (pass@1 non applicabile) |
| Tipi slot | `function`, `method`, `handler`, `widget`, `import`, `class`, `statement` |
| Dimensioni | small 0-40, medium 41-120, large 121+ righe |
| Accettazione risultati live | Richiede `source: "live"` **e** `0 < temp_c <= 60` (`temp_max_c`, quando presente, `<= 60`); **non** `fan_rpm`; altrimenti exit 2 |
| Esito dry-run | tabelle per slot e per dimensione da hash del `case_id` — **simulazione, non misura** |
| Report | `RAG/DOCS/SLOT5_EVAL_REPORT.md` (rigenerato dal tool) |
| Criterio done | ✅ misurato il 2026-11-24: 11 casi con worker reale; ❌ soglia Middle non raggiunta |

Il reporter rifiuta `case_id` sconosciuti/duplicati, `slot_kind` non ammessi e
qualsiasi `source` diverso da `live`/`simulation`. La tabella contiene ora dati
misurati (vedi "Middle M7" in fondo): SLOT-5 è `[x]` come **misura**, ma nessun
asse del radar viene alzato perché la soglia resta sotto il 50%.

---

## Distill occasionale (Fase E) — Cycle 118, tool pronto (2026-11-22)

| Parametro | Valore |
|---|---|
| Strumento | `tools/distill_task.py` + `tests/test_distill_task.py` (10 test) |
| Gate deterministici | file leggibile, ≤ 200 righe, AST valido, pyflakes 0, security_scan 0 errori, `expected_marker` presente |
| Scrittura | `--commit` richiede `fan_verified.json` (`fan_rpm > 0`, `temp_c ≤ 60`), modello dichiarato e dedup per contenuto |
| Corpus | `state/feedback_corpus/<task>.jsonl`, tripla `verdict=done`, `ts=0.0` (nessun timestamp inventato) |
| Esempi reali | **0** — 🔒 servono ≥3 soluzioni da modello 7b/14b con gate termico |
| Stato | `[~]`: tool verificato, criterio done incompleto |

Il tool NON esegue il modello più grande: riceve una soluzione già prodotta
esternamente e la rifiuta se anche uno solo dei sei gate fallisce. Le soluzioni
dei test sono file sintetici e non entrano nel corpus versionato.

---

## Prompt per-slot (SLOT-4) — Cycle 119, builder pronto (2026-11-22)

| Parametro | Valore |
|---|---|
| Strumento | `tools/slot_prompt.py` + `tests/test_slot_prompt.py` (9 test) |
| Input | `SlotPlan` deterministico da `CORE/slot_planner.py` (già lockato da SLOT-3) |
| Output | Un prompt per chiamata: sole refs dello slot corrente, anchor reale del template, regole di output ≤40 righe |
| Fail-closed | Piani rifiutati dal planner non generano prompt; indice slot fuori range → errore |
| Onestà | Nessun client LLM; il report dichiara che il benchmark reale resta 🔒 termico |
| Esempio | `RAG/DOCS/SLOT4_PROMPTS.md` (task "finestra con titolo", 2 slot) generato dal tool |
| Stato | `[~]`: struttura dei prompt verificata; 🔒 restano 3 task reali misurati con pass@1 |

Il builder cambia **solo il prompt**, non il motore: ogni chiamata vede le ref
del proprio slot e l'anchor del template, senza le ref degli altri slot. Nessun
modello è stato invocato: il pass@1 per tipo di slot richiede il benchmark live
con ventole verificate.

---

## Giudice di qualità non sovrano (Fase H) — Cycle 120, harness pronto (2026-11-22)

| Parametro | Valore |
|---|---|
| Strumento | `tools/quality_judge.py` + `tests/test_quality_judge.py` (21 test) |
| Invariante | `final == gate_pass` sempre: il giudice è consultivo, mai sovrano in nessuna direzione |
| Override | Richieste esplicite di override bloccate e segnalate, mai applicate |
| Classificazioni | `not_consulted`, `judge_ignored_gate_fail`, `concur_pass`, `judge_dissent` |
| Gate pareri live | `source: "live"` accettato solo con `fan_rpm > 0`, `temp_c ≤ 60`; altrimenti exit 2 |
| Report | `RAG/DOCS/QUALITY_JUDGE_REPORT.md` (13 casi sintetici, dichiarati SIMULAZIONE) |
| Stato | `[~]`: invariante e report verificati; 🔒 restano 20 casi reali con pareri live |

L'harness NON chiama il decision model: riceve pareri già prodotti esternamente
e verifica a runtime che nessun parere possa ribaltare il gate. L'invariante è
lockata da test parametrizzati su tutte le 6 combinazioni gate×giudice.

---

## Middle M7 — Cycle 143, misura live accettata (2026-11-24)

| Parametro | Valore |
|---|---|
| Esecuzione | `tools/run_eval.py --live`, worker reale, un caso per volta |
| Gate | `fan_verified.json` VALIDO, 2400 RPM attestati; media 58.3 °C / picco 60.0 °C su 5 campioni |
| Policy termica | media **e** picco ≤ 60 °C; raffreddamento 180 s tra i casi (max 900 s, poll 10 s), soglia invariata |
| Accettazione | `tools/eval_by_slot.py --results data/state/eval_live_results.json` → **EXIT 0**, Modalità **LIVE** |
| Casi | 13 totali: 11 con `expected_marker` eseguiti, 2 gate/chiarimento esclusi |
| Completezza | `aborted=false`; nessun risultato parziale o surrogato accettato |
| Regola pass@1 | marker presente nei file toccati, nessun prefisso `ERROR`, `last_attempts <= 1` |
| Verdetto | ❌ **Middle NON raggiunto**: 5/11 complessivi (45%) e widget 1/3 (33%), entrambi < 50% |

| Tipo slot | Passati | Totale | pass@1 |
|---|---:|---:|---:|
| `class` | 0 | 1 | 0.00 |
| `function` | 4 | 5 | 0.80 |
| `statement` | 0 | 2 | 0.00 |
| `widget` | 1 | 3 | 0.33 |

| Dimensione output | Passati | Totale | pass@1 |
|---|---:|---:|---:|
| `small` (0-40 righe) | 5 | 11 | 0.45 |

Le righe derivano da `tools/eval_by_slot.py --results ... --out
RAG/DOCS/SLOT5_EVAL_REPORT.md`: non sono scritte a mano. I dettagli per caso
(`marker_found`, `attempts`, `error`, righe) sono in
`data/state/eval_live_results.json` (gitignored). Il Circuit breaker ha forzato
il pivot in `eval-gui-02`, `eval-minimal-01` e altri casi: quei tentativi
rientrano nel conteggio reale, non sono stati ritentati per gonfiare pass@1.

Nessun asse del radar viene alzato: la soglia "≥50% task chiusi al primo
tentativo" e quella GUI "≥50%" non sono soddisfatte. L'A/B live resta 🔒 non
eseguito e il prompt «situazione critica/apocalisse» non è stato adottato senza
misura. M7 resta aperto per insufficienza del risultato, non per mancata misura.

---

## Middle M7 — Cycle 144, misura live accettata (2026-11-24)

| Parametro | Valore |
|---|---|
| Esecuzione | `tools/run_eval.py --live`, worker reale, un caso per volta, `run_id=a1cc645c` |
| Gate | `fan_verified.json` VALIDO, 2400 RPM attestati; media 57.9 °C / picco 60.0 °C su 5 campioni |
| Policy termica | media **e** picco ≤ 60 °C, invariata; 430 s di cooldown tra i casi (max 900 s, poll 10 s) |
| Preflight | Primo avvio rifiutato a 62 °C; secondo tentativo partito solo dopo due campioni con picco ≤58 °C e modello idle |
| Accettazione | `tools/eval_by_slot.py --results data/state/eval_live_results.json --out RAG/DOCS/SLOT5_EVAL_REPORT.md` → **EXIT 0**, Modalità **LIVE** |
| Harness | `isolated_workspaces=True`, `isolated_memory=True`, `routing_disabled=True` |
| Casi | 13 totali: 11 con `expected_marker` eseguiti, 2 gate/chiarimento esclusi; `aborted=false` |
| Verdetto | ❌ **Middle NON raggiunto**: 3/11 complessivi (27%) e widget 0/3 (0%), entrambi < 50% |

| Tipo slot | Passati | Totale | pass@1 | vs Cycle 143 |
|---|---:|---:|---:|---:|
| `class` | 0 | 1 | 0.00 | = |
| `function` | 3 | 5 | 0.60 | −0.20 |
| `statement` | 0 | 2 | 0.00 | = |
| `widget` | 0 | 3 | 0.00 | −0.33 |

| Dimensione output | Passati | Totale | pass@1 |
|---|---:|---:|---:|
| `small` (0-40 righe) | 3 | 10 | 0.30 |
| `medium` (41-120 righe) | 0 | 1 | 0.00 |

**Lettura onesta**: è una **regressione** rispetto a Cycle 143 (5/11, GUI 1/3),
non un miglioramento. Le tre leve P0/P1 sono state misurate insieme: non si può
attribuire la regressione a una singola leva. `eval-gui-02`, che era passato,
ora chiude con `ERROR: circuit breaker: read_file bloccato dopo 3 tentativi`;
`eval-gui-01` produce 2 righe e `eval-gui-03` 61 righe senza il marker. Nessun
asse del radar viene alzato; l'A/B live resta non eseguito e il prompt
«apocalisse» non è stato adottato. M7 resta aperto per insufficienza del
risultato, non per mancata misura.

Il verdetto è rigenerato dalle source of truth: `RAG/DOCS/SLOT5_EVAL_REPORT.md`,
`RAG/DOCS/BRUTAL_HONESTY_REPORT.md`, `RAG/DOCS/SELF_IMPROVEMENT_REPORT.md`,
`RAG/DOCS/BLOCKER_PROBE_REPORT.md` e `RAG/DOCS/grafici/miglioramenti.svg`.

---

## Middle M7 — Cycle 145, A/B solo ref API (2026-11-24)

| Parametro | Valore |
|---|---|
| Harness | Cycle 143 ripristinato: `project/` e `state/` condivisi, routing attivo, nessun `factory.harness` |
| Leva A/B | Solo iniezione ref API: `orchestrator_api.md`, `ledger_api.md`, `task_queue.md` |
| Gate | 2400 RPM attestati; media 57.7 °C / picco 60.0 °C, 350 s di cooldown, soglia invariata |
| Accettazione | `eval_by_slot.py --results ... --out RAG/DOCS/SLOT5_EVAL_REPORT.md` → **EXIT 0**, Modalità **LIVE**, `aborted=false` |
| Verdetto | ❌ **Middle NON raggiunto**: 3/11 (27%) e widget 1/3 (33%) |

| Tipo slot | Passati | Totale | pass@1 | vs 143 | vs 144 |
|---|---:|---:|---:|---:|---:|
| `class` | 0 | 1 | 0.00 | = | = |
| `function` | 2 | 5 | 0.40 | −0.20 | −0.20 |
| `statement` | 0 | 2 | 0.00 | = | = |
| `widget` | 1 | 3 | 0.33 | = | +0.33 |

**Lettura onesta**: la leva ref **non ha migliorato i widget** (1/3 come Cycle 143) e il totale è peggiorato (3/11 contro 5/11). È un singolo campione: il dato non dimostra che i ref abbiano causato il calo, ma non c'è evidenza di beneficio. I 4 casi chiusi con errore sono circuit breaker su `write_file` (`eval-minimal-02`) e `analyze_project` (`eval-api-01`, `eval-gui-03`). Nessun asse del radar alzato, nessun verdetto Middle.

---

## Middle M7 — Cycle 146, A/B breaker read-only (2026-11-24)

| Parametro | Valore |
|---|---|
| Leva A/B | Tool read-only non bloccati permanentemente dopo 3 chiamate identiche; pivot obbligatorio e contatore ripartito; guardiano dei pivot e blocco duro delle scritture invariati |
| Gate | 2400 RPM attestati; media 57.9 °C / picco 60.0 °C, 310 s di cooldown, soglia invariata |
| Accettazione | `eval_by_slot.py --results ... --out RAG/DOCS/SLOT5_EVAL_REPORT.md` → **EXIT 0**, Modalità **LIVE**, `aborted=false` |
| Verdetto | ❌ **Middle NON raggiunto**: 4/11 (36%) e widget 1/3 (33%) |

| Tipo slot | Passati | Totale | pass@1 | vs 143 | vs 145 |
|---|---:|---:|---:|---:|---:|
| `class` | 0 | 1 | 0.00 | = | = |
| `function` | 3 | 5 | 0.60 | −0.20 | +0.20 |
| `statement` | 0 | 2 | 0.00 | = | = |
| `widget` | 1 | 3 | 0.33 | = | = |

**Lettura onesta**: +1 caso rispetto a Cycle 145 (`eval-refactor-01`), ma ancora 1 caso sotto il baseline Cycle 143 e **nessun miglioramento GUI**. I tool read-only non vengono più chiusi con errore specifico: `eval-api-01` e `eval-gui-03` ora finiscono in `max steps reached`. `eval-minimal-02` resta bloccato su `write_file`, come previsto dal blocco duro mantenuto. Con un solo campione per configurazione non si può attribuire il delta alla leva; non c'è evidenza che raggiunga il 50%.

---

## Middle M7 — Run live 2026-12-21/22 (evidenza reale)

| Parametro | Valore |
|---|---|
| Esecuzione | `tools/run_eval.py --live`, worker reale, un caso per volta |
| Modello | `worker_coder` |
| Gate | live termico rispettato prima di ogni caso (<=60°C media/picco); vedi nota termica sotto |
| Accettazione | `tools/eval_by_slot.py --results data/state/eval_live_results.json --out RAG/DOCS/SLOT5_EVAL_REPORT.md` → EXIT 0 |
| Casi | 11 con `expected_marker` eseguiti, 2 esclusi |

| Run | Pass | GUI | Gate (media/picco) | Durata |
|---|---:|---:|---:|---:|
| 2026-12-21 | 7/11 (64%) | 3/3 (100%) | 52.9 / 60.0 °C | 1167.4s |
| 2026-12-22 (conferma) | 8/11 (73%) | 3/3 (100%) | 54.4 / 60.0 °C | 666.4s |

**Lettura onesta**: soglia numerica superata in **2 run consecutivi** (>=6/11 e >=2/3 GUI). Evidenza reale/live. Non sostituisce una prova di stabilità lunga su più giorni/configurazioni; va trattata come conferma pratica, non come garanzia assoluta.

**Nota termica (evidenza raw)**: nel JSON `data/state/eval_live_results.json` il gate accettato prima dei casi è 54.4 / 60.0 °C, ma `temp_max_observed_c` è **92.0 °C** e `cooldown_observations` registra campioni caldi tra 62 e 92 °C tra un caso e l'altro. Il runner ha applicato il cooldown (poll 10 s, 120 s totali) e avviato ogni caso solo dopo un campione fresco ≤60 °C (media e picco): nessun caso è partito sopra soglia, ma il "clear" termico vale solo per i campioni accettati e non è uno stato permanente.

---

## D2/D4 — Serie 203337Z_6a7eba9 (2026-12-17, evidenza live)

| Parametro | Valore |
|---|---|
| Modello | `worker_coder` = `qwen2.5-coder:3b` |
| Profilo | `power-saver`, gate termico 0 < media/picco <= 60 °C |
| Full Suite | 1550 passed, 3 skipped, 1 xfailed, 1080 subtests (riusata verde, stessa base codice) |
| Source | `live`, `aborted=false` x3 |
| Verdetto | **D2=True, D4=True** |

| Run | Pass | GUI | Fail | Temp media/picco |
|---|---:|---:|---|---:|
| D2-1 | 10/11 | 3/3 | eval-api-02 | 57.4 / 60.0 |
| D2-2 | 10/11 | 3/3 | eval-api-01 | 59.1 / 60.0 |
| D2-3 | 10/11 | 3/3 | eval-api-02 | 59.0 / 60.0 |

Pattern/violazioni: CB=0, WF=0, invented_api=0, api_not_allowed=0, unverified=0, fallback_done=0, max_steps=0, verification_required=0, warnings=0, passed_without_marker=0, attempts>1=0, passed_with_error=0.

**Lettura onesta**: criterio D4 soddisfatto (>=8/11 x3, GUI 3/3 x3, 0 violazioni/warning). Punto debole residuo: `eval-api-02`/`eval-api-01` variabili (api-02 2/9 nelle 3 serie recenti prima della fix ref; post-fix ref misurato 3/3 mirato). B4/B5/D1: D1 report salvato (`RAG/DOCS/D1_SLOT_REPORT_203337Z.md`); B4 numeri qui; B5 A/B ancora da eseguire.

---

## C5 — Planner A/B (2026-12-18, live, gate termico rispettato)

| Modo | Pass | Fail | Note |
|---|---:|---:|---|
| OFF (planner disattivato) | 6/10 | c5-05,06,08,09 | subtask=1 tutti |
| ON (generic_planner attivo) | 9/10 | c5-09 | decomposizioni: c5-04=7,05=6,06=4,07=4,08=4,10=6 |

Delta **+30.0 pp**, **0 regressioni** (c5-09 fail in entrambi). Harness: `tools/run_c5_ab.py` su `evals/c5_tasks.json` (10 task). Artefatti: `data/state/c5_off.json`, `data/state/c5_on.json`.

## Stabilità api-01/api-02 (2026-12-18, baseline, no leva)

- `eval-api-01`: 3/3 PASS (attempts=1)
- `eval-api-02`: 3/3 PASS (attempts=1)

## Stato criteri (evidenza)
- D2: verde. D4: verde (203337Z). C5: nessuna regressione (+30pp). D3: verde. B4/D1: report presenti. B5: misurato, nessuna variante migliore (baseline mantenuta).
- Senior (criterio todo D4): soddisfatto. Quasi-Senior (D3+C5+stabile): soddisfatto. Hardening (S2/S4) ancora aperto.

## 2026-12-20 — Mimo v2.6 24k (worker_mimo_v2_6_24k) mini-test live

**Metodo**: 1 caso live `eval-minimal-01` via `tools/run_eval.py --live --only-case eval-minimal-01 --model-key worker_mimo_v2_6_24k`. Stessa macchina (i7-7700HQ, 32GB RAM, GTX 1050 4GB). Confronto thinking attivo vs `think=false`.

| Config | source | pass | attempts | righe | tempo | errore |
|---|---|---:|---:|---:|---:|---|
| mimo-v2.6-24k (thinking attivo) | live | ❌ | 1 | 0 | 130.0s | max steps reached without completion |
| mimo-v2.6-24k (`think=false`) | live | ✅ | 1 | 3 | 47.1s | — |

**Lettura onesta**: su 1 solo caso, disattivare thinking ha reso il modello usabile nel loop JSON/tool di byte-swarmy. Non è una batteria completa; serve conferma su altri casi.

## 2026-12-21 — Mimo v2.6 8k (worker_mimo_8k) mini-test live

**Metodo**: variante `mimo-v2.6-8k` creata da `ModelFiles/Modelfile-mimo-v2.6-8k` (`num_ctx 8192`, `temperature 0.2`, `top_p 0.9`, `top_k 20`, `repeat_penalty 1.1`, `repeat_last_n 256`), profilo `worker_mimo_8k` con `think=false`, `timeout=600`, `seed=42`; caso live `eval-minimal-01` via `tools/run_eval.py --live --only-case eval-minimal-01 --model-key worker_mimo_8k`. Stessa macchina (i7-7700HQ, 32GB RAM, GTX 1050 4GB), gate termico rispettato (picco 54.0 °C).

| Config | source | pass | attempts | righe | tempo | errore |
|---|---|---:|---:|---:|---:|---|
| mimo-v2.6-8k (`worker_mimo_8k`) | live | ✅ | 1 | 8 | 98.6s | — |

`context_budget`: pesi 6.10GB, KV 1.02GB, RAM 8.32/28.73GB, CPU-only (VRAM 7.1/2.55GB → non entra in GPU). Rispetto alla variante 24k (`num_ctx 24576`, KV 3.07GB, RAM 10.32GB) taglia ~2GB di KV cache.

**Lettura onesta**: pass al primo tentativo su 1 solo caso (campione non statistico). Il tempo del singolo run (98.6s vs 47.1s della variante 24k) non è attribuibile al ctx con n=1: include load a freddo e varianza. Serve una mini-batteria su più casi per una stima affidabile della qualità.

---

## A/B memoria (E4) — run live 2026-12-22: INCONCLUSIVE

| Parametro | Valore |
|---|---|
| Runner | `tools/run_memory_ab_live.py --live --resume --model-key worker_coder --max-tokens 96` |
| Modello | `worker_coder` = `qwen2.5-coder:3b` |
| Retriever | `RepoDocsRetriever` reale: 1811 chunk, `top_k=3` |
| Task set | `5e6051bfc33d` (10 task congelati, 2 bracci) |
| Chiamate | 20/20, `source=live`, `complete=true`, `aborted=false` |
| Gate termico | pre-run 41.0 °C; 20/20 campioni `before_call` accettati < 56 °C (max 55.0 °C); 21 campioni caldi scartati in cooldown; picco post-call 82.0 °C; `temp_after_c=82.0`; nessun campione ≥ 90 °C |
| Soglie (fissate prima del live) | GO: `with >= 0.60` E `delta >= 0.20`; NO-GO: `delta <= 0`; altrimenti INCONCLUSIVE |

| Braccio | Passati | Totale | Tasso |
|---|---:|---:|---:|
| `with_context` | 5 | 10 | 0.50 |
| `without_context` | 2 | 10 | 0.20 |

Delta: **+0.30** — verdetto live: **INCONCLUSIVE**.

| Task | `with_context` | `without_context` |
|---|---|---|
| `mem-01` | ❌ | ❌ |
| `mem-02` | ✅ | ✅ |
| `mem-03` | ❌ | ❌ |
| `mem-04` | ✅ | ❌ |
| `mem-05` | ✅ | ❌ |
| `mem-06` | ✅ | ❌ |
| `mem-07` | ❌ | ❌ |
| `mem-08` | ❌ | ❌ |
| `mem-09` | ❌ | ✅ |
| `mem-10` | ✅ | ❌ |

**Lettura onesta**: il contesto recuperato vince su 4 task (`mem-04/05/06/10`), pareggia su 5 e perde su 1 (`mem-09`); il delta +0.30 supera la soglia, ma il tasso `with_context` (0.50) resta sotto 0.60 → **INCONCLUSIVE**, nessuna decisione mantieni/riduci/dismetti e nessun radar alzato. Evidenza grezza in `data/state/memory_ab_live.json` (gitignored) e `RAG/DOCS/MEMORY_AB_REPORT.md`.

**Caveat di scoring**: `check_answer` è substring lowercase sul task set congelato (non modificato dopo il run). Alcuni fail sono lessicali (es. `mem-01` risponde "mutabili/immutabili" mentre l'atteso è `mutabilita`; `mem-08` risponde "Feedback Corpus" mentre l'atteso è `feedback_corpus`). Restano FAIL, nessun re-scoring post-hoc. Test offline del runner: 24 passed (`tests/test_memory_ab.py` + `tests/test_memory_ab_live.py`).

---

## 2026-12-26 — Probe Ollama: load, VRAM, tok/s (qwen2.5-coder:3b-16k)

**Metodo**: 2 richieste reali a `/api/generate` (stream=false, `num_ctx=8192`, `temperature=0.2`, `seed=42`) su `qwen2.5-coder:3b-16k`; campionamento termico ogni 0.25 s (zona `x86_pkg_temp` + `nvidia-smi`), `/api/ps` prima/dopo e `ollama stop` finale. Nessuna modifica a codice o eval.

| Richiesta | Wall (s) | Load (s) | Prompt tok/s | Eval tok/s | Output |
|---|---:|---:|---:|---:|---|
| cold `num_predict=32` ("OK") | 7.692 | 7.382 | 145.08 (37 tok) | 46.59 (2 tok) | `OK` |
| warm `num_predict=64` (`add(a,b)`) | 0.705 | 0.003 | 444.86 (50 tok) | 29.24 (17 tok) | codice `add` |

| Metrica memoria/stato | Valore |
|---|---|
| `/api/ps` dopo load | `qwen2.5-coder:3b-16k`, `size` = `size_vram` = **2.264.599.100 B (~2,11 GiB)**, `context_length=8192`, `runner=llamacpp` |
| `/api/ps` dopo unload (`ollama stop`) | `{"models":[]}` |
| Temperatura | pre 46 °C CPU / 40 °C GPU; picco campionato **73 °C CPU** / 50 °C GPU; post-run 48/44 °C; post-unload 51/43 °C (poi 48/42 °C) |

**Lettura onesta**: con `num_ctx=8192` il modello è interamente in VRAM (~2,11 GiB) e la prima chiamata paga 7,38 s di load, la seconda 0,70 s totali. I tok/s sono su 2/17 token generati: indicativi, non una baseline statistica. Il picco CPU di 73 °C durante il load supera i 60 °C pur partendo da 46 °C: evitare raffiche live ravvicinate e attendere cooldown. A/B `llama-server` non ancora misurato. Evidenza grezza: `/tmp/opencode/ollama_load_probe_20261226.json` e `data/state/benchmarks/ollama_load_probe_20261226.json` (gitignored).
