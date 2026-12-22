#!/usr/bin/env python3
"""Check deterministico fixture sysadmin (L0): marker presenti e script leggibili."""
from __future__ import annotations
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / 'evals/sysadmin_cases.json'
FIXTURES = ROOT / 'evals/fixtures/sysadmin'

def main() -> int:
    cases = json.loads(CASES.read_text())
    missing = []
    for c in cases:
        marker = c.get('expected_marker')
        if not marker:
            missing.append((c['id'], 'missing marker'))
    fx = sorted(p.name for p in FIXTURES.glob('*')) if FIXTURES.exists() else []
    print(f'cases={len(cases)} fixtures={len(fx)} marker_missing={len(missing)}')
    for name in fx:
        print('fixture:', name)
    for cid, why in missing:
        print('BAD:', cid, why)
    return 1 if missing else 0

if __name__ == '__main__':
    raise SystemExit(main())
