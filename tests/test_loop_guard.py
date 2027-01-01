# -*- coding: utf-8 -*-
"""Punto 5 — loop guard: fingerprint normalizzati + cicli alternati."""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.loop_guard import (  # noqa: E402
    action_fingerprint,
    detect_alternating_cycle,
    normalize_text,
    normalize_value,
)
from CORE.memory import AgentMemory  # noqa: E402
from CORE.tools import ToolSet  # noqa: E402
from CORE.worker import Worker  # noqa: E402

logger = logging.getLogger("test-loop-guard")
logger.addHandler(logging.NullHandler())


class _ScriptedModel:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def call_streaming(self, **kwargs):
        self.calls.append({"prompt": kwargs.get("prompt", ""),
                           "system": kwargs.get("system", "")})
        if self.replies:
            return self.replies.pop(0)
        return json.dumps({"thought": "fine", "action": "none", "args": [],
                           "done": True, "result": "fatto"})

    def call(self, **kwargs):
        return self.call_streaming(**kwargs)


def _worker(tmp_path, replies):
    project = tmp_path / "project"
    state = tmp_path / "state"
    project.mkdir(exist_ok=True)
    state.mkdir(exist_ok=True)
    (project / "a.txt").write_text("ciao\n", encoding="utf-8")
    cfg = {
        "paths": {"project_root": str(project), "state_dir": str(state)},
        "routing": {"max_file_size_readable": 50_000, "timeout_bash": 5},
        "security": {"enabled": True, "max_output_chars": 5_000,
                     "max_file_size_write": 200_000,
                     "max_file_size_bytes": 2_000_000,
                     "max_memory_mb": 256},
    }
    tools = ToolSet(cfg, logger)
    memory = AgentMemory("loop-test", state, None, logger)
    model = _ScriptedModel(replies)
    worker = Worker("loop-test", "worker_coder", tools, memory, model, logger)
    return worker, model, project


def _action(tool, *args):
    return json.dumps({"thought": "x", "action": tool, "args": list(args),
                       "done": False})


def test_normalize_path_e_testo_equivalenti():
    assert normalize_text("./src/../src/main.py") == "src/main.py"
    assert normalize_text("src\\main.py") == "src/main.py"
    assert normalize_text("  main.py  ") == "main.py"
    # contenuto multi-linea: normalizza CRLF ma non lo tratta come path
    assert normalize_text("a\r\nb\r\n") == "a\nb"
    assert normalize_value({"p": "./x.py", "n": 1.0}) == {"p": "x.py", "n": 1}


def test_action_fingerprint_stabile_su_variazioni_cosmetiche():
    a = action_fingerprint("Read_File", ["./project/../project/main.py"])
    b = action_fingerprint("read_file", ["project/main.py"])
    c = action_fingerprint("read_file", ["project/main.py "])
    d = action_fingerprint("read_file", ["project/MAIN.py"])
    assert a == b == c
    # case del contenuto/path significativo resta distinto
    assert d != a
    # args con CRLF normalizzati (contenuto, non path)
    w1 = action_fingerprint("write_file", ["main.py", "print('x')\r\n"])
    w2 = action_fingerprint("write_file", ["./main.py", "print('x')\n"])
    assert w1 == w2


def test_detect_alternating_cycle():
    assert detect_alternating_cycle(["A", "B", "A", "B"], cycles=2) == ("A", "B")
    # non cicla se stesso elemento
    assert detect_alternating_cycle(["A", "A", "A", "A"], cycles=2) is None
    # troppo corto
    assert detect_alternating_cycle(["A", "B", "A"], cycles=2) is None
    # ciclo lungo: controlla la coda
    assert detect_alternating_cycle(["X", "A", "B", "A", "B"], cycles=2) == ("A", "B")
    # non alternato
    assert detect_alternating_cycle(["A", "B", "B", "A"], cycles=2) is None


def test_worker_normalized_repeat_blocca_loop(tmp_path):
    # Stesso file, argomenti cosmeticamente diversi: deve contare come repeat.
    replies = [
        _action("read_file", "a.txt"),
        _action("read_file", "./a.txt"),
        _action("read_file", "a.txt "),
        # dopo pivot il modello ripete ancora -> altri pivot fino allo stop
        _action("read_file", "a.txt"),
        _action("read_file", "./a.txt"),
        _action("read_file", "a.txt"),
        _action("read_file", "./a.txt"),
        _action("read_file", "a.txt"),
        _action("read_file", "./a.txt"),
        _action("read_file", "a.txt"),
    ]
    worker, model, _ = _worker(tmp_path, replies)
    result = worker.execute({"id": "lg-1", "title": "leggi", "description": "leggi a.txt"})

    assert "circuit breaker" in result.lower() or "ERROR" in result
    # Non deve aver consumato tutte le risposte: il guard deve fermarlo prima.
    assert len(model.calls) < len(replies)
    history = worker.memory.get_history()
    assert any(e.get("type") in {"circuit_breaker_stop", "fallback_done"}
               for e in history)


def test_worker_alternating_cycle_rilevato(tmp_path):
    # A,B,A,B non raggiunge mai count>=3 per singola azione: serve cycle guard.
    replies = []
    for _ in range(12):
        replies.append(_action("read_file", "a.txt"))
        replies.append(_action("list_dir", "."))
    worker, model, _ = _worker(tmp_path, replies)
    result = worker.execute({"id": "lg-2", "title": "loop", "description": "ispeziona"})

    assert "circuit breaker" in result.lower() or "ERROR" in result
    # Deve fermarsi molto prima di 24 chiamate.
    assert len(model.calls) <= 14
    history = worker.memory.get_history()
    assert any(e.get("type") == "circuit_breaker_stop" for e in history)
