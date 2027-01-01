# -*- coding: utf-8 -*-
"""MCE-2: probe compatibilità modello (on-demand, fail-open)."""
from __future__ import annotations

import json
import os
import time
import urllib.request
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


def _classify_error(err: str) -> str:
    e = (err or "").lower()
    if "timeout" in e or "timed out" in e:
        return "timeout"
    if "connection" in e or "refused" in e or "unreachable" in e:
        return "connection"
    if "unsupported" in e or "unknown option" in e or "invalid" in e and "param" in e:
        return "unsupported_param"
    if "not found" in e and "model" in e:
        return "model_not_found"
    return "other"


def probe_model(model_name: str, call_fn: CallFn, metadata: dict[str, Any] | None = None, deep: bool = False) -> dict[str, Any]:
    """Esegue probe minime (chat/json/tool-schema). call_fn deve essere veloce."""
    checks = []

    def run(name: str, prompt: str, validator) -> None:
        t0 = time.time()
        try:
            out = call_fn(prompt=prompt, model=model_name)
            ms = int((time.time() - t0) * 1000)
            ok = bool(validator(out))
            checks.append({"name": name, "ok": ok, "ms": ms, "latency_ms": ms,
                           "sample": str(out)[:120]})
        except Exception as e:
            ms = int((time.time() - t0) * 1000)
            err = str(e)[:200]
            checks.append({"name": name, "ok": False, "ms": ms, "latency_ms": ms,
                           "error": err[:120], "error_kind": _classify_error(err)})

    run("chat", "Reply with the single word: PONG", lambda s: "pong" in str(s).lower())
    run("json", 'Reply with JSON only: {"ok":true}', _ok_json)
    run("tool_schema", 'Reply with JSON only: {"action":"none","args":[],"done":true}', _ok_tool_schema)
    # nota: tool_schema verifica JSON testuale/prompt-based, NON tool calling nativo runtime
    if deep:
        filler = "context " * 300
        run("context_follow",
            filler + "\nRemember this marker: ZEBRA42. Reply with only the marker.",
            lambda s: "ZEBRA42" in str(s))

    passed = sum(1 for c in checks if c.get("ok"))
    status = "supported" if passed == len(checks) else ("partial" if passed > 0 else "unsupported")
    by_name = {c.get("name"): c for c in checks}
    tool_ok = bool((by_name.get("tool_schema") or {}).get("ok"))
    chat_ok = bool((by_name.get("chat") or {}).get("ok"))
    if status == "supported":
        level = 1  # automatico
        recommended_mode = "react"
    elif chat_ok:
        level = 2  # parziale
        recommended_mode = "direct" if not tool_ok else "react"
    else:
        level = 3  # non verificato/utilizzabile
        recommended_mode = "none"
    meta = metadata or {}
    diagnostics = []
    for c in checks:
        if not c.get("ok") and c.get("error_kind"):
            diagnostics.append({"check": c.get("name"), "kind": c.get("error_kind"), "error": c.get("error", "")})
    return {
        "model": model_name,
        "status": status,
        "level": level,
        "recommended_mode": recommended_mode,
        "passed": passed,
        "total": len(checks),
        "checks": checks,
        "diagnostics": diagnostics,
        "probe_mode": "prompt-based",
        "tool_calling_native": "unknown",
        "capabilities": meta.get("capabilities") or [],
        "capabilities_source": meta.get("capabilities_source"),
        "context_length": meta.get("context_length", 0),
        "family": meta.get("family", ""),
        "stale": False,
        "ts": time.time(),
    }


def _profile_key(model: str, provider: str = "") -> str:
    p = (provider or "").strip().lower() or "ollama"
    return f"{p}:{model}"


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
    provider = str(profile.get("provider") or "ollama")
    profile = dict(profile)
    profile.setdefault("provider", provider)
    # mai salvare segreti nei profili
    for k in ("api_key", "secret", "token", "password"):
        profile.pop(k, None)
    key = _profile_key(name, provider)
    data[key] = profile
    # compat: mantieni anche chiave legacy per lookup vecchio
    data[name] = profile
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except Exception:
        pass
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


