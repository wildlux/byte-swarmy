# -*- coding: utf-8 -*-
"""MCE-4: adapter minimo per endpoint OpenAI-compatible (on-demand)."""
from __future__ import annotations

import ipaddress
import json
import socket
import urllib.request
from urllib.parse import urlparse
from typing import Any, Protocol


class ProviderAdapter(Protocol):
    """Interfaccia minima provider (MCE)."""

    def discover_models(self) -> list[dict[str, Any]]: ...
    def generate(self, model: str, prompt: str, system: str = "", timeout: int = 60, max_tokens: int = 256) -> str: ...


def _is_forbidden_ip(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return True
    return bool(
        addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_reserved
        or addr.is_multicast or addr.is_unspecified
    )


def validate_provider_url(base_url: str, *, allow_local_http: bool = False, allow_private: bool = False) -> str:
    """Valida base_url provider (SEC-006). Fail-closed."""
    raw = str(base_url or "").strip()
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("invalid provider base_url")
    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise ValueError("invalid provider host")
    if host in {"localhost", "metadata.google.internal"} or host.endswith(".local") or host.endswith(".internal"):
        local_ok = host == "localhost"
        if not (allow_local_http and local_ok):
            raise ValueError("provider host not allowed")
    try:
        ip = ipaddress.ip_address(host)
        ips = [str(ip)]
    except ValueError:
        try:
            infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
            ips = list({str(i[4][0]) for i in infos if i and i[4]})
        except Exception as e:
            raise ValueError(f"provider DNS resolve failed: {e}") from e
    if not ips:
        raise ValueError("provider DNS resolve empty")
    if parsed.scheme == "http" and not allow_local_http and not allow_private:
        raise ValueError("http provider requires explicit local/allow_private policy")
    for ip in ips:
        if _is_forbidden_ip(ip):
            if allow_local_http and ipaddress.ip_address(ip).is_loopback:
                continue
            if allow_private:
                continue
            raise ValueError("provider IP not allowed")
    if parsed.scheme == "http":
        # only loopback for local http unless allow_private
        for ip in ips:
            if not ipaddress.ip_address(ip).is_loopback and not allow_private:
                raise ValueError("non-loopback http provider not allowed")
    return raw.rstrip("/")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None



def call_openai_compatible(base_url: str, model: str, prompt: str,
                           system: str = "", timeout: int = 60,
                           max_tokens: int = 256, api_key: str = "",
                           allow_local_http: bool = False, allow_private: bool = False) -> str:
    """Chiamata semplice a /v1/chat/completions (LM Studio/vLLM/llama.cpp)."""
    safe_base = validate_provider_url(base_url, allow_local_http=allow_local_http, allow_private=allow_private)
    url = safe_base + "/v1/chat/completions"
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
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
    )
    opener = urllib.request.build_opener(_NoRedirect)
    with opener.open(req, timeout=timeout) as resp:
        raw = resp.read(2_000_000)
        data = json.loads(raw.decode("utf-8", errors="replace"))
    choices = data.get("choices") or []
    if not choices:
        return ""
    msg = choices[0].get("message") or {}
    return str(msg.get("content") or "")


def list_openai_compatible_models(base_url: str, timeout: int = 10, api_key: str = "",
                                  allow_local_http: bool = False, allow_private: bool = False) -> list[dict[str, Any]]:
    """Elenca modelli da endpoint OpenAI-compatible (/v1/models)."""
    safe_base = validate_provider_url(base_url, allow_local_http=allow_local_http, allow_private=allow_private)
    url = safe_base + "/v1/models"
    headers = {"Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(url, headers=headers)
    opener = urllib.request.build_opener(_NoRedirect)
    with opener.open(req, timeout=timeout) as resp:
        raw = resp.read(2_000_000)
        data = json.loads(raw.decode("utf-8", errors="replace"))
    items = data.get("data") or data.get("models") or []
    out = []
    for item in items:
        if not isinstance(item, dict):
            continue
        name = str(item.get("id") or item.get("name") or "").strip()
        if name:
            out.append({"name": name, "provider": "openai-compatible"})
    return out


class OpenAICompatibleAdapter:
    """Adapter minimo OpenAI-compatible."""

    def __init__(self, base_url: str, timeout: int = 60, api_key: str = "",
                 allow_local_http: bool = False, allow_private: bool = False):
        self.base_url = base_url
        self.timeout = timeout
        self.api_key = api_key  # non serializzare nei profili
        self.allow_local_http = allow_local_http
        self.allow_private = allow_private

    def discover_models(self) -> list[dict[str, Any]]:
        return list_openai_compatible_models(self.base_url, timeout=min(self.timeout, 30), api_key=self.api_key,
                                             allow_local_http=self.allow_local_http, allow_private=self.allow_private)

    def generate(self, model: str, prompt: str, system: str = "", timeout: int = 60, max_tokens: int = 256) -> str:
        return call_openai_compatible(self.base_url, model, prompt, system=system,
                                      timeout=timeout or self.timeout, max_tokens=max_tokens, api_key=self.api_key,
                                      allow_local_http=self.allow_local_http, allow_private=self.allow_private)
