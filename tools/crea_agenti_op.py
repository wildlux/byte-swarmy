#!/usr/bin/env python3
"""tools/crea_agenti_op.py — Crea una copia (AGENTE_OP_<nome>) di ogni modello LLM installato su Ollama.

Pipeline:
  1. Rileva RAM totale e VRAM dalla macchina (CORE.hardware_detector,
     con fallback manuale: /proc/meminfo + nvidia-smi).
  2. Elenca i modelli da /api/tags (endpoint Ollama).
  3. Per ogni modello LLM (capabilities include "completion"):
     salta le copie già esistenti (prefix AGENTE_OP_) e calcola un
     num_ctx sostenibile:
       - i pesi del modello (size) che non entrano nella VRAM
         vanno in RAM;
       - la RAM residua (totale - pesi - overhead 2 GB) finanzia
         la KV cache (stima 10 KiB/token, 20 per F16);
       - il ctx arrotondato per eccesso alla potenza di 2 e limitato
         al contesto nativo del modello (details.context_length).
  4. Crea la copia via /api/create con "from" (modello sorgente) e
     il parametro num_ctx calcolato.

Uso:
    python3 tools/crea_agenti_op.py [--dry-run] [--max-ctx N] [--host URL]
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

# Root del progetto (per importare CORE.hardware_detector).
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

PREFIX = "AGENTE_OP_"
MIN_CTX = 4096
OVERHEAD_GB = 2.0

# Stima conservativa della KV cache per token (KiB). F16 -> 20, altrimenti 10.
KV_KIB_PER_TOKEN = 10


# ───────────────────────────── hardware detection ─────────────────────────────

def _ram_from_proc() -> float:
    """RAM totale in GB da /proc/meminfo (fallback)."""
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("MemTotal:"):
                kb = int(line.split()[1])
                return kb / (1024 ** 2)
    except Exception:
        pass
    return 0.0


def _vram_from_nvidia_smi() -> float:
    """VRAM totale in GB da nvidia-smi (fallback)."""
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader"],
            text=True, stderr=subprocess.DEVNULL, timeout=5)
        m = re.search(r"([\d.]+)\s*(MiB|GiB|KB|MB)", out)
        if not m:
            return 0.0
        val = float(m.group(1))
        unit = m.group(2)
        factor = {"MiB": 1.0 / 1024, "GiB": 1.0,
                  "KB": 1.0 / (1000 * 1024), "MB": 1.0 / 1000}[unit]
        return val * factor
    except Exception:
        return 0.0


def detect_ram_vram() -> tuple[float, float]:
    """Rileva RAM totale (GB) e VRAM (GB) dal PC."""
    try:
        from CORE.hardware_detector import get_profile
        profile = get_profile()
        ram = float(getattr(profile, "ram_total_gb", 0.0) or 0.0)
        vram = float(getattr(profile, "vram_total_gb", 0.0) or 0.0)
        if ram > 0 and vram > 0:
            return ram, vram
    except Exception:
        pass
    return _ram_from_proc(), _vram_from_nvidia_smi()


# ───────────────────────────── Ollama HTTP helpers ─────────────────────────────

def http_json(url: str, payload: dict | None = None, timeout: float = 10.0):
    """GET/POST JSON su Ollama (stdlib urllib)."""
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data else {}
    req = urllib.request.Request(
        url, data=data, headers=headers,
        method="POST" if data is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def list_models(host: str) -> list[dict]:
    """Elenca i modelli da /api/tags."""
    data = http_json(f"{host}/api/tags", timeout=5.0)
    return list(data.get("models", []))


def norm_model(entry: dict) -> dict:
    """Normalizza un modello /api/tags nel formato interno."""
    details = entry.get("details") or {}
    caps = entry.get("capabilities") or []
    try:
        native_ctx = int(details.get("context_length") or 0)
    except (TypeError, ValueError):
        native_ctx = 0
    try:
        size_bytes = int(entry.get("size") or 0)
    except (TypeError, ValueError):
        size_bytes = 0
    return {
        "name": str(entry.get("name", "")),
        "size_bytes": size_bytes,
        "quantization": str(details.get("quantization_level", "") or ""),
        "native_ctx": native_ctx,
        "is_llm": "completion" in caps,
    }


# ───────────────────────────── num_ctx computation ─────────────────────────────

def sanitize_name(name: str) -> str:
    """Sanitizza un nome modello per essere un valido nome Ollama."""
    return re.sub(r"[^a-zA-Z0-9._:-]", "-", name)


def compute_ctx(model: dict, ram_gb: float, vram_gb: float,
                 max_ctx: int | None = None) -> int:
    """Calcola un num_ctx sostenibile per il modello.

    I pesi che non entrano nella VRAM vanno in RAM; la RAM residua
    (totale - pesi - overhead) finanzia la KV cache.
    """
    size_gb = model["size_bytes"] / (1024 ** 3)
    kv_kib = 20 if model["quantization"] == "F16" else KV_KIB_PER_TOKEN
    ram_weights = max(0.0, size_gb - vram_gb)
    ram_kv_avail = ram_gb - ram_weights - OVERHEAD_GB
    if ram_kv_avail <= 0:
        return MIN_CTX
    tokens = int(ram_kv_avail * (1024 ** 3) / (kv_kib * 1024))
    if tokens <= 0:
        return MIN_CTX
    # Arrotonda per eccesso alla potenza di 2 inferiore.
    ctx = 1 << (tokens.bit_length() - 1)
    if model["native_ctx"]:
        ctx = min(ctx, model["native_ctx"])
    ctx = max(MIN_CTX, ctx)
    if max_ctx is not None:
        ctx = min(ctx, max_ctx)
    return int(ctx)


def build_plan(models: list[dict], ram_gb: float, vram_gb: float,
               max_ctx: int | None = None) -> list[dict]:
    """Pianifica le copie da creare (esclude già esistenti e non-LLM)."""
    existing = {m["name"] for m in models}
    plan = []
    for m in models:
        if m["name"].startswith(PREFIX):
            continue  # già una copia
        if not m["is_llm"]:
            continue  # non è un LLM (es. embedding/decision)
        new_name = PREFIX + sanitize_name(m["name"])
        if new_name in existing:
            continue
        plan.append({
            "orig": m["name"],
            "new": new_name,
            "ctx": compute_ctx(m, ram_gb, vram_gb, max_ctx),
            "size_gb": round(m["size_bytes"] / (1024 ** 3), 2),
            "native_ctx": m["native_ctx"],
            "quantization": m["quantization"],
        })
    return plan


# ───────────────────────────── creazione copie ─────────────────────────────

def create_copy(host: str, base_name: str, new_name: str, ctx: int) -> bool:
    """Crea la copia via /api/create ("from" + parametro num_ctx)."""
    payload = {"model": new_name, "from": base_name,
               "parameters": {"num_ctx": int(ctx)}}
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{host}/api/create", data=data,
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60.0) as resp:
            text = resp.read().decode("utf-8")
    except Exception as exc:
        print(f"  [ERRORE] {new_name}: {exc}", file=sys.stderr)
        return False
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and obj.get("error"):
            print(f"  [ERRORE] {new_name}: {obj['error']}", file=sys.stderr)
            return False
    return True


# ───────────────────────────── main ─────────────────────────────

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Crea copie AGENTE_OP_<nome> di ogni modello LLM installato su Ollama.")
    parser.add_argument("--dry-run", action="store_true",
                        help="mostra il piano senza creare nulla")
    parser.add_argument("--max-ctx", type=int, default=None,
                        help="limite massimo di num_ctx (default: nessun limite oltre contesto nativo)")
    parser.add_argument("--host", default="http://127.0.0.1:11434",
                        help="host Ollama (default: http://127.0.0.1:11434)")
    args = parser.parse_args(argv)

    ram_gb, vram_gb = detect_ram_vram()
    print(f"RAM totale: {ram_gb:.2f} GB")
    print(f"VRAM rilevata: {vram_gb:.2f} GB")
    print()

    try:
        entries = list_models(args.host)
    except Exception as exc:
        print(f"ERRORE: impossibile contattare Ollama: {exc}", file=sys.stderr)
        return 1
    models = [norm_model(e) for e in entries]

    plan = build_plan(models, ram_gb, vram_gb, args.max_ctx)

    print(f"Modelli totali: {len(models)}; coppie da creare: {len(plan)}")
    for m in models:
        if m["name"].startswith(PREFIX):
            print(f"  [SKIP] {m['name']} (già AGENTE_OP_)")
        elif not m["is_llm"]:
            print(f"  [SKIP] {m['name']} (non-LLM)")
    print()

    print(f"{'originale':<45} {'copia':<45} {'num_ctx':>8}  {'dimensione':>10}")
    for item in plan:
        print(f"{item['orig']:<45} {item['new']:<45} {item['ctx']:>8}  {item['size_gb']:>10} GB")
    if not plan:
        print("Nessuna copia da creare.")
        return 0

    if args.dry_run:
        print("\n[DRY-RUN] nessuna creazione eseguita.")
        return 0

    for item in plan:
        ok = create_copy(args.host, item["orig"], item["new"], item["ctx"])
        if ok:
            print(f"[OK] creato {item['new']} (num_ctx={item['ctx']})")
        else:
            print(f"[FAIL] {item['new']}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
