# -*- coding: utf-8 -*-
"""A1 (2026-11-22): verità della verifica del `done` — test offline, zero LLM.

Le funzioni pure in `CORE/worker.py` classificano lo stato, applicano
l'override esplicito e costruiscono la riga tracciata nel report. Nessun
modello, nessuna rete, nessun file: chiamate deterministiche.
"""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE import feedback_corpus as fc  # noqa: E402
from CORE import worker as w  # noqa: E402
from CORE.memory import AgentMemory  # noqa: E402
from CORE.tools import ToolSet  # noqa: E402


def test_tests_passed_riconosce_pytest_report_reale_non_errori():
    output = """PYTEST REPORT:
exit_code=0
--- stdout ---
.                                                                        [100%]
1 passed in 0.01s
--- stderr ---
"""
    history_entry = f"run_test_suite([]) -> {output[:200]}"
    assert w._tests_passed(output)
    assert w._tests_passed(history_entry)
    assert w._tests_passed("TUTTO OK")
    assert w._tests_passed("all tests passed")
    assert w._tests_passed("FAIL: 0 | ERR: 0")
    assert w._tests_passed("1 passed in 0.01s")


def test_tests_passed_non_confonde_failed_error_e_no_tests():
    assert not w._tests_passed("")
    assert not w._tests_passed("ERROR: no tests/ directory in project")
    assert not w._tests_passed("PYTEST REPORT:\nexit_code=1\n1 passed, 1 failed")
    assert not w._tests_passed("PYTEST REPORT:\nexit_code=1\n1 passed, 1 error")
    assert not w._tests_passed("PYTEST REPORT:\nexit_code=1\n1 passed")
    assert not w._tests_passed("PYTEST REPORT:\nexit_code=0\n1 passed, 1 failed")
    assert not w._tests_passed("PYTEST REPORT:\nexit_code=0\n1 passed, 1 error")
    assert not w._tests_passed("PYTEST REPORT:\nexit_code=0\n0 passed")
    assert not w._tests_passed("1 passed, 1 failed")
    assert not w._tests_passed("1 passed, 1 error")
    assert not w._tests_passed("1 passed, 1 failed, 1 error")


def test_is_test_tool_result_riconosce_alias_test_e_run_test_suite():
    """Il worker usa `test(...)`; la history deve riconoscerlo come runner."""
    assert w._is_test_tool_result({
        "type": "tool_result",
        "content": "test([]) -> PYTEST REPORT:\nexit_code=0\n1 passed in 0.01s",
    })
    assert w._is_test_tool_result({
        "type": "tool_result",
        "content": "run_test_suite([]) -> PYTEST REPORT:\nexit_code=0\n1 passed",
    })
    assert not w._is_test_tool_result({
        "type": "thought", "content": "test([]) -> PYTEST REPORT"})
    assert not w._is_test_tool_result({
        "type": "tool_result", "content": "contest([]) -> ok"})
    assert not w._is_test_tool_result({
        "type": "tool_result",
        "content": "read_file(x) -> run_test_suite([])"})
    assert not w._is_test_tool_result(None)


def test_verified_dopo_test_verde():
    assert w.classify_verification({}, True) == "verified"
    stop, mode = w.verification_gate("verified", False)
    assert (stop, mode) == (True, "verified")
    assert w.verification_report_line("verified", "verified") == ""


def test_import_fail_e_verificato_failed():
    status = w.classify_verification({"mod.py": ["foo"]}, True)
    assert status == "failed"
    stop, mode = w.verification_gate(status, False)
    assert (stop, mode) == (True, "unverified")
    line = w.verification_report_line(status, mode)
    assert "UNVERIFIED" in line and "failed" in line
    assert stop is True  # non si continua all'infinito: imp/export già ritentati


def test_test_fail_e_verificato_failed():
    status = w.classify_verification({}, False)
    assert status == "failed"
    assert w.verification_gate(status, False) == (True, "unverified")
    assert "UNVERIFIED" in w.verification_report_line(status, "unverified")


def test_mai_testato_richiede_verifica():
    status = w.classify_verification({}, None)
    assert status == "not_tested"
    assert w.verification_gate(status, False) == (False, "retry")
    assert w.verification_gate(status, False, retries=2) == (True, "unverified")
    assert w.verification_override({"title": "x"}) is False


def test_not_tested_senza_suite_disponibile_non_ritenta():
    """Eval/testgen off senza tests/: UNVERIFIED subito, zero token extra."""
    assert w.verification_gate(
        "not_tested", False, retries=0, tests_possible=False) == (
            True, "unverified")
    # Con una suite disponibile il comportamento A1 resta invariato.
    assert w.verification_gate(
        "not_tested", False, retries=0, tests_possible=True) == (
            False, "retry")


def test_test_run_unavailable_non_e_un_fallimento():
    assert w._test_run_unavailable(
        "test([]) -> INFO: no tests/ directory in project (eval-x); "
        "test generation is disabled for this task.")
    assert not w._test_run_unavailable(
        "test([]) -> PYTEST REPORT:\nexit_code=0\n1 passed")
    assert not w._test_run_unavailable(
        "run_test_suite([]) -> ERROR: no tests/ directory in project")


