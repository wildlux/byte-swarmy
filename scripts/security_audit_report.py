#!/usr/bin/env python3
"""Audit rapido sicurezza (read-only): trova pattern sensibili nel codice."""
from __future__ import annotations

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent.parent
PATTERNS = {
    "subprocess": re.compile(r"\bsubprocess\."),
    "os_system": re.compile(r"\bos\.system\("),
    "shell_true": re.compile(r"shell\s*=\s*True"),
    "eval_exec": re.compile(r"\b(eval|exec)\("),
    "socket": re.compile(r"\bsocket\."),
    "requests": re.compile(r"\brequests\.(get|post|put|delete|patch|head|request|Session)\("),
}
INCLUDE = ["CORE", "GUI", "tools", "scripts"]


def main() -> int:
    hits = []
    for base in INCLUDE:
        d = ROOT / base
        if not d.exists():
            continue
        for p in d.rglob("*.py"):
            try:
                lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
            except Exception:
                continue
            for i, line in enumerate(lines, 1):
                for name, rx in PATTERNS.items():
                    if rx.search(line):
                        hits.append((name, str(p.relative_to(ROOT)), i, line.strip()[:160]))
    for name, path, ln, text in hits[:200]:
        print(f"{name}\t{path}:{ln}\t{text}")
    print(f"TOTAL_HITS={len(hits)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
