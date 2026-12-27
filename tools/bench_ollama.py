#!/usr/bin/env python3
"""Benchmark ripetibile per Ollama (prestazioni + contesto + macchina).

Uso:
  python3 tools/bench_ollama.py --model mimo-v2.6:latest
  python3 tools/bench_ollama.py --model deepseek-r1:32b --num-ctx 4096 --prompt-tokens 3000

Salva un JSON in data/state/bench_ollama_<timestamp>.json.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen


def _run(cmd: list[str], timeout: int = 10) -> str:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        out = (p.stdout or "") + (("\n" + p.stderr) if p.stderr else "")
        return out.strip()
    except Exception as e:
        return f"ERROR: {e}"


def system_info() -> dict:
    info = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "platform": platform.platform(),
        "system": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "python": sys.version.split()[0],
        "cpu_count": os.cpu_count(),
    }
    # RAM
    try:
        mem = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                mem[k.strip()] = v.strip()
        info["mem_total"] = mem.get("MemTotal")
        info["mem_available"] = mem.get("MemAvailable")
    except Exception:
        pass
    # CPU model
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.lower().startswith("model name"):
                info["cpu_model"] = line.split(":", 1)[1].strip()
                break
    except Exception:
        pass
    # GPU
    if shutil.which("nvidia-smi"):
        info["nvidia_smi"] = _run([
            "nvidia-smi", "--query-gpu=name,memory.total,memory.free,driver_version",
            "--format=csv,noheader,nounits"], timeout=10)
    else:
        info["nvidia_smi"] = None
    info["lspci_vga"] = _run(["bash", "-lc", "lspci | grep -i 'vga\\|3d' | head -5"], timeout=10)
    return info


def ollama_get(base: str, path: str) -> dict:
    req = Request(base.rstrip("/") + path, headers={"User-Agent": "byte-swarmy-bench/1.0"})
    with urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8", errors="replace"))


def ollama_post(base: str, path: str, payload: dict, timeout: int = 300) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = Request(base.rstrip("/") + path, data=data, headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", errors="replace"))


def measure_generate(base: str, model: str, prompt: str, num_ctx: int, num_predict: int) -> dict:
    t0 = time.time()
    try:
        res = ollama_post(base, "/api/generate", {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "options": {"num_ctx": num_ctx, "num_predict": num_predict, "temperature": 0},
        }, timeout=600)
        wall = time.time() - t0
        out = {
            "ok": not bool(res.get("error")),
            "wall_s": round(wall, 3),
            "error": res.get("error"),
            "prompt_eval_count": res.get("prompt_eval_count"),
            "prompt_eval_duration_s": round((res.get("prompt_eval_duration") or 0) / 1e9, 6),
            "eval_count": res.get("eval_count"),
            "eval_duration_s": round((res.get("eval_duration") or 0) / 1e9, 6),
            "load_duration_s": round((res.get("load_duration") or 0) / 1e9, 6),
            "total_duration_s": round((res.get("total_duration") or 0) / 1e9, 6),
            "response_chars": len(res.get("response") or ""),
        }
        pe = res.get("prompt_eval_count") or 0
        ped = (res.get("prompt_eval_duration") or 0) / 1e9
        ec = res.get("eval_count") or 0
        ed = (res.get("eval_duration") or 0) / 1e9
        out["prompt_eval_tok_s"] = round(pe / ped, 3) if ped > 0 else None
        out["eval_tok_s"] = round(ec / ed, 3) if ed > 0 else None
        return out
    except Exception as e:
        return {"ok": False, "wall_s": round(time.time() - t0, 3), "error": str(e)}


def make_prompt(approx_tokens: int) -> str:
    # approx 1 token ~ 4 chars in english; use varied text to avoid repeat loops
    words = ("alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu " * 40).split()
    n = max(20, approx_tokens)
    # repeat with index to keep it varied
    chunks = []
    for i in range((n // 10) + 1):
        chunks.append(f"[{i}] " + " ".join(words[(i * 7) % len(words):(i * 7) % len(words) + 10]))
    text = " ".join(chunks)
    # rough trim by chars
    return ("Rispondi solo con: OK\nTESTO:\n" + text)[: max(200, approx_tokens * 4)]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="Modello Ollama (es. mimo-v2.6:latest)")
    ap.add_argument("--base-url", default="http://127.0.0.1:11434")
    ap.add_argument("--num-ctx", type=int, default=8192)
    ap.add_argument("--prompt-tokens", type=int, default=1000, help="Dimensione prompt lungo (approssimativa)")
    ap.add_argument("--num-predict", type=int, default=32)
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    report = {
        "benchmark": "ollama_agent_baseline",
        "version": 1,
        "system": system_info(),
        "config": {
            "model": args.model,
            "base_url": args.base_url,
            "num_ctx": args.num_ctx,
            "prompt_tokens_approx": args.prompt_tokens,
            "num_predict": args.num_predict,
        },
        "ollama": {},
        "tests": {},
    }

    try:
        report["ollama"]["version"] = ollama_get(args.base_url, "/api/version")
    except Exception as e:
        report["ollama"]["version_error"] = str(e)
    try:
        report["ollama"]["ps"] = ollama_get(args.base_url, "/api/ps")
    except Exception as e:
        report["ollama"]["ps_error"] = str(e)

    short = "Rispondi solo con: OK"
    long_prompt = make_prompt(args.prompt_tokens)
    print(f"[bench] model={args.model} ctx={args.num_ctx} short+long({args.prompt_tokens} tok approx)")
    report["tests"]["short_prompt"] = measure_generate(args.base_url, args.model, short, args.num_ctx, args.num_predict)
    print(f"[bench] short: ok={report['tests']['short_prompt'].get('ok')} eval_tok_s={report['tests']['short_prompt'].get('eval_tok_s')}")
    report["tests"]["long_prompt"] = measure_generate(args.base_url, args.model, long_prompt, args.num_ctx, args.num_predict)
    print(f"[bench] long:  ok={report['tests']['long_prompt'].get('ok')} prompt_tok_s={report['tests']['long_prompt'].get('prompt_eval_tok_s')}")

    out = Path(args.out) if args.out else Path("data/state") / f"bench_ollama_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[bench] saved: {out}")

    ok = report["tests"]["short_prompt"].get("ok") and report["tests"]["long_prompt"].get("ok")
    return 0 if ok else 2


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
