#!/usr/bin/env python3
"""Diagnostica rapida Ollama low-VRAM (read-only)."""
from __future__ import annotations
import json, subprocess, shutil

def run(cmd):
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=20)
        return (r.stdout or r.stderr or "").strip()
    except Exception as e:
        return f"ERROR: {e}"

print("== ollama ps ==")
print(run("ollama ps"))
print("== gpu ==")
if shutil.which("nvidia-smi"):
    print(run("nvidia-smi --query-gpu=name,memory.total,memory.used,temperature.gpu,utilization.gpu --format=csv,noheader"))
else:
    print("nvidia-smi non trovato")
print("== mem ==")
print(run("free -h | head -2"))
print("== swap ==")
print(run("swapon --show"))
print("== ollama env ==")
print(run("systemctl show ollama --property=Environment | tail -1"))
