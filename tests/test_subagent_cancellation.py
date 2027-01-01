# -*- coding: utf-8 -*-
"""Punto 6: cancellation cooperativa blocca nuove tool call."""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.memory import AgentMemory  # noqa: E402
from CORE.tools import ToolSet  # noqa: E402
from CORE.worker import Worker  # noqa: E402

logger = logging.getLogger("test-subagent-cancel")
logger.addHandler(logging.NullHandler())


class _Model:
    def __init__(self, replies):
        self.replies = list(replies)
        self.worker = None

    def call_streaming(self, **kwargs):
        # Simula timeout/cancel arrivato mentre il modello stava rispondendo.
        if self.worker is not None:
            self.worker.cancel_event.set()
        if self.replies:
            return self.replies.pop(0)
        return json.dumps({"thought": "x", "action": "none", "args": [], "done": True, "result": "ok"})

    def call(self, **kwargs):
        return self.call_streaming(**kwargs)


def test_cancel_before_mutating_tool(tmp_path):
    project = tmp_path / "project"
    state = tmp_path / "state"
    project.mkdir()
    state.mkdir()
    cfg = {
        "paths": {"project_root": str(project), "state_dir": str(state)},
        "routing": {"max_file_size_readable": 50_000, "timeout_bash": 5},
        "security": {"enabled": True, "max_output_chars": 5_000,
                     "max_file_size_write": 200_000,
                     "max_file_size_bytes": 2_000_000,
                     "max_memory_mb": 256},
    }
    tools = ToolSet(cfg, logger)
    memory = AgentMemory("sub-cancel", state, None, logger)
    model = _Model([json.dumps({"thought": "scrivo", "action": "write_file",
                                "args": ["x.txt", "ciao"], "done": False})])
    worker = Worker("sub-cancel", "worker_coder", tools, memory, model, logger)
    model.worker = worker

    result = worker.execute({"id": "t1", "title": "t", "description": "d"})

    assert "CANCELLED" in result
    assert not (project / "x.txt").exists()
