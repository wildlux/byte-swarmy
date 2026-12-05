"""test_circuit_panel.py — pannello circuiti SVG (smoke offscreen)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt6.QtWidgets import QApplication  # noqa: E402
_app = QApplication.instance() or QApplication(sys.argv[:1] + ["-platform", "offscreen"])

from GUI.circuit_panel import CircuitPanel  # noqa: E402


def test_circuit_panel_generates_svg(tmp_path):
    p = CircuitPanel()
    out = tmp_path / "c.svg"
    p._out = out
    p._generate(out)
    assert out.exists()
    text = out.read_text(encoding="utf-8")
    assert "<svg" in text
    assert "✅" in p._status.text()
