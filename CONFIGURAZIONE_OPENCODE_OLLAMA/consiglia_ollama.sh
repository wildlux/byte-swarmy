#!/usr/bin/env bash
# Diagnosi + calcoli + consigli OpenCode <-> Ollama (OFFLINE, sola lettura).
# Non modifica nulla: stampa i comandi da applicare in un secondo momento.
# Uso:
#   ./consiglia_ollama.sh
#   ./consiglia_ollama.sh --modello qwen2.5-coder:3b --ctx 8192
set -u
CONF="${HOME}/.config/opencode/opencode.json"
URL="${OLLAMA_HOST:-http://127.0.0.1:11434}"
MODELLO=""
CTX=""
while [ $# -gt 0 ]; do
  case "$1" in
    --modello) MODELLO="${2:-}"; shift 2 ;;
    --ctx) CTX="${2:-}"; shift 2 ;;
    -h|--help) echo "Uso: $0 [--modello NOME --ctx N]"; exit 0 ;;
    *) echo "Opzione sconosciuta: $1"; exit 2 ;;
  esac
done

python3 - "$CONF" "$URL" "$MODELLO" "$CTX" <<'PY'
import json, os, shutil, subprocess, sys, urllib.request, urllib.error

conf_path, url, only_model, only_ctx = sys.argv[1:5]
GB = 1024 ** 3