def prune_compat_profiles(state_dir: str | Path, available_models: list[str], provider: str = "") -> list[str]:
    """Marca stale i profili di modelli non più presenti (non li cancella)."""
    profiles = load_compat_profiles(state_dir)
    avail = set(available_models)
    provider = (provider or "").strip().lower()
    changed = []
    for name, prof in profiles.items():
        if not isinstance(prof, dict):
            continue
        # supporta chiavi legacy (nome) e namespaced (provider:nome)
        model_name = str(prof.get("model") or name)
        if ":" in name and not prof.get("model"):
            model_name = name.split(":", 1)[1]
        stale = model_name not in avail
        if provider and str(prof.get("provider") or "").lower() not in ("", provider):
            continue
        if bool(prof.get("stale")) != stale or ("stale" not in prof):
            prof["stale"] = stale
            changed.append(name)
    if changed:
        root = Path(state_dir)
        root.mkdir(parents=True, exist_ok=True)
        _p = root / "model_compat_profiles.json"
        _p.write_text(json.dumps(profiles, ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            os.chmod(_p, 0o600)
        except Exception:
            pass
    return changed


def probe_native_tool_calling_ollama(model: str, host: str = "http://localhost:11434", timeout: int = 60) -> dict[str, Any]:
    """Probe on-demand: verifica tool calling nativo Ollama (/api/chat + tools)."""
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": "Call the tool get_time with timezone=UTC."}],
        "stream": False,
        "tools": [{
            "type": "function",
            "function": {
                "name": "get_time",
                "description": "Get time",
                "parameters": {"type": "object", "properties": {"timezone": {"type": "string"}}, "required": ["timezone"]},
            },
        }],
    }
    req = urllib.request.Request(
        host.rstrip("/") + "/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read())
        ms = int((time.time() - t0) * 1000)
        msg = data.get("message") or {}
        tool_calls = msg.get("tool_calls")
        ok = isinstance(tool_calls, list) and len(tool_calls) > 0
        return {"name": "native_tool_calling", "ok": ok, "ms": ms, "latency_ms": ms,
                "sample": str(tool_calls or msg.get("content", ""))[:120], "mode": "native_ollama_tools"}
    except Exception as e:
        ms = int((time.time() - t0) * 1000)
        err = str(e)[:200]
        return {"name": "native_tool_calling", "ok": False, "ms": ms, "latency_ms": ms,
                "error": err[:120], "error_kind": _classify_error(err), "mode": "native_ollama_tools"}


def render_compat_matrix(profiles: dict[str, Any]) -> str:
    """Matrice testuale (chat/json/tool_schema/native) da profili salvati."""
    rows = ["| Modello | Stato | Liv | Mode | chat | json | tool_schema | native_tools |",
            "|---|---|---:|---|---:|---:|---:|---:|"]
    for name, prof in sorted((profiles or {}).items()):
        if not isinstance(prof, dict):
            continue
        checks = {c.get("name"): c for c in (prof.get("checks") or []) if isinstance(c, dict)}

        def cell(k):
            c = checks.get(k)
            if not c:
                return "?"
            return "OK" if c.get("ok") else "NO"

        native = prof.get("tool_calling_native", "?")
        if native == "supported":
            native = "OK"
        elif native == "unsupported":
            native = "NO"
        stale = " stale" if prof.get("stale") else ""
        rows.append(
            f"| {name}{stale} | {prof.get('status', '?')} | {prof.get('level', '?')} | "
            f"{prof.get('recommended_mode', '?')} | {cell('chat')} | {cell('json')} | {cell('tool_schema')} | {native} |")
    return "\n".join(rows) if len(rows) > 2 else "(nessun profilo)"
