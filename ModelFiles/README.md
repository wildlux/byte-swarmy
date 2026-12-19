# ModelFiles — varianti Ollama per Byte-Swarmy

Ogni file qui dentro è un Modelfile che crea una variante di un modello
Ollama con parametri fissi ottimizzati per l'hardware di destinazione.

## Come usarli

```bash
# Dalla root del progetto:
ollama create <nome-modello> -f ./ModelFiles/<file>

# Esempi:
ollama create qwen3-8k -f ./ModelFiles/Modelfile
ollama create qwen3.5-4k-gpu -f ./ModelFiles/Modelfile-qwen4k
```

## Varianti disponibili

| File | Base | num_ctx | num_gpu | Note |
|---|---|---|---|---|
| `Modelfile` | qwen3:8b | 8192 | auto | Batch 512, 4 thread. Per compiti generali. |
| `Modelfile-qwen4k` | qwen3.5-4k | 4096 | 256 (tutto su GPU) | Forza GPU, disattiva thinking. Per hardware 4 GB VRAM. |
| `Modelfile-qwen3coder30b` | qwen3-coder:30b | 32768 | auto | Temperature 0.2 (coding). 30B MoE: lento su 4 GB VRAM; in OpenCode limitare il contesto a 16k (`limit.context`). |
| `Modelfile-qwen25coder3b-16k` | qwen2.5-coder:3b | 16384 | auto | Temperature 0.2 (coding). 3B veloce su GPU 4 GB (~27 tok/s); per OpenCode `limit.context` 16k. |

## Aggiungere una nuova variante

1. Manuale: crea un file `Modelfile-<nome>` in questa cartella (vedi esempi).
2. Automatico: `python tools/sync_modelfiles.py --dry-run` mostra i modelli
   senza variante; `python tools/sync_modelfiles.py` genera `Modelfile-auto-*`
   per ognuno; `python tools/sync_modelfiles.py --create` li registra in Ollama.
3. Registra con `ollama create <nome> -f ./ModelFiles/Modelfile-<nome>`.
4. Aggiorna la tabella sopra.
5. Aggiungi il modello al blocco `models` in `~/.config/opencode/opencode.json`.

## Note

- I parametri sono **fissi**: non vengono modificati a runtime. Ogni variante è un modello a sé.
- Non committare modelli scaricati (`.ollama/`): solo i Modelfile (testo) vanno nel repo.
- Per hardware con più VRAM, crea varianti con `num_ctx` più alto (es. 16384, 32768).
- In OpenCode V2 imposta il budget con `limit.context` e il `num_ctx` reale nel Modelfile: `extraBody` non fa parte dello schema di configurazione V2.
