#!/usr/bin/env python3
"""Scansione best-effort di segreti in log/state/report (Fase 1/9)."""
from __future__ import annotations
import argparse, json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PATTERNS = {
    "private_key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "aws_key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "github_token": re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"),
    "bearer": re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._\-]{16,}"),
    "secret_assign": re.compile(r"(?i)\b(api[_-]?key|token|secret|password|passwd)\s*[:=]\s*[^\s\"',]{8,}"),
}
SKIP = {".git", ".venv", "__pycache__", "node_modules"}
TEXT_EXT = {".log", ".json", ".jsonl", ".txt", ".md", ".toml", ".yaml", ".yml"}


def scan_paths(paths):
    hits = []
    for base in paths:
        p = Path(base)
        if not p.exists():
            continue
        files = [p] if p.is_file() else [x for x in p.rglob("*") if x.is_file()]
        for f in files:
            if any(part in SKIP for part in f.parts):
                continue
            if f.suffix.lower() not in TEXT_EXT and f.name not in {"tasks.db"}:
                continue
            if f.suffix == ".db":
                continue
            try:
                text = f.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            for name, pat in PATTERNS.items():
                m = pat.search(text)
                if m:
                    hits.append({"file": str(f), "pattern": name, "sample": "[REDACTED]"})
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="*", default=["logs", "state"])
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    roots = [ROOT / p if not Path(p).is_absolute() else Path(p) for p in args.paths]
    hits = scan_paths(roots)
    out = {"ok": len(hits) == 0, "hits": hits, "count": len(hits)}
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(f"SECRET_SCAN hits={len(hits)}")
        for h in hits[:20]:
            print(f"- {h['pattern']}: {h['file']}")
    return 1 if hits else 0


if __name__ == "__main__":
    raise SystemExit(main())
