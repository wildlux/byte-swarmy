"""Conftest root — robustezza della collection pytest.

- Qt sempre offscreen, un solo QApplication condiviso (fixture ``qapp``).
- Ignora ``tests/archiviati/`` (esperimenti storici; un file lì dentro è
  troncato su disco e romperebbe l'exit code dell'intera run) e ``project/``
  (workspace runtime dei worker, non test del repository).
- Garantisce che la root del repo sia in sys.path anche quando pytest
  viene invocato da fuori (pytest /abs/path/byte-swarmy/tests).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def qapp():
    """QApplication singleton, riutilizzato da tutti i test GUI."""
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app


collect_ignore = [
    str(ROOT / "tests" / "archiviati"),
    str(ROOT / "project"),
]
