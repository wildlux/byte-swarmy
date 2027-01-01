# -*- coding: utf-8 -*-
"""Profili comportamentali modello/ruolo (separati da compatibilità)."""
from __future__ import annotations

import json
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
    return path


def get_behavior_profile(state_dir: str | Path, provider: str, model: str, role: str) -> dict[str, Any]:
    data = load_behavior_profiles(state_dir)
    prof = data.get(_key(provider, model, role))
    return prof if isinstance(prof, dict) else {}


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
