#!/usr/bin/env python3
"""MCE-5: check automatico per modello (discover -> probe -> profilo -> matrice).

On-demand: senza --run non chiama i modelli.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.model_compat import probe_model, save_compat_profile, load_compat_profiles, render_compat_matrix, prune_compat_profiles  # noqa: E402


def _make_call_fn(args):
    if args.provider == "openai-compatible":
        from CORE.provider_adapter import call_openai_compatible  # noqa: E402
        import os
        api_key = os.environ.get(args.api_key_env, "") if args.api_key_env else ""
        return lambda prompt, model: call_openai_compatible(
            args.base_url, model, prompt, timeout=args.timeout, max_tokens=128, api_key=api_key)
    from CORE.orchestrator import load_config  # noqa: E402
    from CORE.ollama_client import ModelClient  # noqa: E402
    import logging
    cfg = load_config(args.config)
    mc = ModelClient(cfg, logging.getLogger("mce-check"))

    def call_fn(prompt, model):
        # se esiste una key config con questo nome, usa ModelClient; altrimenti chiama Ollama diretto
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
    return call_fn


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", action="store_true", help="Esegue probe reali")
    ap.add_argument("--model", default=None)
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--config", default="CONFIG/config.toml")
    ap.add_argument("--provider", default="ollama", choices=["ollama", "openai-compatible"])
    ap.add_argument("--base-url", default="http://localhost:1234")
    ap.add_argument("--timeout", type=int, default=60)
    ap.add_argument("--api-key-env", default="", help="Nome env var con API key (no secret in CLI)")
    ap.add_argument("--deep", action="store_true", help="Probe più profondo (più lento)")
    ap.add_argument("--native-tools", action="store_true", help="Probe tool calling nativo Ollama (on-demand)")
    ap.add_argument("--missing-only", action="store_true", help="Prova solo modelli senza profilo o stale")
    args = ap.parse_args()

    by_name = {}
    discovered = []
    try:
        from CORE.model_selector import get_models  # noqa: E402
        models = get_models(provider=args.provider, base_url=args.base_url)
    except Exception as e:
        print(json.dumps({"provider": args.provider, "discovery_error": str(e)[:120]}))
        models = []
    by_name = {m.get("name"): m for m in models if m.get("name")}
    discovered = list(by_name.keys())
    changed = prune_compat_profiles(ROOT / "state", discovered) if discovered else []
    names = list(discovered)
    if args.model:
        names = [n for n in names if n == args.model or args.model in n]
        if not names and args.provider == "openai-compatible":
            names = [args.model]  # allow explicit model name
            by_name.setdefault(args.model, {"name": args.model, "provider": "openai-compatible"})
    if args.missing_only:
        existing = load_compat_profiles(ROOT / "state")
        filtered = []
        for n in names:
            p = existing.get(f"{args.provider}:{n}") or existing.get(n)
            if not isinstance(p, dict) or p.get("stale"):
                filtered.append(n)
        names = filtered
    names = names[:max(1, args.limit)] if names else ([] if not args.model else [args.model])
    print(json.dumps({"provider": args.provider, "discovered": names, "count": len(names), "stale_marked": changed, "missing_only": args.missing_only}, ensure_ascii=False))

    if not args.run:
        print("DRY-RUN: aggiungi --run per eseguire probe reali.")
        print(render_compat_matrix(load_compat_profiles(ROOT / "state")))
        return 0

    call_fn = _make_call_fn(args)
    for name in names:
        print(f"probing {name}...")
        meta = dict(by_name.get(name) or {})
        meta.setdefault('provider', args.provider)
        profile = probe_model(name, call_fn, metadata=meta, deep=args.deep)
        profile['provider'] = args.provider
        if args.native_tools and args.provider == "ollama":
            from CORE.model_compat import probe_native_tool_calling_ollama  # noqa: E402
            from CORE.orchestrator import load_config  # noqa: E402
            host = "http://localhost:11434"
            try:
                host = (load_config(args.config).get("ollama", {}) or {}).get("host", host)
            except Exception:
                pass
            native = probe_native_tool_calling_ollama(name, host=host, timeout=args.timeout)
            profile.setdefault("checks", []).append(native)
            profile["tool_calling_native"] = "supported" if native.get("ok") else "unsupported"
            profile["passed"] = sum(1 for c in profile.get("checks", []) if c.get("ok"))
            profile["total"] = len(profile.get("checks", []))
        save_compat_profile(ROOT / "state", profile)
        print(json.dumps({"model": name, "status": profile["status"], "level": profile["level"],
                          "recommended_mode": profile["recommended_mode"],
                          "ctx": profile.get("context_length", 0)}, ensure_ascii=False))

    print()
    print(render_compat_matrix(load_compat_profiles(ROOT / "state")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
