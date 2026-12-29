"""Stima rapida se un modello Ollama è adatto alla macchina (read-only)."""
from __future__ import annotations

import logging
import re
import shutil
import subprocess

log = logging.getLogger("byte-swarmy")

def _gpu_vram_mb():
    if not shutil.which("nvidia-smi"):
        return None, None
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.total,memory.used", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5)
        line = (r.stdout or "").strip().splitlines()[0]
        total, used = [int(x.strip()) for x in line.split(",")[:2]]
        return total, used
    except Exception as e:
        log.debug("model_fit._gpu_vram_mb fallito: %s", e)
        return None, None

def _model_size_gb(name: str):
    try:
        r = subprocess.run(["ollama", "ps"], capture_output=True, text=True, timeout=5)
        for line in (r.stdout or "").splitlines()[1:]:
            parts = line.split()
            if parts and parts[0] == name:
                # size like 4.9GB
                for p in parts:
                    m = re.match(r"([0-9.]+)\s*GB", p, re.I)
                    if m:
                        return float(m.group(1))
    except Exception as e:
        log.debug("model_fit._model_size_gb fallito per %r: %s", name, e)
    return None

def assess_model(name: str, context: int | None = None) -> dict:
    total_vram, used_vram = _gpu_vram_mb()
    size_gb = _model_size_gb(name)
    status = "unknown"
    note = "info insufficiente"
    if total_vram:
        # euristica: pesi + overhead + contesto
        ctx = context or 8192
        ctx_gb = (ctx / 8192) * 0.6  # molto approssimativo
        need = (size_gb or 0) + ctx_gb + 0.8
        if size_gb is None:
            status = "ok" if total_vram >= 4096 else "warn"
            note = f"VRAM {used_vram}/{total_vram}MB; ctx {ctx}"
        elif need <= (total_vram / 1024) * 0.9:
            status = "ok"
            note = f"entra in VRAM (~{need:.1f}GB stimati / {total_vram/1024:.1f}GB)"
        elif need <= (total_vram / 1024) * 1.2:
            status = "warn"
            note = f"borderline/spill possibile (~{need:.1f}GB / {total_vram/1024:.1f}GB)"
        else:
            status = "big"
            note = f"troppo grande per VRAM (~{need:.1f}GB / {total_vram/1024:.1f}GB)"
    return {"status": status, "note": note, "vram_total_mb": total_vram, "size_gb": size_gb}
