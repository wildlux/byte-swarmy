#!/usr/bin/env python3
"""Diagnostica rapida Ollama low-VRAM (read-only)."""
from __future__ import annotations
import shutil
import subprocess

def run(argv, timeout=20):
    try:
        r = subprocess.run(argv, shell=False, capture_output=True, text=True, timeout=timeout)
        return (r.stdout or r.stderr or "").strip()
    except Exception as e:
        return f"ERROR: {e}"

print("== ollama ps ==")
print(run(["ollama", "ps"]))
print("== gpu ==")
if shutil.which("nvidia-smi"):
    print(run(["nvidia-smi", "--query-gpu=name,memory.total,memory.used,temperature.gpu,utilization.gpu", "--format=csv,noheader"]))
else:
    print("nvidia-smi non trovato")
print("== mem ==")
out = run(["free", "-h"])
print("\n".join(out.splitlines()[:2]) if out else out)
print("== swap ==")
print(run(["swapon", "--show"]))
print("== ollama env ==")
out = run(["systemctl", "show", "ollama", "--property=Environment"])
lines = [l for l in out.splitlines() if l.strip()]
print(lines[-1] if lines else out)
