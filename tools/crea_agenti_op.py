#!/usr/bin/env python3
"""tools/crea_agenti_op.py — Crea/aggiorna una copia (AGENTE_OP_<nome>) di ogni modello LLM installato su Ollama.

Pipeline:
  1. Rileva RAM totale e VRAM dalla macchina (CORE.hardware_detector,
     con fallback manuale: /proc/meminfo + nvidia-smi).
  2. Elenca i modelli da /api/tags e ne legge i metadati reali da /api/show
     (dimensione pesi, architettura KV, contesto nativo).
  3. Per ogni modello LLM (capabilities include "completion"):
     calcola un num_ctx sostenibile con CORE.context_budget.evaluate_context_fit:
       - KV cache reale dall'architettura (layer, kv_heads, head_dim);
       - pesi + overhead runtime CPU ×1,2 dentro RAM/VRAM disponibili;
       - limite pratico DEFAULT_MAX_CTX (16384), override con --max-ctx.
     Salta le copie già esistenti, salvo --update-existing.
  4. Crea/aggiorna la copia via /api/create con "from" (modello sorgente) e
     il parametro num_ctx calcolato.

Uso:
    python3 tools/crea_agenti_op.py [--dry-run] [--update-existing]
                                    [--max-ctx N] [--host URL]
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

from CORE.context_budget import evaluate_context_fit, parse_show_response  # noqa: E402

PREFIX = "AGENTE_OP_"
MIN_CTX = 4096
MIN_FIT_CTX = 512
OVERHEAD_GB = 2.0
DEFAULT_MAX_CTX = 16384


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


def detect_profile():
    """Profilo hardware completo (CPU/GPU/margini), o None se non disponibile."""
    try:
        from CORE.hardware_detector import get_profile
        profile = get_profile()
        if profile is not None:
            return profile
    except Exception:
        pass
    return None


def detect_ram_vram() -> tuple[float, float]:
    """Rileva RAM totale (GB) e VRAM (GB) dal PC."""
    profile = detect_profile()
    if profile is not None:
        ram = float(getattr(profile, "ram_total_gb", 0.0) or 0.0)
        vram = float(getattr(profile, "vram_total_gb", 0.0) or 0.0)
        if ram > 0:
            return ram, vram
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


def norm_model(entry: dict, show: dict | None = None) -> dict:
    """Normalizza un modello /api/tags (+ /api/show) nel formato interno."""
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
    model = {
        "name": str(entry.get("name", "")),
        "size_bytes": size_bytes,
        "quantization": str(details.get("quantization_level", "") or ""),
        "native_ctx": native_ctx,
        "model_max_ctx": native_ctx,
        "is_llm": "completion" in caps,
    }
    if isinstance(show, dict):
        meta = parse_show_response(show, size_bytes=size_bytes)
        if meta.get("arch"):
            model["arch"] = meta["arch"]
        if meta.get("model_max_ctx"):
            model["model_max_ctx"] = int(meta["model_max_ctx"])
        if meta.get("weights_gb"):
            model["weights_gb"] = float(meta["weights_gb"])
    return model


# ───────────────────────────── num_ctx computation ─────────────────────────────

def sanitize_name(name: str) -> str:
    """Sanitizza un nome modello per essere un valido nome Ollama."""
    return re.sub(r"[^a-zA-Z0-9._:-]", "-", name)


def compute_ctx(model: dict, ram_gb: float, vram_gb: float,
                max_ctx: int | None = None,
                profile: dict | None = None) -> int:
    """Calcola un num_ctx sostenibile con architettura e RAM/VRAM reali.

    Usa ``evaluate_context_fit`` (KV cache da architettura, overhead CPU
    x1,2, margini VRAM/RAM). Il valore è limitato a ``max_ctx`` (default
    ``DEFAULT_MAX_CTX``) e arrotondato per difetto a potenza di 2.
    Se i soli pesi non entrano in memoria, ritorna ``MIN_CTX`` come
    limite prudenziale (nessun ctx rende il modello caricabile).
    """
    cap = DEFAULT_MAX_CTX if max_ctx is None else int(max_ctx)
    if cap <= 0:
        cap = DEFAULT_MAX_CTX
    prof = profile
    if prof is None:
        prof = {
            "ram_total_gb": float(ram_gb or 0.0),
            "vram_total_gb": float(vram_gb or 0.0),
            "memory_unified": False,
            "gpu_type": "nvidia_cuda" if (vram_gb or 0) > 0 else "none",
        }
    meta: dict = {}
    size_bytes = int(model.get("size_bytes") or 0)
    if model.get("weights_gb"):
        meta["weights_gb"] = float(model["weights_gb"])
    elif size_bytes > 0:
        meta["weights_gb"] = size_bytes / (1024 ** 3)
    if model.get("arch"):
        meta["arch"] = model["arch"]
    try:
        native = int(model.get("model_max_ctx")
                     or model.get("native_ctx") or 0)
    except (TypeError, ValueError):
        native = 0
    if native > 0:
        meta["model_max_ctx"] = native
    probe = cap if native <= 0 else min(cap, native)
    rep = evaluate_context_fit(
        str(model.get("name") or ""), max(1, probe),
        profile=prof, metadata=meta)
    max_feasible = int(rep.get("max_feasible_ctx") or 0)
    if max_feasible <= 0:
        return MIN_CTX
    capped = min(max_feasible, cap)
    ctx = 1 << (capped.bit_length() - 1)
    return int(max(MIN_FIT_CTX, ctx))


def build_plan(models: list[dict], ram_gb: float, vram_gb: float,
               max_ctx: int | None = None,
               update_existing: bool = False,
               profile=None) -> list[dict]:
    """Pianifica le copie da creare (e aggiornare se ``update_existing``).

    ``profile`` (HardwareProfile o dict) opzionale fornisce margini
    RAM/VRAM e architettura CPU/GPU reali a ``evaluate_context_fit``.
    """
    existing = {m["name"] for m in models}
    plan = []
    for m in models:
        if m["name"].startswith(PREFIX):
            continue  # già una copia
        if not m["is_llm"]:
            continue  # non è un LLM (es. embedding/decision)
        new_name = PREFIX + sanitize_name(m["name"])
        exists = new_name in existing
        if exists and not update_existing:
            continue
        plan.append({
            "orig": m["name"],
            "new": new_name,
            "action": "update" if exists else "create",
            "ctx": compute_ctx(m, ram_gb, vram_gb, max_ctx, profile=profile),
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
                        help=f"limite massimo di num_ctx (default: {DEFAULT_MAX_CTX})")
    parser.add_argument("--update-existing", action="store_true",
                        help="ricrea anche le copie AGENTE_OP_* già esistenti")
    parser.add_argument("--host", default="http://127.0.0.1:11434",
                        help="host Ollama (default: http://127.0.0.1:11434)")
    args = parser.parse_args(argv)

    profile = detect_profile()
    if profile is not None:
        ram_gb = float(getattr(profile, "ram_total_gb", 0.0) or 0.0)
        vram_gb = float(getattr(profile, "vram_total_gb", 0.0) or 0.0)
    else:
        ram_gb, vram_gb = detect_ram_vram()
    print(f"RAM totale: {ram_gb:.2f} GB")
    print(f"VRAM rilevata: {vram_gb:.2f} GB")
    if profile is not None:
        print(f"CPU: {getattr(profile, 'cpu_vendor', '')} "
              f"{getattr(profile, 'cpu_arch', '')} — "
              f"thread={getattr(profile, 'num_thread', 0)} — "
              f"placement={getattr(profile, 'placement', '')}")
    print()

    try:
        entries = list_models(args.host)
    except Exception as exc:
        print(f"ERRORE: impossibile contattare Ollama: {exc}", file=sys.stderr)
        return 1
    models = []
    for entry in entries:
        m = norm_model(entry)
        if m["is_llm"] and not m["name"].startswith(PREFIX):
            try:
                show = http_json(f"{args.host}/api/show",
                                 {"model": m["name"]}, timeout=10.0)
            except Exception as exc:
                print(f"  [WARN] /api/show {m['name']}: {exc}", file=sys.stderr)
                show = None
            m = norm_model(entry, show=show)
        models.append(m)

    plan = build_plan(models, ram_gb, vram_gb, args.max_ctx,
                      update_existing=args.update_existing, profile=profile)

    print(f"Modelli totali: {len(models)}; copie da creare/aggiornare: {len(plan)}")
    planned_new = {item["new"] for item in plan}
    for m in models:
        if m["name"].startswith(PREFIX):
            print(f"  [SKIP] {m['name']} (già AGENTE_OP_)")
        elif not m["is_llm"]:
            print(f"  [SKIP] {m['name']} (non-LLM)")
        else:
            new_name = PREFIX + sanitize_name(m["name"])
            if new_name not in planned_new:
                print(f"  [SKIP] {new_name} (esiste; usa --update-existing)")
    print()

    print(f"{'azione':<7} {'originale':<42} {'copia':<45} "
          f"{'num_ctx':>8}  {'dimensione':>10}")
    for item in plan:
        print(f"{item['action']:<7} {item['orig']:<42} {item['new']:<45} "
              f"{item['ctx']:>8}  {item['size_gb']:>10} GB")
    if not plan:
        print("Nessuna copia da creare.")
        return 0

    if args.dry_run:
        print("\n[DRY-RUN] nessuna creazione eseguita.")
        return 0

    failures = 0
    for item in plan:
        ok = create_copy(args.host, item["orig"], item["new"], item["ctx"])
        if ok:
            print(f"[OK] {item['action']} {item['new']} (num_ctx={item['ctx']})")
        else:
            print(f"[FAIL] {item['new']}")
            failures += 1
    return 1 if failures else 0


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
