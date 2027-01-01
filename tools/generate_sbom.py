#!/usr/bin/env python3
"""Genera SBOM minimale (JSON) dai pacchetti installati nel venv."""
from __future__ import annotations
import json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def main():
    r = subprocess.run([sys.executable, "-m", "pip", "list", "--format=json"],
                       capture_output=True, text=True, timeout=60)
    pkgs = json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else []
    sbom = {
        "bomFormat": "CycloneDX-minimal",
        "specVersion": "1.5",
        "version": 1,
        "components": [
            {"type": "library", "name": p.get("name"), "version": p.get("version")}
            for p in pkgs if isinstance(p, dict)
        ],
    }
    out = ROOT / "docs" / "SBOM.json"
    out.write_text(json.dumps(sbom, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"SBOM: {len(sbom['components'])} components -> {out}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
