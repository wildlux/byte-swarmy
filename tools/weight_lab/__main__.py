"""Entrypoint `python -m tools.weight_lab` / `python tools/weight_lab`."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.weight_lab.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
