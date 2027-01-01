# -*- coding: utf-8 -*-
"""MCE-2: probe compatibilità modello (on-demand, fail-open)."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Callable

CallFn = Callable[..., str]


def _ok_json(text: str) -> bool:
    try:
        obj = json.loads(str(text or "").strip())
        return isinstance(obj, (dict, list))
    except Exception:
        return False


def _ok_tool_schema(text: str) -> bool:
    try:
        obj = json.loads(str(text or "").strip())
    except Exception:
        return False
    return isinstance(obj, dict) and isinstance(obj.get("action"), str) and "args" in obj


def probe_model(model_name: str, call_fn: CallFn) -> dict[str, Any]:
    """Esegue probe minime (chat/json/tool-schema). call_fn deve essere veloce."""
    checks = []

    def run(name: str, prompt: str, validator) -> None:
        t0 = time.time()
        try:
            out = call_fn(prompt=prompt, model=model_name)
            ok = bool(validator(out))
            checks.append({"name": name, "ok": ok, "ms": int((time.time() - t0) * 1000),
                           "sample": str(out)[:120]})
        except Exception as e:
            checks.append({"name": name, "ok": False, "ms": int((time.time() - t0) * 1000),
                           "error": str(e)[:120]})

    run("chat", "Reply with the single word: PONG", lambda s: "pong" in str(s).lower())
    run("json", 'Reply with JSON only: {"ok":true}', _ok_json)
    run("tool_schema", 'Reply with JSON only: {"action":"none","args":[],"done":true}', _ok_tool_schema)

    passed = sum(1 for c in checks if c.get("ok"))
    status = "supported" if passed == len(checks) else ("partial" if passed > 0 else "unsupported")
    return {
        "model": model_name,
        "status": status,
        "passed": passed,
        "total": len(checks),
        "checks": checks,
        "ts": time.time(),
    }


def save_compat_profile(state_dir: str | Path, profile: dict[str, Any]) -> Path:
    root = Path(state_dir)
    root.mkdir(parents=True, exist_ok=True)
    path = root / "model_compat_profiles.json"
    data = {}
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8")) or {}
        except Exception:
            data = {}
    if not isinstance(data, dict):
        data = {}
    name = str(profile.get("model") or "unknown")
    data[name] = profile
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_compat_profiles(state_dir: str | Path) -> dict[str, Any]:
    path = Path(state_dir) / "model_compat_profiles.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def render_compat_matrix(profiles: dict[str, Any]) -> str:
    """Matrice testuale (chat/json/tool_schema) da profili salvati."""
    rows = ["| Modello | Stato | chat | json | tool_schema |", "|---|---|---:|---:|---:|"]
    for name, prof in sorted((profiles or {}).items()):
        if not isinstance(prof, dict):
            continue
        checks = {c.get("name"): c for c in (prof.get("checks") or []) if isinstance(c, dict)}
        def cell(k):
            c = checks.get(k)
            if not c: return "?"
            return "OK" if c.get("ok") else "NO"
        rows.append(f"| {name} | {prof.get('status','?')} | {cell('chat')} | {cell('json')} | {cell('tool_schema')} |")
    return "\n".join(rows) if len(rows) > 2 else "(nessun profilo)"
