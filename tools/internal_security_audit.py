#!/usr/bin/env python3
"""Audit difensivo interno (read-only): trova pattern rischiosi nel codice.

Uso:
  python3 tools/internal_security_audit.py [path ...]
Senza argomenti scansiona CORE/ GUI/ tools/.
Exit code 1 se trova HIGH.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIRS = [ROOT / "CORE", ROOT / "GUI", ROOT / "tools"]

RULES = [
    ("HIGH", re.compile(r"\beval\s*\("), "eval()"),
    ("HIGH", re.compile(r"\bexec\s*\("), "exec()"),
    ("HIGH", re.compile(r"subprocess\.(Popen|run|call)\(.*shell\s*=\s*True", re.S), "subprocess shell=True"),
    ("HIGH", re.compile(r"\bos\.system\s*\("), "os.system()"),
    ("MED", re.compile(r"pickle\.load\s*\("), "pickle.load()"),
    ("MED", re.compile(r"yaml\.load\s*\([^)]*\)"), "yaml.load() senza SafeLoader?"),
    ("MED", re.compile(r"verify\s*=\s*False"), "TLS verify=False"),
    ("MED", re.compile(r"AKIA[0-9A-Z]{16}"), "possibile AWS key"),
    ("MED", re.compile(r"-----BEGIN (RSA|EC|OPENSSH) PRIVATE KEY-----"), "private key"),
    ("LOW", re.compile(r"\bprint\s*\("), "print() (preferire logger)"),
]

SKIP_SUFFIXES = {".png", ".jpg", ".svg", ".pyc", ".sqlite", ".db"}
SKIP_PARTS = {"__pycache__", ".git", ".venv", "state", "data/state"}


def iter_files(paths: list[Path]):
    for p in paths:
        if p.is_file():
            yield p
            continue
        for f in p.rglob("*"):
            if not f.is_file():
                continue
            if f.suffix.lower() in SKIP_SUFFIXES:
                continue
            if any(part in SKIP_PARTS for part in f.parts):
                continue
            if f.suffix.lower() in {".py", ".sh", ".md", ".toml", ".json", ".yml", ".yaml"}:
                yield f


def scan_file(path: Path):
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return []
    findings = []
    for i, line in enumerate(text.splitlines(), 1):
        # skip comments-only simple noise for LOW print
        for sev, rx, label in RULES:
            if rx.search(line):
                if sev == "LOW" and "/tests/" in str(path):
                    continue
                findings.append((sev, path, i, label, line.strip()[:160]))
    return findings


def main(argv: list[str]) -> int:
    args = [Path(a) for a in argv[1:]] or DEFAULT_DIRS
    findings = []
    for f in iter_files(args):
        findings.extend(scan_file(f))
    high = [x for x in findings if x[0] == "HIGH"]
    med = [x for x in findings if x[0] == "MED"]
    low = [x for x in findings if x[0] == "LOW"]
    for sev, path, i, label, line in findings[:200]:
        rel = path.relative_to(ROOT) if str(path).startswith(str(ROOT)) else path
        print(f"[{sev}] {rel}:{i} {label} :: {line}")
    print(f"---")
    print(f"findings={len(findings)} high={len(high)} med={len(med)} low={len(low)}")
    return 1 if high else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
