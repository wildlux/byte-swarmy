# -*- coding: utf-8 -*-
"""Profili comportamentali modello/ruolo (separati da compatibilità)."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1


def _key(provider: str, model: str, role: str) -> str:
    p = (provider or "ollama").strip().lower()
    m = (model or "unknown").strip()
    r = (role or "default").strip().lower()
    return f"{p}:{m}:{r}"


def load_behavior_profiles(state_dir: str | Path) -> dict[str, Any]:
    path = Path(state_dir) / "model_behavior_profiles.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def save_behavior_profile(state_dir: str | Path, profile: dict[str, Any]) -> Path:
    root = Path(state_dir)
    root.mkdir(parents=True, exist_ok=True)
    path = root / "model_behavior_profiles.json"
    data = load_behavior_profiles(root)
    prof = dict(profile or {})
    prof.setdefault("schema_version", SCHEMA_VERSION)
    prof.setdefault("provider", "ollama")
    prof.setdefault("role", "default")
    key = _key(prof.get("provider", ""), prof.get("model", "unknown"), prof.get("role", "default"))
    prof["profile_id"] = key
    # mai salvare segreti
    for k in ("api_key", "secret", "token", "password"):
        prof.pop(k, None)
    data[key] = prof
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except Exception:
        pass
    return path


def get_behavior_profile(state_dir: str | Path, provider: str, model: str, role: str) -> dict[str, Any]:
    data = load_behavior_profiles(state_dir)
    prof = data.get(_key(provider, model, role))
    return prof if isinstance(prof, dict) else {}


def list_behavior_profiles(state_dir: str | Path) -> list[dict[str, Any]]:
    data = load_behavior_profiles(state_dir)
    return [v for v in data.values() if isinstance(v, dict)]


def validate_behavior_profile(profile: dict[str, Any]) -> list[str]:
    errs = []
    if not isinstance(profile, dict):
        return ["profile must be object"]
    if not str(profile.get("model") or "").strip():
        errs.append("model required")
    role = str(profile.get("role") or "default")
    if role not in {"default", "chat", "planner", "worker_coder", "worker_general", "orchestrator"}:
        errs.append("role invalid")
    # safety guard: non permettere chiavi che sembrano disattivare sicurezza
    for bad in ("disable_sandbox", "disable_safe_mode", "disable_audit_gate"):
        if profile.get(bad):
            errs.append(f"{bad} not allowed")
    return errs


def apply_behavior_profile(state_dir: str | Path, profile: dict[str, Any]) -> dict[str, Any]:
    """Apply guidata: valida, backup, salva atomico. Nessun bypass sicurezza."""
    errs = validate_behavior_profile(profile)
    if errs:
        return {"ok": False, "errors": errs}
    root = Path(state_dir)
    root.mkdir(parents=True, exist_ok=True)
    path = root / "model_behavior_profiles.json"
    backup = None
    if path.exists():
        backup = root / "model_behavior_profiles.json.bak"
        backup.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    save_behavior_profile(root, profile)
    return {"ok": True, "path": str(path), "backup": str(backup) if backup else None}


def rollback_behavior_profiles(state_dir: str | Path) -> dict[str, Any]:
    root = Path(state_dir)
    path = root / "model_behavior_profiles.json"
    backup = root / "model_behavior_profiles.json.bak"
    if not backup.exists():
        return {"ok": False, "error": "no backup"}
    path.write_text(backup.read_text(encoding="utf-8"), encoding="utf-8")
    return {"ok": True, "restored": str(path)}


def preview_behavior_diff(current: dict[str, Any], proposed: dict[str, Any]) -> dict[str, Any]:
    """Diff read-only tra profilo corrente e proposto (nessuna apply)."""
    cur = current or {}
    prop = proposed or {}
    keys = sorted(set(cur.keys()) | set(prop.keys()))
    changes = []
    for k in keys:
        if cur.get(k) != prop.get(k):
            changes.append({"field": k, "from": cur.get(k), "to": prop.get(k)})
    return {"changed": bool(changes), "changes": changes}
