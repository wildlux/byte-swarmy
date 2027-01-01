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
from CORE.worker_workspace import reset_task_memory  # noqa: E402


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


def test_reset_dopo_eventi_non_resuscita_working_al_riavvio():
    """Riproduce l'audit: dopo reset+riavvio gli eventi attivi non tornano."""
    import sqlite3
    state = Path(tempfile.mkdtemp(prefix="bsw-reset-"))
    log = logging.getLogger("test-reset")
    mem = AgentMemory("reset-audit", state, _SummaryModel(), log)
    for i in range(3):
        mem.add_event({"type": "t", "content": f"stale-{i}"})

    reset_task_memory(mem)
    assert mem.working == []
    assert not mem.short_term

    riavvio = AgentMemory("reset-audit", state, _SummaryModel(), log)
    assert riavvio.working == []
    with sqlite3.connect(riavvio.provider.db_path) as conn:
        archived = conn.execute(
            "SELECT COUNT(*) FROM events WHERE agent_id = ? "
            "AND is_summary = 0 AND archived = 1",
            ("reset-audit",),
        ).fetchone()[0]
    assert archived == 3, "lo storico resta archiviato, non cancellato"


def test_cinquanta_eventi_reset_riavvio_preserva_riassunto():
    state = Path(tempfile.mkdtemp(prefix="bsw-reset50-"))
    log = logging.getLogger("test-reset50")
    model = _SummaryModel()
    mem = AgentMemory("reset-50", state, model, log)
    for i in range(50):
        mem.add_event({"type": "t", "content": f"e{i}"})
    assert len(mem.long_term) == 1
    reset_task_memory(mem)
    assert mem.working == []
    assert len(mem.long_term) == 1

    riavvio = AgentMemory("reset-50", state, _SummaryModel(), log)
    assert riavvio.working == []
    assert len(riavvio.long_term) == 1
    assert "riassunto-1" in (riavvio.long_term[0].get("summary", "")
                             or riavvio.long_term[0].get("content", ""))


def test_cento_compattazioni_ripetute_non_duplicano():
    import sqlite3
    state = Path(tempfile.mkdtemp(prefix="bsw-compact-"))
    log = logging.getLogger("test-compact")
    model = _SummaryModel()
    mem = AgentMemory("compact-100", state, model, log)

    for i in range(100):
        mem.add_event({"type": "t", "content": f"n{i}"})
        mem.compact()
    calls = model.calls
    assert calls == 100
    assert len(mem.long_term) == mem.LONG_TERM_MAX_SUMMARIES

    # Compattazioni senza nuovi eventi non devono creare riassunti duplicati.
    for _ in range(10):
        mem.compact()
    assert model.calls == calls
    with sqlite3.connect(mem.provider.db_path) as conn:
        summaries = conn.execute(
            "SELECT COUNT(*) FROM events WHERE agent_id = ? AND is_summary = 1",
            ("compact-100",),
        ).fetchone()[0]
        active = conn.execute(
            "SELECT COUNT(*) FROM events WHERE agent_id = ? "
            "AND is_summary = 0 AND archived = 0",
            ("compact-100",),
        ).fetchone()[0]
    assert summaries == 100
    assert active == 0

    riavvio = AgentMemory("compact-100", state, _SummaryModel(), log)
    assert len(riavvio.long_term) == 20
    assert riavvio.working == []


def test_cinquanta_task_consecutivi_memoria_controllata():
    state = Path(tempfile.mkdtemp(prefix="bsw-50task-"))
    log = logging.getLogger("test-50task")
    mem = AgentMemory("worker-50", state, _SummaryModel(), log)

    for task_no in range(50):
        reset_task_memory(mem)
        for i in range(3):
            mem.add_event({"type": "tool",
                           "content": f"task{task_no}-evento-{i}"})
        if task_no % 10 == 5:
            mem.compact()
        assert len(mem.working) <= mem.WORKING_MAX_EVENTS
        assert len(mem.short_term) <= mem.SHORT_TERM_MAX_EVENTS
        assert len(mem.long_term) <= mem.LONG_TERM_MAX_SUMMARIES
        assert len(mem.provider.get_events("worker-50")) <= 200

    reset_task_memory(mem)
    riavvio = AgentMemory("worker-50", state, _SummaryModel(), log)
    assert riavvio.working == []
    assert len(riavvio.long_term) <= mem.LONG_TERM_MAX_SUMMARIES


def test_cento_iterazioni_queue_nessun_loop_incontrollato():
    from CORE.task_queue import TaskQueue
    state = Path(tempfile.mkdtemp(prefix="bsw-queue100-"))
    queue = TaskQueue(state, logging.getLogger("test-queue100"))
    tid = queue.add({"title": "loop", "description": "x", "type": "execute"})

    iterations = 0
    while iterations < 100:
        task = queue.next_pending()
        if task is None:
            break
        iterations += 1
        status = queue.fail_with_correction(tid, "errore", "correggi")
        if status == TaskQueue.STATUS_FINAL:
            break

    assert iterations <= 4
    assert queue.next_pending() is None


def test_compattazione_llm_fallita_non_perde_eventi():
    import sqlite3

    class _BoomModel:
        def call(self, **kwargs):
            raise RuntimeError("modello non disponibile")

    state = Path(tempfile.mkdtemp(prefix="bsw-compact-fail-"))
    log = logging.getLogger("test-compact-fail")
    mem = AgentMemory("compact-fail", state, _BoomModel(), log)
    for i in range(3):
        mem.add_event({"type": "tool", "content": f"decisione-{i}"})

    assert mem.compact() is True
    assert len(mem.long_term) == 1
    summary = mem.long_term[0]["summary"]
    assert "deterministic fallback summary" in summary
    for i in range(3):
        assert f"decisione-{i}" in summary

    with sqlite3.connect(mem.provider.db_path) as conn:
        archived = conn.execute(
            "SELECT content FROM events WHERE agent_id = ? "
            "AND is_summary = 0 AND archived = 1 ORDER BY id",
            ("compact-fail",),
        ).fetchall()
    assert [r[0] for r in archived] == [
        "decisione-0", "decisione-1", "decisione-2"]

    riavvio = AgentMemory("compact-fail", state, _BoomModel(), log)
    assert len(riavvio.long_term) == 1
    assert "decisione-2" in riavvio.long_term[0]["summary"]
    assert riavvio.working == []


def test_compattazione_provider_fallita_non_scarta_eventi(monkeypatch):
    state = Path(tempfile.mkdtemp(prefix="bsw-compact-db-"))
    log = logging.getLogger("test-compact-db")
    mem = AgentMemory("compact-db", state, _SummaryModel(), log)
    mem.add_event({"type": "tool", "content": "evento-attivo"})

    real_compact = mem.provider.compact_memory
    monkeypatch.setattr(
        mem.provider, "compact_memory",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("db locked")))
    assert mem.compact() is False
    assert len(mem.working) == 1
    assert not mem.working[0].get("_compacted")
    assert len(mem.provider.get_events("compact-db")) == 1

    monkeypatch.setattr(mem.provider, "compact_memory", real_compact)
    assert mem.compact() is True
    assert len(mem.long_term) == 1
    assert mem.provider.get_events("compact-db") == []
