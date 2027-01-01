#!/usr/bin/env python3
"""Baseline perf/risorse (no LLM). Misura prima di ottimizzare."""
from __future__ import annotations
import json, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent

def _measure_import(mod):
    t0=time.perf_counter()
    r=subprocess.run([sys.executable,'-c',f'import {mod}'],cwd=ROOT,capture_output=True,text=True,timeout=15)
    dt=round((time.perf_counter()-t0)*1000)
    return {"module":mod,"ms":dt,"ok":r.returncode==0,"err":(r.stderr.strip()[:120] if r.returncode else "")}

def main():
    mods=["CORE.model_compat","CORE.model_selector","CORE.provider_adapter","CORE.behavior_profile","CORE.task_queue"]
    rows=[_measure_import(m) for m in mods]
    # rss self
    rss_kb=0
    try:
        import resource
        rss_kb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    except Exception:
        pass
    out={"modules":rows,"rss_kb_self":rss_kb}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0

if __name__=='__main__':
    raise SystemExit(main())
