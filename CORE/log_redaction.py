# -*- coding: utf-8 -*-
"""Redazione best-effort di segreti da log/report (Fase 1)."""
from __future__ import annotations

import re

_PATTERNS = [
    re.compile(r"(-----BEGIN [A-Z ]*PRIVATE KEY-----)(.*?)(-----END [A-Z ]*PRIVATE KEY-----)", re.DOTALL),
    re.compile(r"\b(AKIA[0-9A-Z]{16})\b"),
    re.compile(r"\b(ghp_[A-Za-z0-9]{20,})\b"),
    re.compile(r"\b(xox[baprs]-[A-Za-z0-9-]{10,})\b"),
    re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9._\-]{16,}"),
    re.compile(r"(?i)\b(api[_-]?key|token|secret|password|passwd|pwd)\s*[:=]\s*([^\s\"',]{6,})"),
]

_REPLACEMENT = "[REDACTED]"


def redact_secrets(text: str) -> str:
    if not text:
        return text
    out = str(text)
    # private key blocks
    out = _PATTERNS[0].sub(r"\1[REDACTED]\3", out)
    for pat in _PATTERNS[1:4]:
        out = pat.sub(_REPLACEMENT, out)
    # bearer
    out = _PATTERNS[4].sub(r"\1" + _REPLACEMENT, out)
    # key=value style
    out = _PATTERNS[5].sub(lambda m: f"{m.group(1)}={_REPLACEMENT}", out)
    return out
