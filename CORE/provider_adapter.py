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