def test_integrazione_eval_senza_tests_non_ripete_il_done(tmp_path, monkeypatch):
    """Con testgen off e nessuna suite: write+done chiude in 2 chiamate."""
    monkeypatch.chdir(tmp_path)

    class WriteDoneModel:
        def __init__(self):
            self.calls = 0
            self.replies = [
                json.dumps({"thought": "scrivo", "action": "write_file",
                            "args": ["calcolo.py",
                                     "def add(a, b):\n    return a + b\n"],
                            "done": False}),
                json.dumps({"thought": "fine", "action": "none",
                            "args": [], "done": True, "result": "fatto"}),
            ]

        def call_streaming(self, **kwargs):
            self.calls += 1
            yield self.replies.pop(0)

    state = tmp_path / "state"
    project = tmp_path / "project"
    state.mkdir(parents=True, exist_ok=True)
    project.mkdir()
    cfg = {"paths": {"project_root": str(project), "state_dir": str(state)},
           "models": {"worker": {"name": "fake:1b"}}, "security": {}}
    logger = logging.getLogger("verify-eval-notests")
    logger.addHandler(logging.NullHandler())
    tools = ToolSet(cfg, logger)
    memory = AgentMemory("verify-eval-notests", state, None, logger)
    model = WriteDoneModel()
    worker = w.Worker("verify-eval-notests", "worker", tools, memory,
                      model, logger, enable_test_generation=False)

    result = worker.execute({"id": "verify-eval-notests-1",
                             "title": "Crea add",
                             "description": "Scrivi add in calcolo.py"})

    assert result == "fatto"
    assert model.calls == 2
    assert worker.last_attempts == 1
    assert worker.last_verification_status == "not_tested"
    events = [e for e in memory.get_history()
              if e.get("type") == "verification"]
    assert events and "UNVERIFIED" in events[-1]["content"]


def test_override_esplicito_e_tracciato():
    assert w.verification_override({"allow_unverified_done": True}) is True
    assert w.verification_override({"context": {"verification_override": True}}) is True
    assert w.verification_override({"context": {"verification_override": "yes"}}) is False
    assert w.verification_gate("failed", True) == (True, "override")
    line = w.verification_report_line("failed", "override")
    assert "override" in line and "failed" in line


def test_stati_gate_e_verdetto_corpus():
    assert w.VERIFICATION_STATUSES == {"verified", "failed", "not_tested"}
    assert w.verification_gate("stato_sconosciuto", False) == (True, "unverified")


def test_integrazione_marker_nel_report_non_nel_result(tmp_path, monkeypatch):
    """Il result resta pulito; UNVERIFIED finisce in memoria e nel corpus."""
    monkeypatch.chdir(tmp_path)

    class DoneModel:
        def call_streaming(self, **kwargs):
            yield json.dumps({"thought": "done", "action": "none",
                              "args": [], "done": True, "result": "completed"})

    state = tmp_path / "state"
    project = tmp_path / "project"
    state.mkdir(parents=True, exist_ok=True)
    project.mkdir()
    cfg = {"paths": {"project_root": str(project), "state_dir": str(state)},
           "models": {"worker": {"name": "fake:1b"}}, "security": {}}
    logger = logging.getLogger("verify-integration")
    logger.addHandler(logging.NullHandler())
    tools = ToolSet(cfg, logger)
    memory = AgentMemory("verify-test", state, None, logger)
    worker = w.Worker("verify-test", "worker", tools, memory,
                      DoneModel(), logger)

    result = worker.execute({"id": "verify-1", "title": "t", "description": "d"})

    assert result == "completed"  # contratto execute() invariato
    assert worker.last_verification_status == "not_tested"
    events = [e for e in memory.get_history() if e.get("type") == "verification"]
    assert events and "UNVERIFIED" in events[-1]["content"]
    samples = fc.load_task("verify-1", state_dir=state)
    assert samples and "UNVERIFIED" in samples[-1].reason
    # il gate ha richiesto run_test_suite (2 retry) → correction tracciata
    assert samples[-1].verdict == "corrected"
    assert samples[-1].attempts >= 2


def test_done_dopo_test_alias_verde_e_verified(tmp_path, monkeypatch):
    """La history con `test(...)` verde deve chiudere verified, attempts=1."""
    monkeypatch.chdir(tmp_path)

    class DoneModel:
        def call_streaming(self, **kwargs):
            yield json.dumps({"thought": "done", "action": "none",
                              "args": [], "done": True, "result": "completed"})

    state = tmp_path / "state"
    project = tmp_path / "project"
    state.mkdir(parents=True, exist_ok=True)
    project.mkdir()
    cfg = {"paths": {"project_root": str(project), "state_dir": str(state)},
           "models": {"worker": {"name": "fake:1b"}}, "security": {}}
    logger = logging.getLogger("verify-alias")
    logger.addHandler(logging.NullHandler())
    tools = ToolSet(cfg, logger)
    memory = AgentMemory("verify-alias", state, None, logger)
    memory.add_event({
        "type": "tool_result",
        "content": "test([]) -> PYTEST REPORT:\nexit_code=0\n1 passed in 0.01s",
    })
    worker = w.Worker("verify-alias", "worker", tools, memory,
                      DoneModel(), logger)
    # Isola la scansione della history: il reset di inizio task è coperto
    # dai test esistenti e cancellerebbe l'evento che vogliamo verificare.
    monkeypatch.setattr(worker, "_reset_task_memory", lambda: None)

    result = worker.execute({"id": "verify-alias-1", "title": "t",
                             "description": "d"})

    assert result == "completed"
    assert worker.last_verification_status == "verified"
    assert worker.last_attempts == 1
    assert not any(
        "UNVERIFIED" in e.get("content", "")
        for e in memory.get_history() if e.get("type") == "verification"
    )
