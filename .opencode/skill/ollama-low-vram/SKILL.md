---
name: ollama-low-vram
description: "Avvio/configurazione LLM locali Ollama su hardware low-VRAM (es. 4GB) con 32GB RAM: diagnostica, num_ctx, rotazione 1 modello, no parallelismo, verifica token/s. Usa per lentezza/spill CPU-GPU."
---

# Ollama low-VRAM (4GB) — avvio sano

## Quando usarla
- Modelli lenti, `ollama ps` mostra CPU/GPU mix (spill), VRAM quasi piena.
- Macchina tipo: 32GB RAM, GPU 4GB (es. GTX 1050), Ollama locale.

## Regole
- **1 modello pesante alla volta** (rotazione). `OLLAMA_NUM_PARALLEL=1` (default) / non aumentare.
- Non scaricare modelli nuovi senza richiesta.
- Non disattivare gate termico.
- ByteSwarmy: rispetta routing/num_ctx per-modello in `CONFIG/config.toml`.

## Diagnostica (prima, senza modifiche)
```bash
ollama ps
free -h && swapon --show
nvidia-smi --query-gpu=name,memory.total,memory.used,temperature.gpu,utilization.gpu --format=csv
sensors | head -20
ollama --version
systemctl show ollama --property=Environment
```
Controlla config progetto:
```bash
cd /home/wildlux/Documents/byte-swarmy
grep -n "num_ctx\|keep_alive" CONFIG/config.toml | head -20
```

## Impostazioni consigliate (GTX 1050 4GB)
- Modello 30B Q4: `num_ctx 4096-8192` (a 65K spill sicuro). Obiettivo: **100% GPU** o quasi.
- Modelli 3B/4B: 8k-32k ok (verificare VRAM).
- `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_KV_CACHE_TYPE=q8_0`.
- Evitare `OLLAMA_CONTEXT_LENGTH` globale troppo alto; preferire `num_ctx` per richiesta/modello.

## Fix spill (provato)
Se `ollama ps` mostra `37%/63% CPU/GPU` e ctx alto:
1. Abbassa ctx (8192) e verifica.
2. Misura prima/dopo:
```bash
ollama ps
ollama run --verbose <model> "Scrivi solo una funzione Python def add(a,b): return a+b. Nient'altro."
```
Guardare: `PROCESSOR`, `eval rate`, `prompt eval rate`.

## Benchmark API (controllato)
```bash
python3 - <<'PY'
import json,time,urllib.request
payload={"model":"qwen3-coder:30b","prompt":"Scrivi solo una funzione Python def add(a,b): return a+b. Nient'altro.","stream":False,"options":{"num_ctx":8192,"temperature":0}}
r=json.loads(urllib.request.urlopen(urllib.request.Request('http://localhost:11434/api/generate',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'}),timeout=300).read())
print('eval_tps=', round(r.get('eval_count',0)/(r.get('eval_duration',1)/1e9),2))
print('prompt_tps=', round(r.get('prompt_eval_count',0)/(r.get('prompt_eval_duration',1)/1e9),2))
PY
```

## Output atteso
- Report: prima/dopo (%GPU, ctx, VRAM, eval tok/s, prompt tok/s).
- Non cambiare routing byte-swarmy.
