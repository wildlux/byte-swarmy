#!/usr/bin/env python3
"""MCE: probe compatibilità modelli installati (on-demand, nessun auto-run)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.model_selector import get_ollama_models  # noqa: E402
from CORE.model_compat import probe_model, save_compat_profile  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", action="store_true", help="Esegue probe reali (chiama i modelli)")
    ap.add_argument("--model", default=None, help="Nome modello specifico")
    ap.add_argument("--limit", type=int, default=5)
    ap.add_argument("--config", default="CONFIG/config.toml")
    ap.add_argument("--provider", default="ollama", choices=["ollama", "openai-compatible"])
    ap.add_argument("--base-url", default="http://localhost:1234")
    args = ap.parse_args()

    models = get_ollama_models()
    names = [m.get("name") for m in models if m.get("name")]
    if args.model:
        names = [n for n in names if n == args.model or args.model in n]
    names = names[:max(1, args.limit)]
    print(json.dumps({"models": names, "count": len(names)}, ensure_ascii=False))

    if not args.run:
        print("DRY-RUN: aggiungi --run per eseguire probe reali.")
        return 0

    if args.provider == "openai-compatible":
        from CORE.provider_adapter import call_openai_compatible  # noqa: E402

        def call_fn(prompt, model):
            return call_openai_compatible(args.base_url, model, prompt, timeout=60, max_tokens=128)
    else:
        from CORE.config_validator import load_config  # noqa: E402
        from CORE.ollama_client import ModelClient  # noqa: E402
        import logging

        cfg = load_config(args.config)
        mc = ModelClient(cfg, logging.getLogger("mce-probe"))

        # usa un nome modello diretto come key temporanea
        def call_fn(prompt, model):
            # call() vuole model_key; per probe diretto usiamo generate-like via /api/chat
            # fallback: prova call con key fittizia se presente, altrimenti usa http diretto.
            try:
                return mc.call(model, prompt, system="", max_tokens=128)
            except Exception:
                import urllib.request
                host = cfg.get("ollama", {}).get("host", "http://localhost:11434")
                req = urllib.request.Request(
                    host.rstrip('/') + '/api/chat',
                    data=json.dumps({"model": model, "messages": [{"role": "user", "content": prompt}], "stream": False, "options": {"num_predict": 128}}).encode('utf-8'),
                    headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=60) as r:
                    data = json.loads(r.read())
                return ((data.get('message') or {}).get('content') or '')

    for name in names:
        print(f"probing {name}...")
        profile = probe_model(name, call_fn)
        path = save_compat_profile(ROOT / "state", profile)
        print(json.dumps({"model": name, "status": profile["status"], "passed": profile["passed"], "total": profile["total"]}, ensure_ascii=False))
        print(f"saved {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
