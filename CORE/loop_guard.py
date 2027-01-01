# -*- coding: utf-8 -*-
"""Loop guard: fingerprint normalizzati delle azioni e cicli alternati.

Il breaker del Worker confronta le azioni ripetute. Confrontare gli args
grezzi non basta: lo stesso path con ``./`` o con slash inverso, spazi in
coda o contenuti con CRLF producono fingerprint diverse e aggirano il
guard. Inoltre una sequenza A-B-A-B non fa scattare il contatore per
singola azione (A e B compaiono solo 2 volte) pur essendo un loop.

Funzioni pure, nessun I/O.
"""
from __future__ import annotations

import json
import posixpath
import re
from typing import Any, Optional, Sequence

_PATH_SAFE_RE = re.compile(r"^[A-Za-z0-9_@.+\-/\\]+$")


def normalize_text(value: str) -> str:
    """Normalizza newline e spazi accidentali, preservando il contenuto."""
    text = str(value or "").replace("\r\n", "\n").replace("\r", "\n")
    stripped = text.strip()
    if (stripped and "\n" not in stripped
            and not any(ch.isspace() for ch in stripped)
            and _PATH_SAFE_RE.match(stripped)
            and ("/" in stripped or "\\" in stripped or "." in stripped)):
        candidate = stripped.replace("\\", "/")
        normalized = posixpath.normpath(candidate)
        if normalized.startswith("./"):
            normalized = normalized[2:]
        return normalized
    return "\n".join(line.rstrip() for line in text.split("\n")).strip()


def normalize_value(value: Any) -> Any:
    """Normalizza ricorsivamente args (path, stringhe, numeri, dict)."""
    if isinstance(value, str):
        return normalize_text(value)
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else value
    if isinstance(value, dict):
        return {str(k): normalize_value(v)
                for k, v in sorted(value.items(), key=lambda kv: str(kv[0]))}
    if isinstance(value, (list, tuple)):
        return [normalize_value(v) for v in value]
    return str(value)


def action_fingerprint(tool_name: Any, args: Any) -> str:
    """Fingerprint stabile di un'azione (tool canonico + args normalizzati)."""
    tool = str(tool_name or "").strip().lower()
    normalized = normalize_value(args)
    try:
        payload = json.dumps(
            normalized, sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, default=str,
        )
    except Exception:
        payload = repr(normalized)
    return f"{tool}:{payload}"


def detect_alternating_cycle(
    fingerprints: Sequence[str], *, cycles: int = 2,
) -> Optional[tuple[str, str]]:
    """Rileva una coda A-B-A-B... (``cycles`` coppie) con A != B.

    Ritorna la coppia (A, B) se rilevata, altrimenti ``None``.
    """
    try:
        needed = max(2, int(cycles) * 2)
    except (TypeError, ValueError):
        needed = 4
    seq = list(fingerprints or ())
    if len(seq) < needed:
        return None
    window = seq[-needed:]
    first, second = window[0], window[1]
    if first == second:
        return None
    for idx, fp in enumerate(window):
        expected = first if idx % 2 == 0 else second
        if fp != expected:
            return None
    return first, second
