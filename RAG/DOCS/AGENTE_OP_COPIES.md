# Note AGENTE_OP_* : copie modelli Ollama + integrazione OpenCode

Data: 2026-12-24
Script: `tools/crea_agenti_op.py` (commit `1495f73`, spostato in `tools/`)

## Cosa è successo

1. **Copie create**: per ogni modello LLM installato su Ollama (18 totali; 2 non-LLM saltati:
   `nomic-embed-text:latest`, `tev1:0.8b`) è stata creata una copia con prefisso
   `AGENTE_OP_<nome>` tramite `/api/create` (`from` = modello sorgente, parametro
   `num_ctx` calcolato dinamicamente).
2. **Hardwar rilevato automaticamente**: RAM 31.23 GB, VRAM 4.00 GB (GTX 1050).
3. **Config OpenCode aggiornata** (`~/.config/opencode/opencode.json`):
   - `model` e `agents.title.model` puntano a `ollama/AGENTE_OP_qwen2.5:1.5b`
     (la copia più piccola, 0.92 GB).
   - `provider.ollama.models` ora elenca solo le 16 copie reali (nessun id fantasma).
   - `opencode models ollama` elenca le 16 copie `AGENTE_OP_*`.

## Copie create (16)

| originale | copia | num_ctx |
|---|---|---|
| `qwen3.6:35b` | `AGENTE_OP_qwen3.6:35b` | 262144 |
| `flint-1.1:40b-a2b` | `AGENTE_OP_flint-1.1:40b-a2b` | 262144 |
| `nemotron-3.5-lightning:latest` | `AGENTE_OP_nemotron-3.5-lightning:latest` | 524288 |
| `mimo-v2.6:latest` | `AGENTE_OP_mimo-v2.6:latest` | 262144 |
| `deepseek-r1:14b` | `AGENTE_OP_deepseek-r1:14b` | 131072 |
| `deepseek-r1:32b` | `AGENTE_OP_deepseek-r1:32b` | 131072 |
| `bonsai-2:27b` | `AGENTE_OP_bonsai-2:27b` | 262144 |
| `qwen3.8:27b` | `AGENTE_OP_qwen3.8:27b` | 262144 |
| `qwen2.5-coder:7b` | `AGENTE_OP_qwen2.5-coder:7b` | 32768 |
| `qwen2.5-coder:3b-16k` | `AGENTE_OP_qwen2.5-coder:3b-16k` | 32768 |
| `qwen3-coder:30b` | `AGENTE_OP_qwen3-coder:30b` | 262144 |
| `nemotron3:latest` | `AGENTE_OP_nemotron3:latest` | 131072 |
| `qwen3.8:latest` | `AGENTE_OP_qwen3.8:latest` | 262144 |
| `qwen2.5:1.5b` | `AGENTE_OP_qwen2.5:1.5b` | 32768 |
| `fableforge-ai/nexus-security:latest` | `AGENTE_OP_fableforge-ai-nexus-security:latest` | 32768 |
| `hf.co/hwpoison89/gemma-1B-LinuxCLI-GGUF:BF16` | `AGENTE_OP_hf.co-hwpoison89-gemma-1B-LinuxCLI-GGUF:BF16` | 32768 |

Nota: il `num_ctx` inviato nelle creazioni non è riflesso nei metadati di questo
istanza Ollama (mock v0.40.25); i `limit.context` del config usano i valori calcolati.

Nota 2026-12-25: corretto il typo `AGENTO_OP_qwen2.5:1.5b` → `AGENTE_OP_qwen2.5:1.5b`
in `~/.config/opencode/opencode.json` (`model` e `agents.title.model`) e in questo
documento; verificati 16/16 modelli del config presenti in `/api/tags`.
`AGENTE_OP_nemotron3:latest` (33B Q4, ~27,6 GB) su 31 GB RAM + GTX 1050 4 GB gira
~4,4 tok/s: con contesti lunghi (70k token) ogni step supera i 5 minuti e il client
chiude la connessione (`POST /v1/chat/completions` → 500). Usare modelli piccoli o
sessioni brevi.

Vedi anche `CONFIGURAZIONE_OPENCODE_OLLAMA/consiglia_ollama.sh` per la diagnosi
OpenCode <-> Ollama (sola lettura).
