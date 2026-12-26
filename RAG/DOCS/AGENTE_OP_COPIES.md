# Note AGENTE_OP_* : copie modelli Ollama + integrazione OpenCode

Data: 2026-12-24 (aggiornato 2026-12-25)
Script: `tools/crea_agenti_op.py`

## Stato 2026-12-24

1. **Copie create**: per ogni modello LLM installato su Ollama (18 totali; 2 non-LLM saltati:
   `nomic-embed-text:latest`, `tev1:0.8b`) è stata creata una copia con prefisso
   `AGENTE_OP_<nome>` tramite `/api/create` (`from` = modello sorgente, parametro
   `num_ctx` calcolato dinamicamente).
2. **Hardware rilevato automaticamente**: RAM 31.23 GB, VRAM 4.00 GB (GTX 1050).
3. **Config OpenCode aggiornata** (`~/.config/opencode/opencode.json`):
   - `model` e `agents.title.model` puntano a `ollama/AGENTE_OP_qwen2.5:1.5b`
     (la copia più piccola, 0.92 GB).

## Aggiornamento 2026-12-25 — calcolo num_ctx e copie allineate

- **Causa**: `compute_ctx` usava una stima fissa da 10 KiB/token, non applicava
  l'overhead CPU ×1,2 e non leggeva l'architettura reale; produceva contesti
  assurdi (fino a 524288 token).
- **Fix**: `tools/crea_agenti_op.py` ora chiama
  `CORE.context_budget.evaluate_context_fit` con i metadati reali da `/api/show`
  (pesi, `block_count`, `head_count_kv`, contesto nativo), margini RAM/VRAM e
  overhead CPU ×1,2. Cap pratico `DEFAULT_MAX_CTX = 16384` (override con
  `--max-ctx`). Aggiunta `--update-existing` per ricreare le copie esistenti.
- **Copie ricreate**: 19 copie `AGENTE_OP_*` (16 aggiornate + 3 nuove:
  `AGENTE_OP_MIO_qwen3-coder:30b-cpu8k`, `AGENTE_OP_mimo-v2.6-8k:latest`,
  `AGENTE_OP_mimo-v2.6-24k:latest`) con
  `python3 tools/crea_agenti_op.py --update-existing` (exit 0).
- **Verifica**: `/api/show` mostra `num_ctx` reale nelle 19/19 copie:
  16384 per 17 copie, 4096 per le due nemotron.
- **Config OpenCode**: aggiornata con le 19 copie e `limit.context` allineato a
  `/api/show`; backup `opencode.json.bak-20261225-2328`. `model` e
  `agents.title.model` restano `ollama/AGENTE_OP_qwen2.5:1.5b`.
- **Nota**: il vecchio commento "num_ctx non riflesso nei metadati" era errato:
  `/api/show` espone i parametri del modello (es. `num_ctx 16384`).

## Copie attuali (19)

| originale | copia | num_ctx |
|---|---|---|
| `MIO_qwen3-coder:30b-cpu8k` | `AGENTE_OP_MIO_qwen3-coder:30b-cpu8k` | 16384 |
| `bonsai-2:27b` | `AGENTE_OP_bonsai-2:27b` | 16384 |
| `deepseek-r1:14b` | `AGENTE_OP_deepseek-r1:14b` | 16384 |
| `deepseek-r1:32b` | `AGENTE_OP_deepseek-r1:32b` | 16384 |
| `fableforge-ai/nexus-security:latest` | `AGENTE_OP_fableforge-ai-nexus-security:latest` | 16384 |
| `flint-1.1:40b-a2b` | `AGENTE_OP_flint-1.1:40b-a2b` | 16384 |
| `hf.co/hwpoison89/gemma-1B-LinuxCLI-GGUF:BF16` | `AGENTE_OP_hf.co-hwpoison89-gemma-1B-LinuxCLI-GGUF:BF16` | 16384 |
| `mimo-v2.6-24k:latest` | `AGENTE_OP_mimo-v2.6-24k:latest` | 16384 |
| `mimo-v2.6-8k:latest` | `AGENTE_OP_mimo-v2.6-8k:latest` | 16384 |
| `mimo-v2.6:latest` | `AGENTE_OP_mimo-v2.6:latest` | 16384 |
| `nemotron-3.5-lightning:latest` | `AGENTE_OP_nemotron-3.5-lightning:latest` | 4096 |
| `nemotron3:latest` | `AGENTE_OP_nemotron3:latest` | 4096 |
| `qwen2.5-coder:3b-16k` | `AGENTE_OP_qwen2.5-coder:3b-16k` | 16384 |
| `qwen2.5-coder:7b` | `AGENTE_OP_qwen2.5-coder:7b` | 16384 |
| `qwen2.5:1.5b` | `AGENTE_OP_qwen2.5:1.5b` | 16384 |
| `qwen3-coder:30b` | `AGENTE_OP_qwen3-coder:30b` | 16384 |
| `qwen3.6:35b` | `AGENTE_OP_qwen3.6:35b` | 16384 |
| `qwen3.8:27b` | `AGENTE_OP_qwen3.8:27b` | 16384 |
| `qwen3.8:latest` | `AGENTE_OP_qwen3.8:latest` | 16384 |

## Limiti hardware (31,23 GB RAM, GTX 1050 4 GB)

- `nemotron3:latest` (25,74 GB di pesi): a 31,23 GB RAM `max_feasible=0`;
  nemmeno il contesto minimo entra. **Non usarlo su questa macchina**.
- `nemotron-3.5-lightning:latest` (23,68 GB): `max_feasible=5120`, nessun fit
  a 8k. La copia è fissata a 4096; **non usarlo per sessioni live**.
- I modelli pesanti (≥16 GB) stanno solo in RAM/CPU: lenti e ad alto rischio
  timeout/termico. Per l'uso live restano i modelli piccoli (≤2,5 GB in VRAM).
- `AGENTE_OP_nemotron3:latest` (33B Q4): già osservato in loop di tool-call a
  4,4 tok/s con contesto 70k → richiesta chiusa dal client a 5 min e HTTP 500.

## Note storiche

- 2026-12-25: corretto il typo `AGENTO_OP_qwen2.5:1.5b` → `AGENTE_OP_qwen2.5:1.5b`
  in `~/.config/opencode/opencode.json` (`model` e `agents.title.model`) e in questo
  documento; verificati i modelli del config presenti in `/api/tags`.

Vedi anche `CONFIGURAZIONE_OPENCODE_OLLAMA/consiglia_ollama.sh` per la diagnosi
OpenCode <-> Ollama (sola lettura).