def get_json(path, data=None, timeout=3):
    req = urllib.request.Request(
        url + path,
        data=json.dumps(data).encode() if data is not None else None,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def sh(cmd):
    try:
        return subprocess.check_output(cmd, shell=True, text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        return ""


def temperature():
    out = sh("sensors 2>/dev/null | awk '/Package id 0:/ {print $4}'")
    return out.replace("+", "").replace("°C", "") or "n/d"


def hw():
    cpu = sh("lscpu | awk -F: '/Model name/{gsub(/^ +/,\"\",$2); print $2}'")
    cores = sh("nproc")
    ram = sh("free -b | awk '/Mem:/{print $2}'")
    vram = sh("nvidia-smi --query-gpu=memory.total,memory.free --format=csv,noheader,nounits 2>/dev/null")
    return cpu, cores, (int(ram) / GB if ram.isdigit() else 0), vram


def tags():
    return get_json("/api/tags").get("models", [])


def show(name):
    return get_json("/api/show", {"model": name})


def kv_bytes_per_token(info):
    mi = info.get("model_info", {})
    arch = mi.get("general.architecture", "")
    L = mi.get(f"{arch}.block_count", 0)
    nh = mi.get(f"{arch}.attention.head_count", 0)
    nkv = mi.get(f"{arch}.attention.head_count_kv", 0)
    emb = mi.get(f"{arch}.embedding_length", 0)
    if not all([L, nh, nkv, emb]) or nh == 0:
        return 0
    # K + V, fp16 (2 byte), head_dim = emb / nh
    return 2 * L * nkv * (emb // nh) * 2


def calc(name, ctx, model_size, info):
    kv = kv_bytes_per_token(info)
    w_gb = model_size / GB
    kv_gb = kv * ctx / GB
    tot = (w_gb + kv_gb) * 1.05
    return w_gb, kv_gb, tot


print("=" * 72)
print("DIAGNOSI OPENCODE + OLLAMA (sola lettura, nessuna modifica)")
print("=" * 72)
cpu, cores, ram_gb, vram_str = hw()
print(f"CPU   : {cpu} ({cores} thread)")
print(f"RAM   : {ram_gb:.1f} GiB")
print(f"GPU   : {vram_str.replace(',', ' / ') + ' MiB (totale / libera)' if vram_str else 'nessuna NVIDIA'}")
print(f"Temp  : {temperature()} C  (se >60 C: NON avviare inference pesanti)")
if sh("systemctl is-active ollama") == "active":
    print("Ollama: servizio attivo")
else:
    print("Ollama: servizio NON attivo (avvia: sudo systemctl start ollama)")

try:
    installed = tags()
    names = [m["name"] for m in installed]
    sizes = {m["name"]: m.get("size", 0) for m in installed}
    print(f"API   : /api/tags OK -> {len(names)} modelli installati")
except Exception as e:
    print(f"API   : ERRORE {url} -> {e}")
    sys.exit(1)

if os.path.exists(conf_path):
    cfg = json.load(open(conf_path))
    declared = sorted(cfg.get("provider", {}).get("ollama", {}).get("models", {})) or \
               sorted(cfg.get("providers", {}).get("ollama", {}).get("models", {}))
    base = cfg.get("model", "n/d")
    title = cfg.get("agents", {}).get("title", {}).get("model", "n/d")
    extrabody = sum(1 for v in cfg.get("provider", {}).get("ollama", {}).get("models", {}).values()
                    if "extraBody" in v)
    print(f"Config: {conf_path}")
    print(f"  modello principale : {base}")
    print(f"  modello titoli     : {title}")
    print(f"  modelli dichiarati : {len(declared)} | con extraBody (V2 lo ignora): {extrabody}")
else:
    declared, base, title = [], "n/d", "n/d"
    print(f"Config: {conf_path} NON TROVATO")

print("\n" + "=" * 72)
print("PERCHE' NON FUNZIONA (cause verificabili)")
print("=" * 72)
if declared:
    # Ollama risolve il tag :latest, quindi 'foo' e 'foo:latest' sono lo stesso modello
    inst_norm = {n[:-7] if n.endswith(":latest") else n for n in names}
    missing = [d for d in declared if d not in names and d not in inst_norm]
    hidden = sorted(set(names) - set(declared) - {d + ":latest" for d in declared})
    print(f"1) Config V1 'provider.ollama' con {len(declared)} modelli fissi: OpenCode V2 non fa")
    print(f"   discovery automatica e vede SOLO quelli, non tutti i {len(names)} installati.")
    print(f"   Dichiarati ma NON installati ({len(missing)}) -> errore 404 model not found:")
    for m in missing:
        print(f"     - ollama/{m}")
    print(f"   Installati ma INVISIBILI in OpenCode ({len(hidden)}), es.: {', '.join(hidden[:6])} ...")
if extrabody:
    print(f"2) 'extraBody' non e' un campo OpenCode V2: viene scartato (verifica: opencode debug config).")
    print("   num_ctx/think vanno messi nel Modelfile Ollama oppure in 'body' V2.")
if title.startswith("opencode/"):
    print(f"3) I titoli usano '{title}' (modello built-in, non locale): per offline pieno")
    print("   aggiungi agents.title.model = ollama/<tuo-modello-locale>.")
print("4) OpenCode invia max_tokens fino a 32000 (vedi log): sui modelli locali limita")
print("   'limit.output' a 1024-2048, altrimenti generazioni lunghissime e memoria alta.")
print("5) GTX 1050 = 4 GB: qualsiasi modello >3,5 GB (pesi+KV) finisce in CPU ->")
print("   primo token lento (minuti) e temperatura alta. Il collo e' VRAM/termico, non Ollama.")

print("\n" + "=" * 72)
print("CALCOLI VRAM / CONTEXT (pesi reali Ollama + KV cache fp16)")
print("=" * 72)
print("Formula: totale = (pesi_GB + 2*layer*head_kv*head_dim*ctx*2B) * 1,05")
if vram_str:
    vram_free = int(vram_str.split(",")[1].strip()) / 1024
else:
    vram_free = 0
print(f"VRAM libera rilevata: {vram_free:.2f} GiB\n")


def row(name, ctx):
    try:
        info = show(name)
    except Exception as e:
        print(f"  {name:<32} ERRORE /api/show: {e}")
        return
    w, kv, tot = calc(name, ctx, sizes.get(name, 0), info)
    if vram_free and tot <= vram_free * 0.9:
        verdict = "GPU OK (veloce)"
    elif ram_gb and tot <= ram_gb * 0.6:
        verdict = "CPU (lento, gate termico)"
    else:
        verdict = "TROPPO GRANDE"
    print(f"  {name:<32} ctx={ctx:<6} pesi={w:5.2f}G KV={kv:5.2f}G tot={tot:5.2f}G  {verdict}")


if only_model:
    if only_model not in names:
        # prova risoluzione :latest
        if only_model + ":latest" in names:
            only_model += ":latest"
        else:
            print(f"Modello '{only_model}' NON installato. Installati: {', '.join(names)}")
            sys.exit(2)
    row(only_model, int(only_ctx) if only_ctx.isdigit() else 8192)
else:
    scelti = [
        ("qwen2.5:1.5b", 2048),
        ("qwen2.5-coder:3b", 8192),
        ("qwen2.5-coder:3b-16k", 16384),
        ("qwen3.5-16k:latest", 8192),
        ("qwen2.5-coder:7b", 8192),
        ("mimo-v2.6-8k:latest", 8192),
        ("MIO_qwen3-coder:30b-cpu8k", 8192),
    ]
    for n, c in scelti:
        if n in names:
            row(n, c)
    print("\n  Per un altro modello: ./consiglia_ollama.sh --modello NOME --ctx 8192")

print("\n" + "=" * 72)
print("CONSIGLI OFFLINE PER QUESTA MACCHINA (4 GB VRAM / 4 core / 31 GiB RAM)")
print("=" * 72)
print("  VELOCE (GPU)  : qwen2.5-coder:3b   num_ctx=8192, temp 0.2, think=false")
print("  LEGGERO (GPU) : qwen2.5:1.5b       num_ctx=2048, temp 0.1 (orchestratore/titoli)")
print("  CONTESTO LUNGO: qwen2.5-coder:3b-16k num_ctx=16384 (solo se serve, piu' KV)")
print("  PIU' CAPACE   : mimo-v2.6-8k / qwen2.5-coder:7b -> CPU, num_ctx=4096-8192,")
print("                  timeout 600s, 1 runner per volta, temperatura <=52 C prima di partire")
print("  EVITARE LIVE  : 30B/40B (18-25 GB) su 4 core -> primo token >240s, ~60+ C")
print("  EMBEDDING     : nomic-embed-text (274 MB, resta su GPU)")

print("\n" + "=" * 72)
print("COMANDI DA APPLICARE IN UN SECONDO MOMENTO (NON ESEGUITI)")
print("=" * 72)
print("# 1) Verifica che Ollama risponda")
print("curl -s http://127.0.0.1:11434/api/tags | head -c 200")
print()
print("# 2) Fissa il contesto nel Modelfile (modo piu' affidabile, indipendente da OpenCode)")
print("ollama show qwen2.5-coder:3b --modelfile > /tmp/opencode/Modelfile.coder3b")
print('echo "PARAMETER num_ctx 8192" >> /tmp/opencode/Modelfile.coder3b')
print("ollama create mio-coder-3b-8k -f /tmp/opencode/Modelfile.coder3b")
print("opencode models ollama   # deve mostrare mio-coder-3b-8k")
print()
print("# 3) Sostituisci in ~/.config/opencode/opencode.json il blocco V1")
print('#    "provider": {...} con la forma V2 "providers" (senza mappa models:')
print("#    OpenCode scopre in automatico tutti i modelli con capability completion):")
print(json.dumps({
    "$schema": "https://opencode.ai/config.json",
    "model": "ollama/mio-coder-3b-8k",
    "providers": {
        "ollama": {
            "settings": {"baseURL": "http://127.0.0.1:11434/v1"}
        }
    },
    "agents": {"title": {"model": "ollama/qwen2.5:1.5b"}}
}, indent=2))
print("#    Opzionale, solo se vuoi limitare output/think su un modello:")
print('    "models": {"mio-coder-3b-8k": {"limit": {"context": 8192, "output": 2048}, "body": {"think": false}}}')
print()
print("# 4) Dopo la modifica: /reload (o riavvia OpenCode), poi /models e scegli ollama/mio-coder-3b-8k")
print("# 5) Controllo: opencode models ollama   (deve elencare ~24 modelli, non 17)")
print("=" * 72)
PY
