#!/usr/bin/env python3
"""tools/sync_modelfiles.py — Sincronizza i Modelfile con i modelli Ollama installati.

Scansiona i modelli disponibili su Ollama (/api/tags) e verifica quali
non hanno ancora una variante in ModelFiles/. Per ogni modello mancante,
genera un Modelfile di base con parametri sensati basati sulla dimensione
del modello e sulla VRAM disponibile.

Uso:
    python tools/sync_modelfiles.py [--create] [--dry-run] [--host http://localhost:11434]

    --dry-run     mostra cosa farebbe senza scrivere nulla
    --create      dopo aver generato i Modelfile, esegue 'ollama create'
                  per ogni variante (richiede Ollama avviato)
    --host        host Ollama (default: http://localhost:11434)
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
MODELFILES_DIR = BASE_DIR / "ModelFiles"

# Fallback statico (solo se hardware detector/budget non disponibili).
# I valori reali vengono calcolati dinamicamente da hardware + metadati modello.
PARAMS = {
    "tiny":   {"num_ctx": 4096, "num_predict": 512,  "temperature": 0.1},
    "small":  {"num_ctx": 4096, "num_predict": 1024, "temperature": 0.2},
    "medium": {"num_ctx": 2048, "num_predict": 512,  "temperature": 0.2},
    "large":  {"num_ctx": 2048, "num_predict": 256,  "temperature": 0.2},
}


def get_ollama_models(host: str) -> list[dict]:
    """Legge i modelli da Ollama /api/tags."""
    try:
        with urllib.request.urlopen(f"{host}/api/tags", timeout=5) as r:
            data = json.loads(r.read())
    except Exception as e:
        print(f"ERRORE: impossibile contattare Ollama su {host}: {e}", file=sys.stderr)
        sys.exit(1)
    models = []
    for m in data.get("models", []):
        details = m.get("details", {})
        models.append({
            "name": m.get("name", ""),
            "size_gb": m.get("size", 0) / 1e9,
            "family": details.get("family", "unknown"),
            "quantization": details.get("quantization_level", "unknown"),
            "context_length": details.get("context_length", 0),
        })
    return models


def categorize(size_gb: float) -> str:
    """Categorizza per dimensione: tiny (<2GB), small (2-4GB), medium (4-8GB), large (>8GB)."""
    if size_gb < 2:
        return "tiny"
    if size_gb < 4:
        return "small"
    if size_gb < 8:
        return "medium"
    return "large"


def sanitize_name(name: str) -> str:
    """Sanitizza il nome modello per il nome file: qwen2.5:7b -> qwen2.5-7b."""
    return name.replace(":", "-").replace("/", "-").lower()


def existing_variants() -> set[str]:
    """Ritorna i nomi dei modelli base già coperti da un Modelfile."""
    variants = set()
    if not MODELFILES_DIR.is_dir():
        return variants
    for path in MODELFILES_DIR.glob("Modelfile*"):
        if path.name == "README.md":
            continue
        try:
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip().startswith("FROM "):
                    variants.add(line.strip().split()[1])
        except Exception:
            pass
    return variants


def _detect_profile():
    try:
        from CORE.hardware_detector import get_profile
        return get_profile()
    except Exception:
        return None


def _recommended_ctx(model: dict, profile) -> tuple[int, str]:
    # Raccomanda num_ctx da metadati modello + hardware (fail-open).
    cat = categorize(model["size_gb"])
    fallback = PARAMS[cat]["num_ctx"]
    name = model.get("name", "")
    native = int(model.get("context_length") or 0)
    meta = {
        "weights_gb": float(model.get("size_gb") or 0.0),
        "model_max_ctx": native or None,
    }
    if profile is None:
        return fallback, "fallback-static"
    try:
        from CORE.context_budget import evaluate_context_fit
        cap = 16384 if model.get("size_gb", 0) >= 8 else 32768
        target = min(native, cap) if native else cap
        rep = evaluate_context_fit(name, target, profile=profile, metadata=meta)
        rec = int(rep.get("recommended_ctx") or target)
        if rep.get("fits") and rep.get("placement") == "cpu" and model.get("size_gb", 0) >= 8:
            rec = min(rec, 16384)
        if rec < 512:
            rec = fallback
        return rec, f"budget:{rep.get('placement')}"
    except Exception:
        return fallback, "fallback-error"


def generate_modelfile(model: dict, profile=None) -> str:
    # Genera il contenuto di un Modelfile per il modello dato.
    cat = categorize(model["size_gb"])
    p = PARAMS[cat]
    name = model["name"]
    no_think = "qwen3" in name.lower() or "deepseek-r1" in name.lower()
    num_ctx, source = _recommended_ctx(model, profile)
    threads = None
    num_gpu = None
    if profile is not None:
        try:
            from CORE.hardware_detector import recommended_num_threads
            threads = recommended_num_threads(profile)
        except Exception:
            try:
                threads = max(1, int(getattr(profile, "cpu_cores", 0) or 0))
            except Exception:
                threads = None
        try:
            raw_gpu = getattr(profile, "num_gpu", None)
            placement = getattr(profile, "placement", "") or ""
            if raw_gpu is not None:
                num_gpu = int(raw_gpu)
            elif placement == "cpu":
                num_gpu = 0
        except Exception:
            num_gpu = None
    lines = [
        f"FROM {name}",
        f"PARAMETER num_ctx {num_ctx}",
        f"PARAMETER num_predict {p['num_predict']}",
        f"PARAMETER temperature {p['temperature']}",
    ]
    if threads:
        lines.append(f"PARAMETER num_thread {threads}")
    if num_gpu == 0:
        lines.append("PARAMETER num_gpu 0")
    if no_think:
        lines.append('SYSTEM "/no_think"')
    lines.append("")
    lines.append(f"# Auto-generato da sync_modelfiles.py — categoria: {cat} ({model['size_gb']:.1f}GB)")
    lines.append(f"# Famiglia: {model['family']} | Quant: {model['quantization']} | num_ctx source: {source}")
    return "\n".join(lines) + "\n"



def main():
    parser = argparse.ArgumentParser(
        description="Sincronizza Modelfile con i modelli Ollama installati."
    )
    parser.add_argument("--dry-run", action="store_true",
                        help="Mostra cosa farebbe senza scrivere nulla")
    parser.add_argument("--create", action="store_true",
                        help="Esegue 'ollama create' per ogni nuova variante")
    parser.add_argument("--host", default="http://localhost:11434",
                        help="Host Ollama (default: http://localhost:11434)")
    args = parser.parse_args()

    models = get_ollama_models(args.host)
    covered = existing_variants()

    # Filtra modelli già coperti (inclusi i Modelfile esistenti)
    new_models = [m for m in models if m["name"] not in covered]

    if not new_models:
        print("✓ Tutti i modelli hanno già una variante in ModelFiles/.")
        return

    print(f"Modelli senza variante: {len(new_models)}")
    print()

    profile = _detect_profile()
    if profile is not None:
        print(f"Hardware: RAM {getattr(profile,'ram_total_gb',0):.0f}GB | "
              f"VRAM {getattr(profile,'vram_total_gb',0):.0f}GB | "
              f"CPU {getattr(profile,'cpu_vendor','')}/{getattr(profile,'cpu_arch','')} "
              f"{getattr(profile,'cpu_physical_cores',0)}c/"
              f"{getattr(profile,'cpu_cores',0)}t | "
              f"num_thread={getattr(profile,'num_thread',0)}")
        print()

    for m in new_models:
        cat = categorize(m["size_gb"])
        safe = sanitize_name(m["name"])
        out_path = MODELFILES_DIR / f"Modelfile-auto-{safe}"
        content = generate_modelfile(m, profile=profile)

        print(f"  [{cat:6s}] {m['name']:30s} ({m['size_gb']:.1f}GB) → {out_path.name}")
        print(f"          {content.strip().splitlines()[1]}")

        if not args.dry_run:
            MODELFILES_DIR.mkdir(parents=True, exist_ok=True)
            out_path.write_text(content, encoding="utf-8")
            print(f"          ✓ Scritto: {out_path}")

            if args.create:
                variant_name = f"{safe}-opt"
                print(f"          → ollama create {variant_name} -f {out_path}")
                r = subprocess.run(
                    ["ollama", "create", variant_name, "-f", str(out_path)],
                    capture_output=True, text=True,
                )
                if r.returncode == 0:
                    print(f"          ✓ Creato: {variant_name}")
                else:
                    print(f"          ✗ Errore: {r.stderr.strip()}")
        print()

    if args.dry_run:
        print("(dry-run: nessun file scritto)")


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    main()