# 🧠 A/B memoria / contesto (E4)

## Run live 2026-12-22 — INCONCLUSIVE

Evidenza grezza: `data/state/memory_ab_live.json` (gitignored). Dettaglio nel bench: `RAG/DOCS/BENCH.md`.

- **Modello**: `worker_coder` (`qwen2.5-coder:3b`), `max_tokens=96`.
- **Retriever**: `RepoDocsRetriever` reale, 1811 chunk, `top_k=3`.
- **Chiamate**: 20/20 (10 task × 2 bracci), `complete=true`, `aborted=false`, sessione 12:30:21–12:35:06 locali (11:30:21–11:35:06 UTC).
- **Gate termico**: tutti i 20 campioni `before_call` accettati sono < 56 °C (max 55.0 °C); 21 campioni pre-call caldi scartati in cooldown; `temp_before_c=41.0`, picco post-call `82.0 °C`, `temp_after_c=82.0`; nessun campione ≥ 90 °C.

| Braccio | Passati | Totale | Tasso |
|---|---:|---:|---:|
| `with_context` | 5 | 10 | 0.50 |
| `without_context` | 2 | 10 | 0.20 |

Delta: **+0.30** — verdetto live: **INCONCLUSIVE**. Le soglie pre-registrate richiedono `with >= 0.60` E `delta >= 0.20`: il delta è sopra soglia ma `with_context` resta sotto 0.60. Nessuna decisione mantieni/riduci/dismetti e nessun radar alzato; serve più campione.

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

**Caveat di scoring**: `check_answer` è substring lowercase sul task set congelato (non modificato dopo il run). Alcuni fail sono lessicali (es. `mem-01` risponde "mutabili/immutabili" mentre l'atteso è `mutabilita`; `mem-08` risponde "Feedback Corpus" mentre l'atteso è `feedback_corpus`). Restano FAIL, nessun re-scoring post-hoc.

---

## Dry-run harness (snapshot, solver finto — NON è un verdetto reale)

**Modalità**: DRY-RUN (solver finto — NON è un verdetto reale) — task set `5e6051bfc33d` (10 task congelati).

**Gate termico**: N/A (dry-run) — il dry-run non usa LLM; il runner live `tools/run_memory_ab_live.py` richiede coretemp fresco < 56 °C prima del run e di ogni chiamata (cooldown), stop pericolo ≥ 90 °C. `fan_verified.json` è storico, non clear permanente.

| Soglia (fissata prima del live) | Valore |
|---|---:|
| with-context minimo | 0.60 |
| delta minimo (with − without) | 0.20 |
| GO / NO-GO / INCONCLUSIVE | GO / NO-GO / INCONCLUSIVE |

| Braccio | Passati | Totale | Tasso |
|---|---:|---:|---:|
| `with_context` | 8 | 10 | 0.80 |
| `without_context` | 0 | 10 | 0.00 |

Delta: **0.80** — verdetto harness (simulato): **GO**.

| Task | Braccio | Contesto (char) | Esito |
|---|---|---:|---|
| `mem-01` | `with_context` | 53 | ✅ |
| `mem-02` | `with_context` | 47 | ✅ |
| `mem-03` | `with_context` | 50 | ✅ |
| `mem-04` | `with_context` | 61 | ✅ |
| `mem-05` | `with_context` | 56 | ✅ |
| `mem-06` | `with_context` | 54 | ✅ |
| `mem-07` | `with_context` | 53 | ✅ |
| `mem-08` | `with_context` | 58 | ✅ |
| `mem-09` | `with_context` | 27 | ❌ |
| `mem-10` | `with_context` | 27 | ❌ |
| `mem-01` | `without_context` | 0 | ❌ |
| `mem-02` | `without_context` | 0 | ❌ |
| `mem-03` | `without_context` | 0 | ❌ |
| `mem-04` | `without_context` | 0 | ❌ |
| `mem-05` | `without_context` | 0 | ❌ |
| `mem-06` | `without_context` | 0 | ❌ |
| `mem-07` | `without_context` | 0 | ❌ |
| `mem-08` | `without_context` | 0 | ❌ |
| `mem-09` | `without_context` | 0 | ❌ |
| `mem-10` | `without_context` | 0 | ❌ |

⚠️ Il dry-run valida solo l'harness: il verdetto sull'impatto reale della memoria arriva dal runner live `tools/run_memory_ab_live.py` sui 10 task (esito registrato in `RAG/DOCS/BENCH.md`). Non usare questi numeri per alzare l'asse Memoria/contesto del radar.
