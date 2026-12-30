# BYTE-SWARMY

<p align="center">
  <img src="IMG/documentazione.jpeg" alt="BYTE-SWARMY — Swarm autonomo locale" width="720">
</p>

<p align="center">
  <strong>Sistema multi-agente autonomo, interamente locale. Testato su laptop con 32 GB RAM e GPU NVIDIA GTX 1050 Mobile (4 GB VRAM).</strong>
</p>

<p align="center">
  <img alt="Version" src="https://img.shields.io/badge/version-0.3.34-blue">
  <img alt="License" src="https://img.shields.io/badge/license-MIT-green">
  <img alt="Python" src="https://img.shields.io/badge/python-3.11%2B-yellow">
  <img alt="Ollama" src="https://img.shields.io/badge/Ollama-required-orange">
  <img alt="RAM" src="https://img.shields.io/badge/RAM-32%20GB%20(testato)-blue">
  <img alt="VRAM" src="https://img.shields.io/badge/VRAM-4%20GB%20GTX%201050-red">
  <img alt="Platform" src="https://img.shields.io/badge/platform-Linux-lightgrey">
  <img alt="Cloud" src="https://img.shields.io/badge/cloud-NOT%20needed-success">
  <img alt="Tests" src="https://img.shields.io/badge/tests-888%20passed-brightgreen">
</p>

<p align="center">
  <em>"The swarm works. You think elsewhere."</em>
</p>

---

> **Nessun cloud, nessuna dipendenza da servizi esterni:**
> solo Ollama, Python e SQLite/JSON. I worker eseguono task di programmazione,
> test e documentazione sotto il controllo di un orchestratore deterministico,
> con streaming token in tempo reale, selezione intelligente dei modelli e
> ottimizzazione termica adattiva (Timestral LLM Tuner).

**Versione:** 0.3.34 · **Licenza:** MIT · **Piattaforma:** Linux (Ubuntu 26.04 LTS) · **Macchina test:** i7-7700HQ · 32 GB RAM · NVIDIA GTX 1050 Mobile 4 GB VRAM + Intel HD 630

---

## Indice

