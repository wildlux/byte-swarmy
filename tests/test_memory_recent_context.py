"""Test build_context: il troncamento deve preservare gli eventi recenti."""
from __future__ import annotations

import logging
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.memory import AgentMemory  # noqa: E402


def test_build_context_tronca_mantenendo_eventi_recenti():
    d = Path(tempfile.mkdtemp(prefix="bsw-memctx-"))
    mem = AgentMemory("m1", d, None, logging.getLogger("test-mem"))
    for i in range(40):
        mem.short_term.append({
            "type": "tool", "content": f"EV-{i}-" + "x" * 200, "ts": i,
        })
    ctx = mem.build_context(max_tokens=100)
    assert "EV-39" in ctx
    assert "EV-0-" not in ctx
