#!/usr/bin/env python3
"""MCE-9: mini benchmark on-demand per modello (no auto-run)."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.model_compat import probe_model, save_compat_profile, load_compat_profiles, probe_native_tool_calling_ollama  # noqa: E402


def coding_smoke(call_fn, model: str) -> dict:
    t0 = time.time()
    try:
        out = call_fn(prompt="Write only Python code: def add(a,b): return a+b", model=model)
        s = str(out or "")
        ok = ("def add" in s and "return" in s)
        return {"name": "coding_smoke", "ok": ok, "ms": int((time.time() - t0) * 1000), "sample": s[:120]}
    except Exception as e:
        return {"name": "coding_smoke", "ok": False, "ms": int((time.time() - t0) * 1000), "error": str(e)[:120]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--model", required=False)
    ap.add_argument("--provider", default="ollama", choices=["ollama", "openai-compatible"])
    ap.add_argument("--base-url", default="http://localhost:1234")
    ap.add_argument("--config", default="CONFIG/config.toml")
    ap.add_argument("--timeout", type=int, default=60)
    ap.add_argument("--api-key-env", default="", help="Nome env var con API key (no secret in CLI)")
    ap.add_argument("--deep", action="store_true", help="Probe più profondo (più lento)")
    ap.add_argument("--native-tools", action="store_true", help="Prova tool calling nativo Ollama (on-demand)")
    args = ap.parse_args()
    if not args.model:
        print("Serve --model <nome> (dry-run disponibile con --model ... senza --run)")
        return 2
    if not args.run:
        print(json.dumps({"model": args.model, "dry_run": True, "note": "aggiungi --run per eseguire"}, ensure_ascii=False))
        return 0

    if args.provider == "openai-compatible":
        from CORE.provider_adapter import call_openai_compatible  # noqa: E402
        import os
        api_key = os.environ.get(args.api_key_env, "") if args.api_key_env else ""
        call_fn = lambda prompt, model: call_openai_compatible(args.base_url, model, prompt, timeout=args.timeout, max_tokens=128, api_key=api_key)
    else:
        from CORE.orchestrator import load_config  # noqa: E402
        from CORE.ollama_client import ModelClient  # noqa: E402
        import logging
        cfg = load_config(args.config)
        mc = ModelClient(cfg, logging.getLogger("mce-bench"))
        def call_fn(prompt, model):
            # se esiste una key config, usa ModelClient; altrimenti chiamata diretta per nome modello
            if model in (cfg.get("models") or {}):
                return mc.call(model, prompt, system="", max_tokens=128)
            import urllib.request
            host = cfg.get("ollama", {}).get("host", "http://localhost:11434")
            req = urllib.request.Request(
                host.rstrip('/') + '/api/chat',
                data=json.dumps({"model": model, "messages": [{"role": "user", "content": prompt}], "stream": False, "think": False, "options": {"num_predict": 128}}).encode('utf-8'),
                headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=args.timeout) as r:
                data = json.loads(r.read())
            return ((data.get('message') or {}).get('content') or '')

    existing = (load_compat_profiles(ROOT / "state") or {}).get(args.model) or {}
    metadata = {
        "capabilities": existing.get("capabilities") or [],
        "capabilities_source": existing.get("capabilities_source"),
        "context_length": existing.get("context_length", 0),
        "family": existing.get("family", ""),
    }
    metadata['provider'] = args.provider
    profile = probe_model(args.model, call_fn, metadata=metadata, deep=args.deep)
    profile['provider'] = args.provider
    smoke = coding_smoke(call_fn, args.model)
    profile.setdefault("checks", []).append(smoke)
    if args.native_tools and args.provider == "ollama":
        host = "http://localhost:11434"
        try:
            from CORE.orchestrator import load_config  # noqa: E402
            cfg = load_config(args.config)
            host = cfg.get("ollama", {}).get("host", host)
        except Exception:
            pass
        profile["checks"].append(probe_native_tool_calling_ollama(args.model, host=host, timeout=args.timeout))
        profile["tool_calling_native"] = "supported" if profile["checks"][-1].get("ok") else "unsupported"
    checks = profile["checks"]
    profile["passed"] = sum(1 for c in checks if c.get("ok"))
    profile["total"] = len(checks)
    passed, total = profile["passed"], profile["total"]
    profile["status"] = "supported" if passed == total else ("partial" if passed > 0 else "unsupported")
    by_name = {c.get("name"): c for c in checks}
    tool_ok = bool((by_name.get("tool_schema") or {}).get("ok"))
    chat_ok = bool((by_name.get("chat") or {}).get("ok"))
    if profile["status"] == "supported":
        profile["level"], profile["recommended_mode"] = 1, "react"
    elif chat_ok:
        profile["level"], profile["recommended_mode"] = 2, ("direct" if not tool_ok else "react")
    else:
        profile["level"], profile["recommended_mode"] = 3, "none"
    save_compat_profile(ROOT / "state", profile)
    print(json.dumps({"model": args.model, "status": profile["status"], "level": profile["level"], "passed": passed, "total": total}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
