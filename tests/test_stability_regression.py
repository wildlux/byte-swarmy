"""Regressione stabilità: 100 iterazioni memoria, riavvio, limiti attivi."""
from __future__ import annotations

import logging
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.memory import AgentMemory  # noqa: E402


class _SummaryModel:
    def __init__(self):
        self.calls = 0

    def call(self, **kwargs):
        self.calls += 1
        return f"riassunto-{self.calls}"


def test_cento_iterazioni_memoria_resta_limitata_e_sopravvive_al_riavvio():
    state = Path(tempfile.mkdtemp(prefix="bsw-stress-"))
    log = logging.getLogger("test-stress")
    model = _SummaryModel()
    mem = AgentMemory("stress", state, model, log)

    for i in range(100):
        mem.add_event({"type": "tool", "content": f"evento-{i}"})

    assert model.calls >= 2, "la compattazione non è scattata"
    assert len(mem.working) <= mem.WORKING_MAX_EVENTS
    assert len(mem.short_term) <= mem.SHORT_TERM_MAX_EVENTS
    assert len(mem.long_term) <= mem.LONG_TERM_MAX_SUMMARIES
    active = mem.provider.get_events("stress")
    assert len(active) <= mem.WORKING_MAX_EVENTS

    riavvio = AgentMemory("stress", state, model, log)
    assert len(riavvio.working) <= mem.WORKING_MAX_EVENTS
    assert len(riavvio.long_term) <= mem.LONG_TERM_MAX_SUMMARIES
    assert riavvio.long_term, "i riassunti persistiti devono tornare al riavvio"
    assert riavvio.working[-1]["content"] == "evento-99"
