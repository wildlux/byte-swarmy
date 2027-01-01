# -*- coding: utf-8 -*-
"""MCE-4: adapter minimo per endpoint OpenAI-compatible (on-demand)."""
from __future__ import annotations

import json
import urllib.request
from typing import Any


def call_openai_compatible(base_url: str, model: str, prompt: str,
                           system: str = "", timeout: int = 60,
                           max_tokens: int = 256) -> str:
    """Chiamata semplice a /v1/chat/completions (LM Studio/vLLM/llama.cpp)."""
    url = base_url.rstrip("/") + "/v1/chat/completions"
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "stream": False,
        "max_tokens": max_tokens,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read())
    choices = data.get("choices") or []
    if not choices:
        return ""
    msg = choices[0].get("message") or {}
    return str(msg.get("content") or "")


def list_openai_compatible_models(base_url: str, timeout: int = 10) -> list[dict[str, Any]]:
    """Elenca modelli da endpoint OpenAI-compatible (/v1/models)."""
    url = base_url.rstrip("/") + "/v1/models"
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read())
    items = data.get("data") or data.get("models") or []
    out = []
    for item in items:
        if not isinstance(item, dict):
            continue
        name = str(item.get("id") or item.get("name") or "").strip()
        if name:
            out.append({"name": name, "provider": "openai-compatible"})
    return out
