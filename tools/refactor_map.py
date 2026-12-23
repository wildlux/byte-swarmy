#!/usr/bin/env python3
"""Mappa deterministica per refactoring dinamico.

Trova definizioni, call-site e file candidati per un simbolo/logica.
Uso:
  python3 tools/refactor_map.py --root <dir> --symbol validate_input
  python3 tools/refactor_map.py --root <dir> --pattern "age < 0|ValueError"
"""
from __future__ import annotations
import argparse, ast, os, re
from pathlib import Path


def iter_py_files(root: Path):
    for p in sorted(root.rglob("*.py")):
        if any(part in {".git", ".venv", "__pycache__", ".byteswarm"} for part in p.parts):
            continue
        yield p


def map_symbol(root: Path, symbol: str) -> dict:
    defs, calls, strings = [], [], []
    for p in iter_py_files(root):
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        rel = str(p.relative_to(root))
        for i, line in enumerate(text.splitlines(), 1):
            if re.search(rf"\bdef\s+{re.escape(symbol)}\b", line):
                defs.append({"file": rel, "line": i, "text": line.strip()})
            if re.search(rf"\b{re.escape(symbol)}\s*\(", line) and not re.search(rf"\bdef\s+{re.escape(symbol)}\b", line):
                calls.append({"file": rel, "line": i, "text": line.strip()})
        if symbol in text:
            strings.append(rel)
    return {"symbol": symbol, "definitions": defs, "calls": calls, "files_containing": strings}


def map_pattern(root: Path, pattern: str) -> dict:
    rx = re.compile(pattern)
    hits = []
    for p in iter_py_files(root):
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        rel = str(p.relative_to(root))
        for i, line in enumerate(text.splitlines(), 1):
            if rx.search(line):
                hits.append({"file": rel, "line": i, "text": line.strip()})
    return {"pattern": pattern, "hits": hits}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--symbol", help="nome funzione/simbolo da mappare")
    ap.add_argument("--pattern", help="regex da cercare (logica da estrarre)")
    args = ap.parse_args()
    root = Path(args.root).resolve()
    if not args.symbol and not args.pattern:
        ap.error("serve --symbol o --pattern")
    out = {"root": str(root)}
    if args.symbol:
        out["symbol_map"] = map_symbol(root, args.symbol)
    if args.pattern:
        out["pattern_map"] = map_pattern(root, args.pattern)
    import json
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