- [Panoramica](#panoramica)
- [Screenshot](#screenshot-gui)
- [Stato progetto](#stato-progetto-semplice)
- [Architettura e come funziona](#architettura-e-come-funziona)
- [Requisiti e installazione](#requisiti-e-installazione)
- [Utilizzo](#utilizzo)
- [Weight Lab (LLM locali)](#weight-lab-llm-locali)
- [Sicurezza](#sicurezza)
- [Struttura del progetto](#struttura-del-progetto)
- [Sviluppo e test](#sviluppo-e-test)
- [Limiti noti e troubleshooting](#limiti-noti-e-troubleshooting)
- [Compatibilità, contribuire e licenza](#compatibilità-contribuire-e-licenza)

📄 **Documenti chiave**: [`RAG/DOCS/MIGLIORAMENTI.md`](RAG/DOCS/MIGLIORAMENTI.md)
(grafico + registro dei miglioramenti Cycle 70→86) ·
[`RAG/DOCS/IMPLEMENTED.md`](RAG/DOCS/IMPLEMENTED.md) (log completo dei cicli) ·
[`RAG/DOCS/BENCH.md`](RAG/DOCS/BENCH.md) (benchmark) ·
[`RAG/DOCS/WEIGHT_LAB.md`](RAG/DOCS/WEIGHT_LAB.md) (Weight Lab QLoRA/GGUF)

---

## Panoramica

BYTE-SWARMY è un sistema multi-agente che gira interamente in locale. Riceve un task in linguaggio naturale
(IT/EN/ZH), lo classifica, lo scompone se necessario e lo esegue con worker
specializzati. Lo stato è persistito su SQLite, quindi il lavoro può riprendere
dopo un riavvio.

### Screenshot (GUI)

<p align="center">
  <img src="IMG/SCHERMATE/Schermata_20261227_011351.png" alt="ByteSwarmy GUI - screenshot 1" width="900">
</p>
<p align="center">
  <img src="IMG/SCHERMATE/Schermata_20261227_015707.png" alt="ByteSwarmy GUI - screenshot 2" width="900">
</p>
<p align="center">
  <img src="IMG/SCHERMATE/Schermata_20261227_022411.png" alt="ByteSwarmy GUI - screenshot 3" width="900">
</p>
<p align="center">
  <img src="IMG/SCHERMATE/Schermata_20261229_155916.png" alt="ByteSwarmy GUI - screenshot 4" width="900">
</p>

### Stato progetto (semplice)

| Fatto ✅ | Da fare ⏳ |
|---|---|
| Sistema multi-agente locale (Ollama + Python + SQLite/JSON) | Rendere il sistema più autonomo (meno intervento manuale) |
| GUI desktop con pannelli, log e controlli | CI/test più stabile su tutti i casi (oggi alcuni test sono ancora da sistemare) |
| Worker con tool, gate di sicurezza, sandbox e controlli AST | Osservabilità più chiara (tracce/log strutturati per ogni task) |
| Routing modelli + router escalation (procedura nota → diretto, ambigua → LLM piccolo, hard → LLM grande) | Recovery automatico dopo errori/crash (resume/retry più robusto) |
| Logging e fix incrementali (micro-fix con test) | Audit sicurezza più completo (subprocess/file/rete/segreti) |
| Screenshot e README aggiornati con hardware reale | Valutazione reale ripetibile (3+ run benchmark/eval con evidenze) |

### Enterprise Grade Quality Assurance

| Feature | Descrizione | Vantaggio |
|---|---|---|
| **Audit Worker** | Secondo agente (Reviewer) che controlla ogni modifica prima dell'approvazione. | Blocca bug e vulnerabilità prima che entrino nel progetto. |
| **Refactor-Loop** | Protocollo: Mappatura → Analisi → Intervento → Validazione. | Riduce le regressioni e mantiene il codice modulare. |
| **JSONL Logging** | Log strutturati e immutabili per ogni azione del sistema. | Audit completo e tracciabilità enterprise. |
| **Sandbox Bwrap** | Isolamento completo dei processi worker via bubblewrap (no rete, no home, escape `/etc` bloccato). | Previene l'esecuzione di codice malevolo sul sistema host. |
| **AST Scanner** | Gate deterministico che blocca codice Python pericoloso in `write_file`. | Ferma `eval`, `exec`, `pickle` prima del sandbox. |
| **Anti-escape Guardrail** | Rileva artefatti di escape (`\"`, `//`, righe duplicate) nei file generati. | Previene il bug più costoso del progetto alla radice. |
| **Pre-Flight Validation** | `CORE/decision_feedback.py`: gate deterministico + SQLite feedback + decision model opzionale. | Zero token sprecati per parametri formalmente errati. |
| **Post-Execution Correction** | `CORE/correction.py`: prompt di correzione con path anonimizzati, max 5 frame. | Retry ≤ 3 con prompt sovrascritto, 4° fallimento → `failed_definitively`. |
| **Thermal Gatekeeper** | `TimestralGatekeeper` con isteresi (pause ≥ 75/80, resume < 65). | Protezione termica senza falsi riavvii. |
| **Event Sourcing** | Memoria worker come log immutabile su SQLite. | Crash recovery e audit completo delle decisioni. |
| **State Recovery** | Ripristino contesto worker dall'event store al riavvio. | Minimizza la perdita di contesto tra crash e restart. |
| **Exception Hardening** | Policy centralizzata per classificazione errori LLM/tool. | Retry intelligente con backoff, analisi degli errori. |
| **Persistent Memory** | Memoria cross-task: file esistenti, errori comuni, task recenti, preferenze utente. | Il worker non ricrea file già esistenti, evita errori noti. |
| **USB Analysis** | Tool di ispezione passiva del traffico USB via `usbmon`. | Reverse engineering hardware in modo sicuro e read-only. |
| **Disk Quota** | Limite 500 MB su `project/` per prevenire saturazione disco. | Protezione contro attacchi di tipo `dd` o loop di scritture. |
| **Subagent 1-livello** | `CORE/subagent.py`: figli con identità/memoria e ruoli modello esistenti, profondità ≤1, max 4, zero LLM in `spawn()`, cap wall-clock e gate termico. | Delega verificabile con report sempre leggibile; policy in `RAG/DOCS/SUBAGENTS.md`, 8 test offline. |
| **Inventario regex** | `tests/test_regex_inventory.py`: scansione AST di registro e `re.*` in `CORE/`/`GUI/`/`tools/`, stampa con `pytest -q -s`. | 24 pattern + 130 usages, 0 invalidi/duplicati; report in `RAG/DOCS/REGEX_INVENTORY.md`. |
| **Circuit Lab** | `tools/circuit_solver.py` (Ohm/Kirchhoff, DC serie) + `tools/circuit_svg.py` + pannello GUI; skill `circuit-lab`. | Circuiti piccoli funzionanti, calcolo deterministico e export SVG apribile da “Lavori e compiti”. |
| **RAG documenti locale** | `CORE/rag_store.py` (ingest/list/read/search TF-IDF, stdlib) + `tools/rag_docs.py` + pannello GUI + skill `rag-docs`. | Documenti locali indicizzati in `RAG/ingested/` e ricercabili da tool/skill/LLM. |

### Principi di progettazione

| Principio | Implementazione |
|---|---|
| **Routing deterministico prima dell'LLM** | Intent Router multilingue classifica l'input; swarm commands ed execute tasks gestiti senza LLM. |
| **Stato = SQLite + JSON** | Coda su SQLite (ACID), stato su JSON ispezionabile con `cat`. |
| **Scritture transazionali** | `write_file` scrive un file temporaneo e poi esegue `rename()` atomico. |
| **Memoria compattata** | Dopo 50 eventi il contesto viene riassunto in `long_term`. |
| **Loop sequenziale** | Un tick ogni 30 secondi (modulato da Timestral), prevedibile e monitorabile. |
| **Safety valve** | Pausa automatica per RAM, disco, temperatura CPU/GPU; shutdown pulito su SIGTERM. |
| **Streaming token** | I token del modello appaiono in tempo reale nel Live Activity Panel (300 ms). |
| **Model rotation** | Un solo modello in VRAM alla volta; caricamento/scaricamento esplicito. |
| **Pre-Flight** | `decision_feedback.py`: gate deterministico su parametri + persistenza SQLite. |
| **Correction loop** | `correction.py`: retry ≤ 3 con prompt corretto, 4° → `failed_definitively`. |
| **Thermal optimization** | Timestral LLM Tuner adatta parametri LLM (temp, top_p, ctx, max_steps) allo stato termico. |
| **Predictive throttling** | EMA + regressione lineare stimano "minuti alla soglia termica". |

### Identità del nome

| Lettura | Significato |
|---|---|
| **Byte** | Unità di memoria: il codice prodotto è fatto di byte. |
| **Bite** | Morso: le api "mordono" i task e li scompongono. |
| **Bee** | Ape: lo sciame di agenti. |

**Acronimo:** **B**yte-**S**warm **W**ith **A**utonomous **R**esource
**M**anagement & **Y**ield.

---

| Senza BYTE-SWARMY | Con BYTE-SWARMY |
|---|---|
| Compri una GPU da €2000 | Usa il tuo laptop del 2015 (GPU opzionale) |
| Dipendi da API cloud a consumo | Tutto in locale, gratis per sempre |
| Dipendenza cloud/VRAM enorme | Progettato per hardware locale (testato su 32 GB RAM + 4 GB VRAM) |
| Codice nel cloud di terze parti | Codice tuo, sempre, ovunque |
| Coda task persa se chiudi il terminale | Stato persistito in SQLite |
| L'LLM decide cosa eseguire | Orchestratore deterministico + Intent Router |
| Fidi del prompt di sistema | Policy di sicurezza nel codice (Rule 0) |
| Modelli hardcoded nel config | Auto-selezione intelligente basata su hardware |
| Parametri LLM fissi | Timestral LLM Tuner adatta i parametri al calore |

---

<p align="center">
  <em>Control Center: 7 tab, toggle button, temperature CPU/GPU colorate, Live Activity Panel con streaming token e LLM Tuner indicator.</em>
</p>

Cosa puoi vedere:

- il worker `worker_coder` che esegue un task con token streaming in tempo reale;
- Timestral che mostra temperatura CPU e GPU in tempo reale + predizione EMA;
- il LLM Tuner che adatta parametri in base allo stato termico (🎚️ LLM Tuned: SLOW);
- il tab Modelli con Auto-Select che sceglie il modello migliore per ogni ruolo;
- il benchmark modelli con score 100/100;
- l'audit log che registra ogni comando eseguito o bloccato dalla policy;
- la coda con task pending, in esecuzione e completati.

---

BYTE-SWARMY nasce da una domanda concreta: **con un modello piccolo (1.5B–4B), un buon system prompt e delle skill, si può arrivare a un livello di autonomia accettabile per lo sviluppo software?**

La risposta, basata su dati misurati su questa macchina (32 GB RAM / 4 GB VRAM, GTX 1050 Mobile), è: **sì, ma con un'architettura che compensa l'intelligenza del modello con la verifica del risultato.**

### Cosa funziona bene (90%+ di successo)

| Capacità | Come | Esempio |
|---|---|---|
| Task concreti e deterministici | Skill + template + gate | Statistiche, Fibonacci, LRU Cache |
| Trasformazioni sintattiche | Skill di refactoring + correction loop | Rename symbol, aggiunta type hints |
| Scelte architetturali semplici | Decision tree codificato (py-arch-decision) | "file grande → GENERATOR" |
| Revisione moduli (prima passata) | Refactor-Loop + gate comportamentale | Applica specifiche atomiche |
| Autocorrezione | Gate statico + runtime + marker + oracle | Cattura errori e riprova (≤3 tentativi) |

### Cosa NON funziona (il modello non è un senior)

| Limite | Perché | Soluzione nel sistema |
|---|---|---|
| Ragionamento architetturale vero | 3B segue pattern, non comprende | Decision tree pre-codificato |
| Generalizzazione da esempi | Serve skill per ogni pattern | Skill suggerite dai fallimenti (M8) |
| Cattura errori propri | Il modello non sa di sbagliare | Gate esterno (statico + runtime + marker) |
| Task fuori dalle ricette note | Nessuna skill → fallimento | Fail-open: il gate lo dice onestamente |
| Architetture complesse | Contesto limitato (3072 token) | Decomposizione atomica (C1) |

### Il vero valore: il sistema, non il modello

Il 3B da solo vale poco. Ma il **sistema** (skill + gate + routing + correction loop + persistent memory) lo rende affidabile al **95%+** su task concreti. È come avere un junior con:
- Un manuale di procedure perfetto (skill)
- Un code reviewer automatico (gate)
- Un tech lead che assegna il lavoro (routing)
- Un feedback loop che dice "hai sbagliato X, rifai" (correction)

**Il valore vero è nel sistema, non nel modello.** E il sistema è onesto: non mente. `ok=true` solo se il codice gira E produce i marker attesi.

**🎯 Goal dichiarato**: portare il **sistema** (modello + meccanismi) a livello **middle senior** — o quanto più vicino possibile. Criteri misurabili (≥70% task al primo tentativo, 0 allucinazioni API, **0 errori e 0 warning** — codice pulito ed elegante, i warning sono il termometro di eleganza e performance) e scala dei livelli: [`RAG/DOCS/MIGLIORAMENTI.md`](RAG/DOCS/MIGLIORAMENTI.md).

### Quanto lontano si può andare con questo approccio?

| Scenario | Livello raggiungibile | Condizione |
|---|---|---|
| Task concreti e ben specificati | **95%+ affidabile** | Skill presente + gate attivo |
| Trasformazioni sintattiche (rename, typehints) | **90%+ affidabile** | Skill concreta + template |
| Refactoring multi-file | **70-80% affidabile** | ReAct + tool multipli + gate |
| Architettura/design | **Non affidabile** | Serve modello 30B+ (impossibile su 4 GB VRAM) |
| Task completamente nuovi (no skill) | **Fallisce onestamente** | Il gate lo dice, non mente |

### La risposta alla tua domanda

**Sì, puoi avvicinarti a un livello accettabile** — ma solo se:
1. **Scomponi** il lavoro in task atomici (un modulo, una funzione alla volta)
2. **Codifichi** le tue specifiche come skill (ricette concrete)
3. **Verifichi** il risultato con gate automatici (non ti fidi del modello)
4. **Accetti** che il 5-10% dei casi richiederà intervento manuale

Il sistema non è un senior. È un **junior supervisionato** che, con le procedure giuste, lavora in modo affidabile e onesto. E l'onestà (il gate che dice "no, questo non va") vale più dell'intelligenza.

---

## Architettura e come funziona

BYTE-SWARMY usa **3 LLM specializzati** che si dividono i compiti. Non un
unico modello che fa tutto, ma tre ruoli distinti che collaborano:

| # | Ruolo | Modello | Compito | Quando si attiva |
|---|---|---|---|---|
| 1 | **Timestral** (termico) | qwen2.5:0.5b | Monitora temperatura CPU/GPU, adatta i parametri LLM (temperatura, top_p, num_ctx, max_steps) in base allo stato termico. Modula il tick rate dell'orchestratore. | Sempre (ogni 30 s) |
| 2 | **LLM worker** (coder) | qwen2.5-coder:3b (base) / MIO_qwen3-coder:30b-cpu8k (heavy) / mimo-v2.6-8k (fallback big) | Genera codice, esegue task, scrive file. Il modello che "lavora". | Ad ogni task |
| 3 | **Decision model** (planner) | tev1:4b | Scompone i task generici in 2-8 sotto-task atomici. Decide la struttura del lavoro. | Solo per task generici/complessi |

### Come si dividono i compiti

```
Task in ingresso
       ↓
Intent Router (zero LLM, fuzzy matching)
       ↓
┌─────────────────────────────────────────────┐
│  Orchestratore (qwen2.5:0.5b — Timestral)  │
│  • Tick ogni 30s (modulato da Timestral)   │
│  • Monitora RAM, disco, temperatura         │
│  • Decide: swarm cmd? execute? generic?     │
└─────────────────────────────────────────────┘
       ↓
   ┌───┴───┐
   │       │
   ↓       ↓
Generic?  Complex?
   ↓       ↓
Decision  Planner
Model     (phi3:mini)
(tev1:4b) (decomposizione
   ↓       2-5 subtask)
   ↓       ↓
   └───┬───┘
       ↓
   Worker (qwen2.5-coder:3b o granite4)
   • Genera codice (direct mode o ReAct)
   • Routing per complessità: keyword + impatto dal grafo
   • Skill injection + gate statico/runtime
   • Correction loop (≤3 retry)
       ↓
   Audit Worker (review)
       ↓
   APPROVE → git commit + memoria persistente
   REJECT → retry con feedback
```

### Perché 3 LLM e non 1?

| Motivo | Dettaglio |
|---|---|
| **Specializzazione** | Un modello da 0.5B (Timestral) è veloce e leggero per il monitoraggio; un 3B (worker) è capace per il codice; un 4B (decision) è sufficiente per la decomposizione. |
| **Rotazione VRAM** | Un solo modello alla volta in VRAM (4 GB, GTX 1050 Mobile). I 3 LLM si alternano: Timestral resta leggero in RAM/CPU, worker e decision model si caricano/scaricano. |
| **Separazione dei ruoli** | Il decision model scompone, il worker esegue, il Timestral monitora. Nessuno fa il lavoro dell'altro. |
| **Fail-open** | Se un LLM non è disponibile, il sistema degrada (es. routing OFF, fallback al base). |

### Routing per complessità (Fase 6-7)

Prima di ogni esecuzione, il sistema sceglie il modello worker:

1. **Complessità percettiva (keyword)**: parole come "decoratore", "thread", "lock" → livello `media`/`alta`
2. **Impatto reale (grafo code_map)**: simbodo citati nel task → file toccati (definizione ∪ chiamate), profondità BFS. ≥2 file o profondità ≥3 → `alta`
3. **Isteresi**: una volta heavy, i task `media` restano heavy; solo `bassa` torna al base
4. **Guardia termica**: sotto carico critico (CPU ≥75, GPU ≥80) l'heavy viene evitato

| Livello | Modello | Quando |
|---|---|---|
| `bassa` | qwen2.5-coder:3b (base) | Task semplici, nessun simbodo citato |
| `media` | qwen2.5-coder:3b (base) | 1-2 concetti medi o 1 file toccato |
| `alta` | MIO_qwen3-coder:30b-cpu8k (heavy) | Keyword avanzate o ≥2 file toccati |
| fallback | qwen2.5-coder:3b (base) | Heavy non installato o termico critico |

---

| Componente | Ruolo | Stack |
|---|---|---|
| **Intent Router** | Classifica input libero multilingue (IT/EN/ZH) in task strutturati | Python (rapidfuzz) |
| **Orchestratore** | Loop principale, dispatch, safety check, swarm commands, execute handler | Python |
| **Planner** | Scompone i task complessi | Ollama |
| **Decision Model** | Scompone i task generici in 2–8 sottotask atomici | Ollama (`tev1:4b`) |
| **Worker** | Esegue il task atomico: 64 tool, ReAct loop, streaming token | Ollama |
| **Audit Worker** | Reviewer: approva/rifiuta il lavoro del worker | Ollama |
| **Execute Handler** | Esegue task `type=execute` (gcc/python/make) deterministicamente senza LLM | Python |
| **Decision Validator** | Pre-flight gate + persistenza feedback SQLite (`CORE/decision_feedback.py`) | Python |
| **Correction Loop** | Post-exeuction retry con prompt corretto (`CORE/correction.py`) | Python |
| **Thermal Gatekeeper** | Latch isteresi CPU/GPU + polling non bloccante (`MONITORING/thermal_manager.py`) | Python |
| **Model Selector** | Algoritmo 0–100 per scegliere il modello migliore per ruolo | Python |
| **Benchmark Suite** | 3-test suite (code/summary/classify) con tok/s, TTFT, score | Python |
| **Persistent Memory** | Memoria cross-task: file, errori, preferenze utente | Python (JSON) |
| **Exception Handler** | Classificazione errori centralizzata con retry policy | Python |
| **State Recovery** | Ripristino contesto worker da event store SQLite al riavvio | Python |
| **LLM Tuner** | Adatta parametri LLM (temp, top_p, ctx, steps) allo stato termico | Python |
| **Thermal Predictor** | EMA + regressione lineare per stimare minuti alla soglia termica | Python |
| **Watchdog** | Supervisore: riavvia l'orchestratore dopo un crash | Python |
| **AST Scanner** | Gate deterministico su `write_file` + anti-escape guardrail | Python |
| **Event Store** | Memoria worker come log immutabile su SQLite | Python |
| **Timestral** | Monitor termico CPU + GPU e tuning dinamico | Python |
| **MCP Client** | Riceve task da server MCP esterni via SSE | Python |
| **GUI PyQt6** | Control Center con 7 tab + QSS theme system (light/dark) | PyQt6 |
| **CLI Launcher** | `byte-swarmy` e alias `bswarm` | Bash |
| **Backup** | Snapshot git periodici, tar verificati e sync GitHub on-demand | git |

### Ciclo di un tick

```
┌──────────────────────────────────────────────────────────────┐
│  ogni 30 secondi (modulato da Timestral + LLM Tuner)         │
│                                                              │
│  1. SAFETY CHECK   → RAM > 95%? Disco < 1 GB? → pausa        │
│  2. TIMESTRAL      → temperatura CPU/GPU critiche? → pausa   │
│  3. MAINTENANCE    → backup git, memory compaction           │
│  4. DISPATCH       → leggi coda SQLite                       │
│  5. SWARM CMD?     → handle diretto (no LLM, instantaneo)    │
│  6. EXECUTE?       → handler deterministico (gcc/python)     │
│  7. THERMAL GATE?  → Gatekeeper pause ≥ 75/80 CPU/GPU?       │
│  8. GENERIC?       → Decision Model scompone                 │
│  9. COMPLEX?       → Planner scompone                        │
│ 10. EXECUTE        → Worker ReAct (6 step, streaming)        │
│ 11. AUDIT          → auto-APPROVE se tool utile chiamato     │
│ 12. CORRECTION?    → feedback loop (retry ≤ 3, prompt corretto)│
│ 13. PERSIST        → memoria, eventi, stato su disco         │
│ 14. SLEEP          → prossimo tick                           │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

---

### Intent Router (multilingue)

Free-form input (Quick Command Bar) passes through `INTENT/router.py` before
entering the queue: the text is classified with fuzzy matching (`rapidfuzz`)
against 29 intents in `INTENT/intents.json` (331 triggers total), the language
is detected (Italian, English, Chinese) and extracted parameters end up in the
task metadata. If the intent is not recognised with sufficient confidence, the
task degrades to `generic` and goes through the Decision Model.

### Swarm commands (zero LLM)

8 commands are intercepted by the orchestrator before dispatch and handled
directly with Python handlers. Instant response, zero tokens.

### Execute handler (zero LLM)

Tasks with `type=execute` are parsed by `CORE/execute_handler.py` which
extracts shell commands (gcc, python, make) from the description and executes
them via `tools.run_bash` in the sandbox. No LLM invoked.

### Routing deterministico

| Tipo di task | Destinazione |
|---|---|
| Swarm command | Handler diretto (no LLM) |
| `type=execute` | Execute Handler (gcc/python/make, no LLM) |
| `type=generic` | Decision Model (`tev1:4b`) → 2–8 subtask |
| Keyword complesse ("sistema", "multi") | Planner (`phi3:mini`) → 2–5 subtask |
| Altrimenti | Worker diretto |

### Routing per complessità (worker coding, Fasi 6–7)

Prima di ogni esecuzione diretta (`CORE/skill_executor.run_direct`) il
sistema sceglie il modello combinando due segnali (`CORE/routing.py`):

- **Complessità percettiva (keyword)**: concetti dove i modelli piccoli
  falliscono sistematicamente (decoratore, thread, lock…) → livello
  `media`/`alta`;
- **Impatto reale (grafo del code_map)**: i simboli del progetto citati nel
  task (match a confine di parola contro il DB della mappa) dicono quanti
  file il task tocca (definizione ∪ chiamate) e a che profondità arrivano
  le dipendenze a valle. ≥2 file toccati o profondità ≥3 → `alta`.

Livello `alta` → heavy `worker_mio30b` (`MIO_qwen3-coder:30b-cpu8k`,
Qwen3-Coder 30B MoE in variante CPU-only 8k) **se installato**, altrimenti
fallback automatico sul base — fail-open ovunque: senza config o senza ollama
si usa sempre il base, mai un crash. **Isteresi**: una volta heavy, i task
`media` restano heavy; solo un task `bassa` torna al 3B (niente sfarfallio tra
task consecutivi). Attivo solo in live (CLI/GUI): con un client finto da test
resta OFF per il determinismo. Ogni modello può definire il proprio
`timeout` in `[models.*]`, che sovrascrive `[ollama].request_timeout`.

Verifica sperimentale storica (suite T1–T10, routing OFF, stessa pipeline):
3B **10/10 in 139 s**; 4B 4/10 in 2.678 s (×19 più lento, timeout LLM) →
scartato; `granite4:7b-a1b-h` spot-check 2/2 (31 s e 10 s, primo
tentativo) → era l'heavy di riferimento, oggi non installato. Il profilo
heavy attuale è `worker_mio30b` (`MIO_qwen3-coder:30b-cpu8k`, ctx 8192,
`think=false`, timeout 900 s), con fallback `worker_coder_big` =
`mimo-v2.6-8k`. I test unit sono in `tests/test_routing.py`.

### Timestral — tuning dinamico + LLM Tuner

Timestral samples CPU + GPU temperature every 30 seconds. Based on the thermal
state, two things happen:

1. **Tick modulation**: `fast` (×0.6) / `normal` (×1.0) / `slow` (×1.7–2.5) /
   `pause` (no dispatch).
2. **LLM Tuner**: adjusts LLM parameters for the current thermal profile:

| Profile | temp | top_p | num_predict | num_ctx | max_steps |
|---------|------|-------|-------------|---------|-----------|
| **FAST** (< 50°C) | 0.25 | 0.92 | 600 | 3072 | 8 |
| **NORMAL** (50–65°C) | 0.15 | 0.85 | 450 | 3072 | 6 |
| **SLOW** (65–85°C) | 0.08 | 0.78 | 300 | 2048 | 5 |
| **PAUSE** (> 85°C) | 0.05 | 0.70 | 200 | 1536 | 4 |

### Timestral predittivo (EMA)

`MONITORING/predictive.py` uses Exponential Moving Average + linear regression
to estimate "minutes to thermal threshold". Pure stdlib, no numpy.

### Intelligent Model Selector

`CORE/model_selector.py` scores every Ollama model 0–100 for each role. Hard
gates (VRAM/RAM/capability) + soft scoring (family, name, quantization,
thermal). Returns top 1 + 3 alternatives per role.

### Dynamic KV cache

`INTENT/metrics.py` estimates KV cache with the real formula
`2 (K+V) × layers × kv_heads × head_dim × 2 × tokens`, using a
`MODEL_ARCHITECTURES` table for known models.

### Model Benchmark Suite

`CORE/benchmark.py` runs a 3-test suite (code generation, summarization,
classification) on each model. Results saved to `state/model_benchmarks.json`.
qwen2.5-coder:1.5b scored 100/100, avg 31.8 tok/s.

**Reports policy**: every benchmark report and measurement lives in
`RAG/DOCS/BENCH.md`; raw JSONs stay in `state/benchmarks/` (gitignored).

### Recent Optimizations (Cycle 47 — "furbate")

Four post-benchmark optimizations were implemented and verified:

- **Warmup + keep-alive** (`[hardware].warmup_model` + explicit
  `[hardware].keep_alive_sec`): the orchestrator pre-loads the primary worker
  model at boot (background thread, non-blocking) and the Ollama client honors
  an explicitly configured `keep_alive` instead of Ollama's implicit default —
  same-model tasks no longer pay the cold-load overhead unnecessarily.
- **Sticky scheduling** (`[orchestrator].sticky_models`, default true): the task
  queue is FIFO, but the orchestrator prefers pending tasks that match the
  currently loaded model (skips ahead only among same-model tasks) to avoid
  costly unload+load swaps.
- **Deterministic audit gate** (`[audit].deterministic_gate`): before running
  the LLM reviewer, AST-parses the files written during the task — approves
  without LLM when they compile, rejects with the exact syntax error when they
  don't.
- **First-token watchdog** (`[ollama].first_token_timeout`, default 60s): the
  streaming client aborts with a typed `FirstTokenTimeout` when no token
  arrives within the watchdog, instead of hanging until the full model timeout
  (300-600s); the task then falls back to the lighter worker.

The first real benchmark (pre-token-reduction vs. post-baseline, see
`RAG/DOCS/BENCH.md`) confirmed: **-72% input tokens**, but the measurable win was
correctness (0/2 → 2/2 artifacts), not wall time.

### Latest — Cycles 52–75

- **Middle capability** (Cycle 52): after a definitive failure of the
  `worker_coder` (junior 3B), the fallback now escalates to
  `worker_coder_big` (middle, 4B) instead of downgrading to the smallest
  model.
- **Diario LLM tool** (Cycle 53): new `diary_llm` tool writes the LLM ship-log
  (problem, attempts, failures, learnings, optimization) to
  `state/diary/<task>.md` — base for the future automatic improvement loop.
- **Deterministic risk gate** (Cycle 56): new `SAFETY/risk_classifier.py` with
  static rules (critical paths, architectural tasks, diff size) → `high`/`critical`
  tasks are parked in `awaiting_human_approval` (human approval via swarm
  command `approve_task`) instead of auto-running.
- **Runtime verification harness** (Cycle 56): new `CORE/runtime_verifier.py`
  runs smoke tests on files written via `write_file` (py_compile / pytest) before
  the audit; failure → rollback + specific feedback into the correction loop.
- **Test generation for new execution paths** (Cycle 57): new
  `CORE/test_generator.py`. After every successful `write_file` on a Python
  module, the worker generates a pytest regression test for its public
  functions and runs it; failure → specific feedback into the correction loop
  instead of a generic "syntax error".
- **Architectural simplification** (Cycle 58): fused
  `CORE/exception_handler.py` + `CORE/state_recovery.py` → `CORE/resilience.py`;
  removed 4 orphan modules (not imported by any production code):
  `exception_handler`, `state_recovery`, `benchmark`, `MONITORING/predictive`.
- **External benchmarks + independent validation** (Cycle 59): new
  `CORE/external_benchmark.py` with 8 atomic refactoring tasks on an external
  mini-repo (`bench_target/`). Dual mode: harness vs naked model baseline.
  **Honest result**: naked model outperformed harness — first-try success
  50% (naked) vs 12.5% (harness); wall avg/task 14s vs 192s (harness 13.6x
  slower). Phase 0 exit criterion NOT met: net human time negative. Report in
  `RAG/DOCS/BENCH.md`, raw JSONs in `state/benchmarks/`.
- **Targeted security fuzzing** (Cycle 60): new `tests/fuzz_security.py` with
  a deterministic (seed-fixed) custom fuzzer covering `validate_bash_command`
  (shell metacharacters, path traversal, out-of-allowlist commands),
  `ToolSet.write_file` (path traversal, null byte, overlong paths, strange
  filenames), and `MCPClient._parse_tool_result` (malformed, oversized,
  mistyped, missing payloads). No security bypass found — existing defenses
  hold.
- **GUI human-in-the-loop approvals** (Cycle 61): new "🔒 Coda Approvazioni
  Umane (risk gate)" section inside `GUI/task_scheduler_panel.py` showing only
  `awaiting_human_approval` tasks with risk level, motive, single-task
  Approve/Reject-with-feedback/Suspend buttons, and a "Approve all (low/medium
  risk)" block action with explicit confirmation for high/critical. User action
  logging in `logs/user_actions.log`. Top-bar badge `🔒 N` in
  `GUI/control_center.py` updated every 3s when approvals are pending.
  State-transition functions `approve_task`/`reject_task`/`suspend_task` in
  `GUI/task_queue.py`.
- **Architectural simplification Phase 1** (Cycle 62): removed 3 orphan
  modules (`CORE/sml_database.py`, `CORE/preflight_cli.py`,
  `CORE/loop_detector.py` — the latter fused into `CORE/worker.py`).
  Moved `CORE/example_mcp_server.py` → `tests/`. CORE/ now has ~47 files
  (down from ~50). No metrics degraded (270 tests passed, boot smoke OK).
- **GUI energy efficiency** (Cycle 63): 5 separate QTimers (500ms–3000ms)
  consolidated into a single 1s heartbeat with rotating work: live activity
  every tick, expensive subprocess metrics (nvidia-smi + `ollama ps`) every
  3rd tick (was every 1.5s), SQLite-backed badge/completion bar staggered,
  zoom catch-up only when zoom != 100, SIGINT timer 200ms → 500ms. Estimated
  ~5-10% constant CPU saved at idle.
- **Fast lane (single-shot worker)** (Cycle 64, OFF by default): tasks with
  exactly one file target and short text can run via the benchmark's naked
  prompt (`_execute_fast_lane`) — one LLM call, at most one retry with the
  specific error, deterministic defenses intact (AST scanner, safe path,
  runtime verifier). Benchmark showed naked beats the ReAct loop (50% @ ~14s
  vs 12.5% @ ~192s). `[fast_lane] enabled=false` until the validation
  benchmark is run on a cool machine ("measure, don't add").
- **Thermal rule: staged mini-tests** (Cycle 65): LLM-generating tests never
  in one long generation (overheats the laptop). First the SKELETON (empty
  class / `test_*` with `pass`) verified host-side with `pytest
  --collect-only` (free, catches import/structure errors early), then ONLY
  the bodies — max ~300 generated tokens per stage. Implemented in
  `CORE/test_generator.py`; codified as a permanent rule in `todo.md` and
  `RAG/DOCS/BENCH.md` for all future benchmarks (one task = one stage, with
  `--cooldown 30 --thermal-limit 60`).

### Exception Hardening

`CORE/exception_handler.py` classifies errors (model_unavailable, model_timeout,
tool_error, sandbox_violation, parse_error) and recommends actions (retry,
abort, simplify, pivot) with exponential backoff.

### State Recovery

`CORE/state_recovery.py` reconstructs worker context from the immutable SQLite
event store on restart, minimizing context loss after crashes.

### Persistent Memory

4 tiers:

- **short_term** — current task events (RAM);
- **working** — compact context used in the prompt;
- **long_term** — persistent summary after compaction (SQLite event store);
- **persistent** — cross-task memory: existing files, common errors, recent
  tasks, **user preferences** (preferred language, type hints, frameworks,
  styles extracted via pattern matching). Injected into the worker's prompt.

### Safety valve

| Condizione | Azione |
|---|---|
| RAM > 95% | Pause dispatch, auto-resume |
| Free disk < 1 GB | Pause and block new writes |
| CPU temp > 90 °C | Thermal pause |
| GPU temp > 95 °C | Thermal pause |
| CPU load > 95% for 60 s | Pause to avoid thrashing |
| 10 consecutive failures | Task in `stuck` state |
| Crash dell'orchestratore | Watchdog riavvia il processo |
| 3 tool call identiche | Circuit breaker: pivot obbligato |
| Project/ > 500 MB | Disk quota: write_file rifiutato |
| SIGTERM | Save state, unload models, clean exit |

---

## Requisiti e installazione

- Linux (testato su Kubuntu/Ubuntu; qualsiasi distro con Python 3.11+)
- Python 3.11+ (per `tomllib` nella standard library)
- Ollama installato e funzionante
- 8 GB di RAM minimo consigliato (testato su 32 GB RAM)
- GPU NVIDIA opzionale (testato su GTX 1050 Mobile 4 GB VRAM) per accelerazione LLM
- PyQt6 (opzionale, solo per la GUI)
- bubblewrap ≥ 0.11 (per il sandbox)
- git (backup e sincronizzazione)

### Modelli Ollama

```bash
# Orchestratore (circa 400 MB)
ollama pull qwen2.5:0.5b

# Planner (circa 2.2 GB)
ollama pull phi3:mini

# Worker coding (circa 1 GB)
ollama pull qwen2.5-coder:1.5b

# Worker coding base (GPU, ~2 GB) — task concreti e deterministici
ollama pull qwen2.5-coder:3b

# Heavy per complessità alta (MoE, ~18 GB, CPU-only) — variante locale MIO_qwen3-coder:30b-cpu8k
ollama pull qwen3-coder:30b

# Fallback/big coding (9B, ~6.6 GB) — variante locale mimo-v2.6-8k
ollama pull mimo-v2.6:9b
ollama create mimo-v2.6-8k -f ModelFiles/Modelfile-mimo-v2.6-8k

# Worker general (circa 1 GB)
ollama pull qwen2.5:1.5b

# Embedding (circa 274 MB)
ollama pull nomic-embed-text

# Decision model (circa 4.5 GB) — per task generici
ollama pull tev1:4b
```

> Con 4 GB di VRAM (GPU) la regola è: il modello deve occupare **non più di circa 2,5 GB** in VRAM, perché servono memoria per il contesto (KV cache) e overhead. Sulla macchina di test (32 GB RAM / GTX 1050 Mobile 4 GB VRAM) il modello `qwen2.5-coder:3b` in Q4_K_M pesa circa 2 GB e sta nei limiti.
>
> Per far convivere il modello leggero (RAM) e il pesante (GPU), `byte-swarm.sh` imposta:
> - `OLLAMA_MAX_LOADED_MODELS=1` — un solo modello in memoria alla volta
> - `OLLAMA_KEEP_ALIVE=300` — scarica il modello dopo 5 min di inattività
>
> Verifica con `ollama ps` quanto va in GPU e quanto in CPU: se un modello è "x% CPU", sta sforando la VRAM e la velocità crolla.

```
Router (qwen2.5:0.5b, RAM)  →  Routing per complessità  →  Verifica (gate statici + runtime)
                                ├─ semplice/media → Coder 3B Q4_K_M (GPU) · 10/10 suite T1–T10
                                └─ alta (keyword o impatto ≥2 file) → MIO_qwen3-coder:30b-cpu8k (heavy)
                                        ↓ heavy non installato: fallback automatico sul 3B
        task comunque fallito → worker_general (RAM) come secondo tentativo
```

Il routing (`CORE/routing.py`) combina le parole del task con l'**impatto
reale** calcolato sul grafo del code_map (simboli citati → file toccati e
profondità delle dipendenze): un refactoring che tocca più file va
automaticamente al heavy, il resto resta sul 3B. I due coder sono della
stessa famiglia e sbagliano in modo simile, quindi per la diversità si può
aggiungere un modello di un'altra famiglia (es. `deepseek-coder:1.3b`).

> Il tab **Modelli** nella GUI può auto-selezionare i modelli migliori per il
> tuo hardware con un clic (pulsante "Auto-Select"). Puoi anche eseguire un
> benchmark completo con `python -m CORE.benchmark`.

---

```bash
git clone https://github.com/wildlux/byte-swarmy.git
cd byte-swarmy
./setup.sh
```

`setup.sh` verifica e, con conferma esplicita, installa:

- Python, pip, git, Ollama e bubblewrap;
- virtualenv `.venv/` con pip funzionante;
- dipendenze Python: `PyQt6`, `tomli-w`, `rapidfuzz`, `mcp`, `httpx`,
  `httpx-sse`, `uvicorn`, `starlette`;
- modelli Ollama necessari (chiede prima di scaricarli);
- directory di lavoro: `state/`, `logs/`, `tasks/`, `project/`, `backups/`.

Per un'installazione riproducibile (versioni esatte), è disponibile
`requirements-lock.txt` generato con `pip freeze` dal venv di riferimento:
`pip install -r requirements-lock.txt`. Regenerare il lock dopo ogni
aggiornamento delle dipendenze.

---

### Profilo energetico prima dei test pesanti

Scegli il profilo **prima** di partire e non cambiarlo a metà test:

| Profilo | Dissipazione | Quando usarlo |
|---|---|---|
| **Risparmio energia** | minima, picchi più bassi | default per run live e test lunghi |
| **Bilanciato** | media | suite offline quando i tempi contano |
| **Prestazioni** | massima | mai per test lunghi |

Il profilo energetico **non sostituisce** il gate: la temperatura
`0 < T <= 60 °C` resta obbligatoria per la live. Per una serie D2 usa lo
stesso profilo in tutte e 3 le run, altrimenti i risultati non sono
confrontabili.

### Gestione termica (leva cpupower — P3-9)

Il limite termico duro del progetto è **60 °C** (ventole al max come
prerequisito di ogni run LLM; QLoRA solo a macchina fredda). Per i run
lunghi è possibile limitare la frequenza della CPU con `cpupower`:

```bash
# Cap temporaneo (es. 2.0 GHz) per un run lungo
sudo cpupower frequency-set -u 2000MHz

# Ripristino al massimo
sudo cpupower frequency-set -u 3500MHz   # adatta al tuo CPU
```

Verifica lo stato attuale:

```bash
cpupower frequency-info | grep -i "current\|max"
```

`cpupower` richiede `linux-cpupower` (Debian/Ubuntu:
`sudo apt install linux-cpupower`) e privilegi root. Non è automatizzato
dal watchdog: è una leva manuale, documentata qui, da usare solo quando il
run è lungo e si vuole margine termico.

Il watchdog (`SAFETY/watchdog.py`) gestisce già il backoff escalato
(1→2→4→…→60s) su crash consecutivi e l'allerta dopo 5 riavvii.

### Avvio completo

```bash
./byte-swarm.sh start
```

Avvia l'orchestratore (supervisore/watchdog) e la GUI. La GUI principale è `byte_swarmy_gui_3_original.py` (anche via `Byteswarmy.desktop`). `GUI.control_center` resta disponibile come backup.

Comandi utili:

```bash
./byte-swarm.sh gui       # Solo GUI
./byte-swarm.sh status    # Stato
./byte-swarm.sh stop      # Arresto
./byte-swarm.sh restart   # Riavvio
```

> Nota: `avvia.sh`/`ferma.sh` sono deprecati; usare `byte-swarm.sh`.

### Stato e arresto

```bash
./byte-swarmy status
./ferma.sh
```

### Primo task di verifica

Avvia la GUI e scrivi nella **Quick Command Bar** in cima al tab "Coda Task":

```
crea funzione fattoriale in python
```

L'Intent Router classifica la richiesta (IT), crea il task e l'orchestratore lo
esegue. Guarda il **Live Activity Panel** a destra: vedrai i token apparire in
tempo reale mentre il worker genera il codice, più l'indicatore `🎚️ LLM Tuned`
che mostra il profilo termico attivo.

---

## Utilizzo

### CLI

```bash
# Avvio e arresto
byte-swarmy start              # Orchestratore in background
byte-swarmy stop               # Arresto con SIGTERM
byte-swarmy gui                # Avvia la GUI
byte-swarmy status             # PID, coda, ultimo campione termico

# Coda task
byte-swarmy queue list
byte-swarmy queue add <title> [desc]
byte-swarmy queue add-generic <title> [desc]   # Scomposto dal decision model
byte-swarmy queue reset <id>                   # Riporta il task a pending
byte-swarmy queue cleanup                      # Elimina i task completati

# Timestral
byte-swarmy thermal            # Ultimo campione (CPU + GPU)
byte-swarmy thermal history    # Storico recente

# Model selector e benchmark
python -m CORE.model_selector           # Mostra raccomandazioni
python -m CORE.model_selector --apply   # Applica al config.toml
python -m CORE.benchmark                # Benchmark tutti i modelli
python -m CORE.benchmark --model qwen2.5-coder:1.5b  # Solo uno

# Codice prodotto
byte-swarmy honey              # Elenca project/
byte-swarmy honey log          # git log di project/

# Log e configurazione
byte-swarmy logs               # Tail del log (Ctrl+C per uscire)
byte-swarmy config edit        # Apre CONFIG/config.toml in $EDITOR

# MCP
byte-swarmy mcp start          # Avvia il server MCP di esempio
byte-swarmy mcp list           # Elenca i server MCP configurati

# Varie
byte-swarmy version
byte-swarmy help
```

Alias disponibile: `bswarm`.

### GUI Control Center

```bash
./avvia.sh --gui
```

**Layout Zero-Click** (nessun QTabWidget):

- **Top Bar (fissa)**: pallino stato orchestratore (● attivo / ○ fermo), label modello attivo, temperatura CPU/GPU colorate (verde/arancio/rosso), pulsante toggle orchestatore (▶ / ■), pulsante tema (◐).
- **Body (espandibile)**: `QSplitter` orizzontale: sinistra (peso 1) tabella coda task; destra (peso 2) log pane read-only con scrolling automatico.
- **Bottom Bar (fissa)**: `QLineEdit` per prompt (+ Invia) → pre-flight validation via `QProcess` → `CORE/preflight_cli.py` (mai bloccante). I parametri invalidi mostrano `needs_revision` a schermo; validi accodano il task e svuotano l'input.

**Menu Hamburger (☰)**: le funzioni avanzate (MCP Servers, Modelli, Config, Timestral, Logs, Test & Sandbox) sono nel menu a tendina ☰ in alto a sinistra, ogni entry apre una finestra modale riutilizzando i vecchi widget.
La voce di stato del pulsante Orchestratore è colorata: **verde quando avviato**, rosso quando fermo (aggiornata anche al click, prima del refresh periodico).

**Pre-Flight Validation**: ogni prompt passa per `CORE/preflight_cli.py` che interroga `DecisionValidator`: gate deterministico (0 token LLM) + decision model opzionale. Se invalido → `needs_revision` + feedback SQLite.

**Refresh automatico**: coda task aggiornata ogni 2 secondi via `TaskQueueModel` (QAbstractTableModel su SQLite). Temperature CPU/GPU e modello attivo aggiornati sullo stesso ciclo.

**Theme**: QSS theme system con light e dark. Toggle con pulsante ◐ o `Ctrl+Shift+T`.

**Token Git via environment**: i token per il push dall'app (pannello Impostazioni → remote GitHub/GitLab) vanno nella env precedentemente `export`:

```bash
export BSWARM_GITHUB_TOKEN="ghp_…"   # remote type "github"
export BSWARM_GITLAB_TOKEN="glpat-…"  # remote type "gitlab"
```

La env var ha **priorità** su qualunque token salvato in `CONFIG/settings.json`. I file `CONFIG/settings.json`, `actors.json`, `scheduled_tasks.json`, … sono in `.gitignore` e non finiscono nei commit (`./sync.sh`/auto-sync li esclude).

**Cronistoria chat**: accessibile da ☰ → Cronologia chat, mostra gli ultimi 20 task completati.

Le vecchie "7 tab" (Coda Task, Modelli, MCP Servers, Logs, Timestral, Config, Test & Sandbox) sono ora dialogo non bloccante.

### Novità GUI recenti (sessione corrente)

- **Barra "Lavori e compiti" (sidebar sinistra)**: pulsante toggle ☑ "Seleziona/deseleziona tutti" a destra (accanto a 🔄 ➕ 🗑️ 🧹), per selezionare rapidamente tutte le checkbox dei task in lista.
- **Plancia di controllo**: triangolo "arrotola" (▾/▸) allineato in alto a destra; header più compatto e spazio vuoto rimosso sopra il contenuto → più spazio per i menù rettangoli (card) sottostanti.
- **Zoom reale**: i pulsanti `[-][%][+][↻]` in basso a destra cambiano davvero i font dell'interfaccia (rileggono e riscalano i `font-size` hard-coded in px/pt degli stylesheet inline e del QSS finestra, da base 100%, senza drift). Etichetta percentuale live (`100%` → `120%`). Scorciatoie `Ctrl++` / `Ctrl+−` / `Ctrl+0` (anche con focus su un campo di testo). Il livello zoom si salva in `CONFIG/settings.json` e viene ripristinato all'avvio; i pannelli aperti dopo uno zoom vengono scalati automaticamente entro ~1,5 s.
- **QSplitter verticale** tra file tree ("Archivio progetto") e lista task ("Lavori e compiti"): divisibile a metà di default, ridimensionabile trascinando, dimensioni persistenti in `state/splitter_vertical_state.json`.
- **Usabilità plancia**: badge con testo bianco su colore solido (contrasto leggibile, es. "Security", "Pipeline", "Scheduler"), badge a dimensione fissa, titoli troncati con puntini di sospensione + tooltip, tooltip sui valori CPU/GPU (2.1G = cache KV, 65% = RAM, 800M = bus/VRAM), filtro categorie "Tutte le categorie" accanto alla ricerca globale, barra di avanzamento "Pronto" e vuota a riposo, larghezza minima del pannello sinistro che si adegua allo zoom e barra di scorrimento visibile sull'area card.
- **Correzione valori CPU/GPU**: `kv`/`mem`/`bus` erano segnaposto hardcoded identici per entrambi i box (2.1G, 65%, 800M). Ora mostrano valori reali: RAM % da `/proc/meminfo`, memoria GPU % e frequenza da `nvidia-smi`, cache KV stimata dal contesto del modello caricato. Mostrano `-` quando il dato non è disponibile.
- **"Seleziona/deseleziona tutti" corretto**: il glifo del pulsante era invertito (☑ con lista vuota). Ora ☐ = nessuno selezionato, ☑ = tutti selezionati, e il click applica lo stato coerente.
- **Archivio progetto — ordinamento**: click su **Name** ordina alfabeticamente (A→Z, secondo click Z→A, cartelle e file mescolati); click sull'icona **📄** ordina per tipologia di file e raggruppa le cartelle (secondo click inverte: prima i file, poi le cartelle).
- **Dettaglio task — due colonne**: a sinistra metadati, descrizione, ultimo errore e log di debug; a destra **Risultato** e **Progetti / Codice prodotto**. Click sul nome di un file → anteprima del codice effettivo, con pulsante ▶ Esegui.
- **Etichette con colore**: pallini colorati nel menu contestuale, nelle impostazioni, nel completer `#` e nel sotto-menu colori rapidi; rinomina/elimina/colore per ogni etichetta.
- **Rinomina etichetta**: pulsante **✏️ Rinomina** aggiunto accanto a **🎨 Cambia colore** e **🗑️ Elimina** in Impostazioni e nel menu contestuale del completer `#`; il vecchio nome viene aggiornato anche nei task.
- **Plancia — sezione "Skill"**: pannello per vedere e attivare/disattivare le skill del repo (`.opencode/skill/`), con stato persistito in `state/skills_enabled.json`.
- **Codice morto**: skill `.opencode/skill/codice-morto/` + tool `find_dead_code(path='.')` (AST deterministico, **solo report**); i candidati vanno verificati con `find_references` prima di qualsiasi rimozione.
- **Fedeltà API**: `api_lookup(module, symbol, strict=True)` restituisce la firma reale e blocca se il simbolo non esiste; `tools/validate_refs.py` confronta `# Versione:` e `# Firma:` dei cheat sheet con il pacchetto installato.
- **Refactoring meccanico**: skill `.opencode/skill/refactoring-mecc/` + `rename_symbol(old, new)` in anteprima (default); `apply=True` scrive con snapshot in `state/refactor_snapshots/`, `restore_snapshot(id)` fa il rollback.
- **W011**: `tools/lint_style.py` segnala i segnali di sezione header collegati senza `setSectionsClickable(True)` (il bug dell'Archivio); test Qt con fixture `qapp` condivisa e offscreen.

### 💬 Chat — banco di prova modelli (locale + cloud)

Nella Plancia c'è una sezione collassabile **💬 Chat - Test modelli**.
Serve a confrontare i modelli su prompt reali senza toccare la pipeline.

| Funzione | Dettaglio |
|---|---|
| **Sorgente** | 📌 Ollama locale, ⚡ Groq, ✨ Google AI Studio (Gemini), 🌐 OpenRouter (`:free`) |
| **Modelli** | elenco decorato da `GUI/actors_panel.py` (📌 locale / 🌍 cloud / ⬇ scaricabile + capability + note d'uso) |
| **Tools on/off** | checkbox sui tool di `CORE/tools.py`; le firme selezionate vengono iniettate nel system prompt |
| **Skill on/off** | checkbox sulle skill di `.opencode/skill/`; il corpo (troncato) viene iniettato come contesto |
| **Auto-skill** | attivo di default: le parole chiave nel prompt aggiungono da sole le skill pertinenti (max 4); altre keyword in `state/auto_skill_keywords.json` (esempio: `RAG/DOCS/auto_skill_keywords.example.json`) |
| **Auto-tool** | attivo di default: le parole chiave aggiungono da sole le firme dei tool pertinenti (max 4); altre keyword in `state/auto_tool_keywords.json` (esempio: `RAG/DOCS/auto_tool_keywords.example.json`) |
| **Persistenza** | `state/chat_tools_skills.json` (gitignored) |
| **Chiave API** | pulsante **🔑 Incolla chiave API** → dialog mascherato (`EchoMode.Password`) → `state/cloud_api.json` con permessi `0600`, fuori da git |
| **Variabili d'ambiente** | `.env.example` elenca le chiavi supportate; copia in `.env` (gitignored) e carica con `set -a; source .env; set +a` (nessun dotenv automatico) |
| **Errori** | il body HTTP reale del provider viene mostrato a schermo (`HTTP 403: error code: 1010`, `HTTP 402/410: …`), non un generico "HTTP error" |

> La Chat **non esegue** i tool: li descrive nel prompt per misurare quanto il
> modello ne comprende l'uso. La pipeline dei worker resta invariata e solo
> Ollama-based.

**Sicurezza delle chiavi**: la chiave API non viene mai scritta in file
tracciati, non viene mostrata a schermo e non compare nei log. Ordine di
risoluzione: variabile d'ambiente del provider → `state/cloud_api.json`.
Il remote git è configurato **senza token nell'URL** (le credenziali stanno nel
credential helper dell'utente, fuori dal repo).

**Test cloud completato**: Groq rispondeva `403 Cloudflare 1010` perché
Cloudflare blocca lo User-Agent predefinito di `urllib`. Il client ora invia
`User-Agent: byte-swarmy/0.3.34` e `Accept: application/json`. Verifica live:
11 modelli Groq disponibili, `qwen/qwen3.8-27b` ha risposto in **0,78 s**
(nessuna GPU locale coinvolta).

### Swarm commands (istantanei, no LLM)

| Comando | Effetto |
|---------|---------|
| `swarm status` | Stato completo dello swarm (coda, modelli, timestral) |
| `lista task` | Lista di tutti i task in coda |
| `mostra log` | Ultimi 30 log (esclusi timestral) |
| `pause swarm` | Mette in pausa lo swarm |
| `riprendi swarm` | Riprende lo swarm |
| `ispeziona memoria` | Mostra memoria agenti |
| `cancella task` | Cancella task pending |
| `run audit` | Audit del progetto (file, linee) |

### Execute tasks (deterministici, no LLM)

I task con `type=execute` (es. "Compila ed esegui l'applicazione") vengono
gestiti deterministicamente dall'Execute Handler senza invocare alcun LLM.
Il parser estrae comandi `gcc`, `python`, `make` dalla descrizione e li esegue
via `run_bash` nel sandbox.

### GitHub sync

Push è **manuale solo**. I worker non possono modificare remote o push.

```bash
scripts/dev/sync.sh "descrizione delle modifiche"
scripts/dev/sync.sh --pull
scripts/dev/sync.sh --status
scripts/dev/sync.sh --log
```

---

## Weight Lab (LLM locali)

Laboratorio integrato per creare/migliorare LLM locali con la ricetta
**dataset → QLoRA/LoRA → merge → GGUF Q4_K_M → nuovo tag Ollama** (senza
sovrascrivere il modello originale). Comprende generatore dataset, training,
merge, export con guardia sul tag base, eval harness/extra, smoke CLI reale via
`ollama run` e report before/after.

```bash
.venv/bin/python -m tools.weight_lab --help
.venv/bin/python -m tools.weight_lab report \
  --before tools/weight_lab/results/eval_qwen2.5_1.5b_baseline.json \
  --after  tools/weight_lab/results/eval_qwen2.5_1.5b-edit_edit.json
.venv/bin/python -m tools.weight_lab smoke --model qwen2.5:1.5b-edit
```

Risultati reali registrati: harness 6 casi `qwen2.5:1.5b` 3/6 →
`qwen2.5:1.5b-edit` 5/6; extra held-out 12 task 3/12 → 6/12; controllo
conversione `baseconv` 3/6. Lo smoke CLI `ollama run` conferma però i limiti:
`reverse`, somme grandi e `25^25` restano sbagliati (anche per l'originale) e
la run CLI è non deterministica. Dettagli, ricetta, comandi e limiti onesti:
**[RAG/DOCS/WEIGHT_LAB.md](RAG/DOCS/WEIGHT_LAB.md)**.

---

## Sicurezza

> **Regola 0 — la difesa è sempre attiva.**
> Ogni task è trattato come potenzialmente ostile (prompt injection). La policy
> di sicurezza è applicata nel codice a ogni chiamata di tool e **non può essere
> disattivata** da configurazione, prompt, task MCP o output del modello.

BYTE-SWARMY esegue codice generato da LLM piccoli con i permessi dell'utente che
avvia l'orchestratore. Le protezioni incluse bloccano i comandi più pericolosi,
ma **non sostituiscono un isolamento di sistema**:

- `run_bash` non usa una shell: allowlist, blacklist e path confinati in `project/`;
- sandbox bubblewrap: filesystem isolato, rete bloccata, PID/user namespace separati;
- escape `/etc` bloccato (`--tmpfs /etc` + `--remount-ro`);
- `git push` / `pull` / `remote add|remove` sono disabilitati per i worker;
- ambiente sanificato (niente token, `SSH_AUTH_SOCK`, `HOME` reale);
- limiti di CPU, memoria, dimensione file e timeout sul process group;
- quota disco su `project/` (500 MB default);
- task MCP ricostruiti da zero e URL limitati a `http`/`https`;
- audit log con rotazione in `logs/security.log`;
- AST scanner: blocca `eval`, `exec`, `pickle` prima del sandbox;
- anti-escape guardrail: blocca artefatti `\"`, `//` e righe duplicate nei file generati;
- segreti: `tools/security_scan.py` cerca token/API key nei file **tracciati** e
  credenziali nell'URL dei remote git; le chiavi API stanno in `state/`
  (gitignored, `0600`) o in variabili d'ambiente, mai nel codice.

`[security] enabled = false` in `config.toml` viene **ignorato** e registrato
come `CRITICAL`: il flag esiste solo per retrocompatibilità.

Per dati reali è necessario aggiungere l'isolamento di sistema (utente dedicato,
cgroup, firewall):

```bash
scripts/setup/hardening.sh                  # diagnostica, nessuna modifica
sudo scripts/setup/hardening.sh --all       # utente byteswarmy + cgroup + firewall
```

Dettagli, modello di minaccia, rischi residui e rollback:
**[RAG/DOCS/SECURITY.md](RAG/DOCS/SECURITY.md)**.

Verifica della policy:

```bash
python -m pytest tests/ -v            # 1220 test raccolti: security, sandbox, escape-gate, intent, execute, decision-feedback, correction, thermal-gate, repo-hygiene, scheduler, GUI offscreen (+ E2E live con skip)
tail -f logs/security.log
```

---

| Livello | Comportamento |
|---|---|
| **Comandi** | `run_bash` tokenizza, rifiuta metacaratteri shell, allowlist + blacklist, `shell=False`. |
| **Path** | Solo path relativi a `project/`; blocco path assoluti, `..`, `~`, symlink escape, file sensibili. |
| **Sandbox** | bubblewrap: isolated filesystem, blocked network, separate PID/user namespaces, `--cap-drop ALL`, `--disable-userns`, `--remount-ro /etc` (escape blocked). |
| **AST** | `write_file` passa per `ast_scanner.py` che blocca `eval`, `exec`, `pickle`, ecc. |
| **Anti-escape** | `detect_artifacts` blocca `\"`, `//` C-style, righe duplicate, syntax error. |
| **Git** | local `status`, `log`, `diff`, `branch`, `merge`, `commit`; push/pull/remote disabled. |
| **Ambiente** | sandbox `HOME`; token, SSH sockets, cloud vars removed. |
| **Risorse** | CPU, memory, open files, file size, core dump limits; process group timeout. |
| **Disco** | Quota 500 MB su `project/` verificata prima di ogni `write_file`. |
| **External input** | MCP tasks rebuilt from scratch, fields with max length, URLs `http`/`https` only. |
| **Audit** | Every allowed/blocked/timed-out command logged in `logs/security.log`. |
| **Exception** | `CORE/exception_handler.py` classifica errori con retry policy e backoff. |

---

## Struttura del progetto

```
byte-swarmy/
├── CORE/                    # Motori: orchestrator, tools, sandbox, memory,
│   │                          ollama_client, model_selector, mcp_client,
│   │                          persistent_memory, ast_scanner, constants,
│   │                          execute_handler, llm_tuner, benchmark,
│   │                          exception_handler, state_recovery,
│   │                          decision_feedback, correction
│   ├── orchestrator.py      # Orchestratore, Planner, Worker, Auditor
│   ├── tools.py             # ToolSet: 64 tools, sandboxed execution
│   ├── sandbox.py           # bubblewrap builder
│   ├── memory.py            # AgentMemory: short/working/long_term
│   ├── memory_provider.py   # SQLite event sourcing
│   ├── ollama_client.py     # ModelClient + call_streaming()
│   ├── model_selector.py    # Algoritmo 0–100 per ruolo
│   ├── persistent_memory.py # Memoria cross-task + extract_preferences()
│   ├── ast_scanner.py       # AST gate + anti-escape guardrail
│   ├── execute_handler.py   # Handler deterministico per type=execute
│   ├── decision_feedback.py # Pre-flight + feedback SQLite (T1)
│   ├── correction.py        # Prompt di correzione post-errore (T2)
│   ├── preflight_cli.py     # CLI per pre-flight dalla GUI (QProcess)
│   ├── llm_tuner.py         # 4 profili termici per parametri LLM
│   ├── benchmark.py         # Suite benchmark modelli (3 test)
│   ├── exception_handler.py # Policy centralizzata gestione errori
│   ├── state_recovery.py    # Ripristino stato worker da event store
│   ├── mcp_client.py        # MCP client over SSE
│   └── constants.py
├── INTENT/                  # Router multilingue + metrics
│   ├── router.py            # IT/EN/ZH classification (rapidfuzz)
│   ├── intents.json         # 29 intent, 331 trigger
│   ├── bridge.py            # Bridge router ↔ GUI/orchestratore
│   └── metrics.py           # Metriche Ollama + KV cache dinamica
├── SAFETY/                  # security.py + watchdog
│   ├── security.py          # Policy centrale (audit, allowlist, ./binari)
│   ├── security_checks.py   # Check isolamento + safe mode
│   └── watchdog.py          # Supervisore crash-recovery
├── MONITORING/              # Timestral + predittivo
│   ├── thermal_manager.py   # CPU + GPU monitoring + advice.json
│   ├── predictive.py        # EMA + regressione lineare
│   ├── system_monitor.py
│   └── lifecycle_manager.py
├── GUI/                     # PyQt6 Control Center
│   ├── control_center.py      # Nuova interfaccia modulare (plancia, card, pannelli)
│   ├── task_queue.py          # I/O coda task e configurazione MCP
│   └── theme/               # QSS theme system (light.qss, dark.qss, theme.py)
├── CONFIG/                  # config.toml + config locale (gitignored)
├── tests/                   # 1220 test raccolti: security, sandbox, escape-gate,
│   │                        #   intent, execute, decision-feedback, correction,
│   │                        #   thermal-gate, repo-hygiene, scheduler, GUI offscreen
│   ├── test_security.py     # security
│   ├── test_sandbox.py      # sandbox bwrap
│   ├── test_repo_hygiene.py # igiene repo
│   ├── test_e2e.py          # E2E reale (skip senza Ollama)
│   └── run_tests.py         # Runner JSON per GUI
├── data/                    # Runtime (gitignored): log, state, tasks, backups
│   ├── logs/                # Log applicativo, JSONL, audit, watchdog
│   ├── state/               # Stato persistente (memoria, metriche, snapshot)
│   ├── tasks/               # queue.db (SQLite) + mirror JSON
│   └── backups/             # tar.gz snapshots (ultimi 7)
├── project/                 # Codice prodotto dai worker (sandboxed, gitignored)
├── tools/                   # Tool operativi (repo_map, lint, security, eval)
│   └── weight_lab/          # Weight Lab: QLoRA/merge/GGUF/eval/smoke CLI
├── scripts/                 # Setup, hardening, sync, migrazioni
├── RAG/DOCS/                    # Architettura, operations, report, IMPLEMENTED
├── SKILLS/                  # Skill Python/PyQt per i worker
├── main.py                  # CLI entry point
├── byte-swarm.sh            # CLI launcher (alias: bswarm)
├── avvia.sh / ferma.sh      # Wrapper di compatibilità (usati da bswarm.sh)
├── AGENT.md / todo.md       # Regole agenti + stato corrente
├── Dockerfile / docker-compose.yml
├── requirements.txt         # Dipendenze complete (GUI + RE)
└── TOOLS/                   # Strumenti ordinati per categoria (maiuscolo)
    └── REVERSE_ENGINEERING/ # Setup RE: requirements_re.txt + setup_re_tools.sh
```

> `data/` è la cartella runtime reale. In root, `logs/`, `state/`, `tasks/` e
> `backups/` sono symlink per-install a `data/*` (gitignored): il codice può
> continuare a usare i path storici.

**Regola delle cartelle**: i contenitori di primo livello sono sempre in
MAIUSCOLO (`CORE/`, `GUI/`, `CONFIG/`, `TOOLS/`, `SAFETY/`, `INTENT/`) e ogni
categoria ha **una sola** cartella, senza refusi né duplicati. Un nuovo strumento
va nella cartella di categoria esistente, non in una nuova. La stessa regola è
in `AGENT.md` (#11) così vale anche per gli agenti.

---

## Sviluppo e test

### Test suite (1220 test raccolti)

```bash
source .venv/bin/activate
python -m pytest tests/ -v
deactivate
```

Covers:

- **27 security** — comandi distruttivi, pipe, redirect, path traversal,
  symlink escapes, git push/pull/remote, sanitised environment, prompt injection;
- **22 sandbox** — bubblewrap isolation, `/etc` escape blocked, network blocked,
  write-outside-project blocked, 11 self-test subtests;
- **3 escape-gate** — anti-escape guardrail: syntax error, C-style comment,
  duplicated lines, JSON error;
- **6 intent** — multilingual routing IT/EN/ZH, swarm command detection,
  localisation;
- **9 execute-handler** — parsing comandi, compilazione reale gcc, fallimento,
  troncamento output, E2E senza LLM;
- **7 decision-feedback** — SQLite persistenza, gate deterministico zero token,
  decision model adapter, prompt truncation;
- **7 correction-loop** — path sanitization, frame limit, retry count ≤ 3,
  4° fallimento definitivo, update_prompt, set_status;
- **6 thermal-gatekeeper** — isteresi, soglie CPU/GPU, pausa/ripresa coda,
  idempotenza, esclusione task completati.

### Static checks

```bash
python -m py_compile CORE/*.py INTENT/*.py SAFETY/*.py MONITORING/*.py GUI/*.py
bash -n avvia.sh ferma.sh sync.sh setup.sh scripts/setup/hardening.sh
git diff --check
```

### Dotfile di configurazione

| File | Effetto |
|---|---|
| `.editorconfig` | UTF-8, LF, indent 4 spazi (2 per YAML/JSON/TOML), nessun trailing whitespace, max 100 colonne — uguale a `tools/lint_style.py` |
| `.gitattributes` | fine riga LF normalizzati, binari esclusi dal diff, SVG generato e lock file marcati `linguist-generated` |
| `.env.example` | elenca le variabili d'ambiente lette dal codice (chiavi cloud + toggle debug/sandbox); `.env` resta gitignored |

### Model selector e benchmark

```bash
python -m CORE.model_selector           # raccomandazioni
python -m CORE.model_selector --apply   # applica al config
python -m CORE.benchmark                # benchmark tutti i modelli
python -m CORE.benchmark --model qwen2.5-coder:1.5b  # solo uno
```

---

## Limiti noti e troubleshooting

- **Un solo modello caricato alla volta**: rotation è esplicita (vincolo 4 GB VRAM su GTX 1050 Mobile).
- **Worker sequenziali**: nessun parallelismo, un task alla volta.
- **Contesto limitato** (3072 token, ridotto a 1536 quando caldo): i task grandi vengono scomposti.
- **Output LLM limitato** (512 token/step, 6 step max, ridotti quando caldo): file grandi richiedono più task.
- **Modelli 1.5 B–4 B**: efficaci su task discreti, poco affidabili su architetture complesse.
- **TDD relaxed**: il check TDD è warning-only (i modelli piccoli struggle col test-first).
- **Nessun sandbox di kernel**: l'isolamento completo richiede system hardening.

---

| Sintomo | Causa probabile | Soluzione |
|---|---|---|
| `ModuleNotFoundError: PyQt6` | Dipendenze GUI assenti | `./setup.sh` o `pip install -r GUI/requirements_gui.txt` |
| `ModuleNotFoundError: rapidfuzz` | Router intenti non installato | `pip install rapidfuzz` |
| `ModuleNotFoundError: mcp` | Dipendenze MCP assenti | `pip install mcp httpx httpx-sse` |
| Orchestratore non parte | Virtualenv non attivo | `source .venv/bin/activate` |
| Status "fermato" dopo l'avvio | Subprocess terminato | Controlla `logs/byte-swarmy.log` |
| `RAM pressure: 94%` | Troppa RAM usata | Chiudi app pesanti, o alza `swap_threshold` a 0.95 |
| Task sempre `stuck` | Prompt troppo complesso | Spezza il task o usa un Generic task |
| KV cache enorme | Modello con tanti layer (es. phi3) | Usa modello più piccolo (qwen2.5-coder:1.5b) |
| GPU troppo calda (> 90°C) | Timestral pausa | LLM Tuner riduce parametri automaticamente |
| `./hello_world` bloccato | Allowlist non aggiornata | Verifica `security.py` ha il check `./` |
| `tomli_w non installato` | Writer TOML mancante | `pip install tomli-w` |
| Push: `Authentication failed` | Token errato o scaduto | Crea un nuovo PAT su GitHub |
| Comando bloccato da `run_bash` | Policy di sicurezza attiva | Leggi il messaggio: indica il motivo e l'alternativa |

---

## Compatibilità, contribuire e licenza

- **OS:** Linux (testato su Kubuntu/Ubuntu). Su Windows/macOS disattiva Timestral.
- **Python:** 3.11+ per `tomllib`; su 3.10 installa `tomli`.
- **RAM:** 8 GB minimo consigliato (testato su 32 GB).
- **GPU:** NVIDIA opzionale (testata GTX 1050 Mobile 4 GB VRAM).
- **Ollama:** qualsiasi versione recente.
- **bubblewrap:** ≥ 0.11 (per `--disable-userns`).
- **GUI:** PyQt6 con wheel disponibili per Python 3.14.

---

Il progetto è pensato per essere esteso. Le aree più aperte (vedi `todo.md`):

- MCP E2E testing;
- USB protocol parser e differential analysis;
- unificazione coda GUI→SQLite (FM14).

Prima di proporre una modifica, verifica che rispetti il vincolo del progetto:
*"gira in locale senza cloud, anche su hardware limitato?"*

Per modifiche che toccano la sicurezza, aggiorna anche `SECURITY.md` e la suite
`tests/test_security.py`.

---

Rilasciato sotto licenza MIT. Vedi [LICENSE](LICENSE).

---

- [Ollama](https://ollama.com) per l'esecuzione locale dei modelli
- [PyQt6](https://www.riverbankcomputing.com/software/pyq/) per la GUI
- [MCP](https://modelcontextprotocol.io) per il protocollo di distribuzione task
- [bubblewrap](https://github.com/containers/bubblewrap) per il sandbox
- [rapidfuzz](https://github.com/maxbachmann/RapidFuzz) per il fuzzy matching
- I modelli decisionali di [Together AI](https://www.together.ai/),
  [Bespoke Labs](https://www.bespoke.co/), [Cloudflare](https://www.cloudflare.com/),
  [Perplexity](https://www.perplexity.ai/), [Strands Agents](https://strandsagents.com/)
  e [Convai](https://convai.com/)

---

**BYTE-SWARMY v0.3.31**

```
/ˈbaɪt ˈswɔːrmi/  ·  "BYTE SWOR-mee"
```

> *"The swarm works. You think elsewhere."*

