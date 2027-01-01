#!/usr/bin/env python3
"""Stampa matrice compatibilità modelli da profili salvati (read-only)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.model_compat import load_compat_profiles, render_compat_matrix  # noqa: E402


def main() -> int:
    profiles = load_compat_profiles(ROOT / "state")
    print(render_compat_matrix(profiles))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
