---
name: add-model
description: "Aggiungere/configurare un modello in byte-swarmy (config.toml, role worker_coder/judge, Ollama/endpoint) con verifica. Usa quando si integra un nuovo modello."
---

# Add model (byte-swarmy)

## Passi
1. Identifica modello (nome Ollama/tag, dimensione, ruolo: worker_coder/judge/altro) e vincoli HW/termici.
2. Aggiorna `CONFIG/config.toml` (o config usata): entry modello, parametri (temperature, max_tokens), timeout; non cambiare soglie gate.
3. Verifica disponibilità: `ollama list` / endpoint; registra nome esatto.
4. Smoke test deterministico: chiamata minima via `CORE/ollama_client.py`/script esistente; poi run mirato eval (`tools/run_eval.py --only-case ...`) con gate termico.
5. Misura prima/dopo (pass, tentativi, errori) e aggiorna `RAG/DOCS/TEST_D2_ATTEMPTS.md` / `todo.md` solo con evidenza.

## Regole
- Non dichiarare "migliore" senza A/B o misura.
- Non cambiare scoring/casi/marker.
- Se modello grande: rispettare gate termico e runner singolo.
