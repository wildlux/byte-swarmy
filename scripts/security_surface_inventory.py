#!/usr/bin/env python3
"""Inventario superficie esecuzione/file (Fase 0/3 hardening). Solo scansione statica."""
from __future__ import annotations
import re, json
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
PATTERNS = {
    "subprocess": re.compile(r"\b(subprocess\.|Popen\(|os\.system\(|os\.popen\()"),
    "dynamic_exec": re.compile(r"\b(eval\(|exec\(|compile\()"),
    "file_read": re.compile(r"\b(open\(|read_text\(|read_bytes\(|Path\([^)]*\)\.read_)"),
    "file_write": re.compile(r"\b(write_text\(|write_bytes\(|open\([^)]*['\"]w)"),
    "network": re.compile(r"\b(urllib\.request|requests\.|socket\.|http\.client|aiohttp)"),
}
SCAN_DIRS = ["CORE", "SAFETY", "GUI", "tools", "scripts", "RAG", "MCP"]

def scan():
    rows = []
    for d in SCAN_DIRS:
        base = ROOT / d
        if not base.exists():
            continue
        for p in sorted(base.rglob("*.py")):
            try:
                text = p.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            hits = {k: len(v.findall(text)) for k, v in PATTERNS.items()}
            if any(hits.values()):
                rows.append({"file": str(p.relative_to(ROOT)), **hits, "total": sum(hits.values())})
    rows.sort(key=lambda r: (-r["total"], r["file"]))
    return rows

def main():
    rows = scan()
    out = ROOT / "docs" / "SECURITY_SURFACE_INVENTORY.md"
    lines = ["# Security Surface Inventory (static scan)", "", f"Files with hits: {len(rows)}", "",
             "| File | subprocess | dynamic_exec | file_read | file_write | network | total |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for r in rows[:120]:
        lines.append(f"| `{r['file']}` | {r['subprocess']} | {r['dynamic_exec']} | {r['file_read']} | {r['file_write']} | {r['network']} | {r['total']} |")
    totals = {k: sum(r[k] for r in rows) for k in PATTERNS}
    lines += ["", "## Totals", ""]
    for k,v in totals.items():
        lines.append(f"- {k}: {v}")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"files": len(rows), **totals, "out": str(out.relative_to(ROOT))}, ensure_ascii=False))

if __name__ == "__main__":
    main()
