# -*- coding: utf-8 -*-
"""Harness truthfulness — niente COMPLETED/APPROVED sintetici.

Caso reale: il worker scrive un file, l'ultimo test vero è rosso (o non è
mai stato eseguito) e il fallback/audit lo dichiara comunque COMPLETED e
APPROVED. Questi test offline (zero LLM, zero rete) fissano il contratto:

- un fallback con test rossi non dichiara COMPLETED;
- un fallback senza test resta esplicitamente UNVERIFIED e l'audit lo rifiuta;
- il gate deterministico gira PRIMA dell'auto-APPROVE (un write_file non lo
  aggira);
- l'auto-APPROVE non approva file .py non verificati senza override esplicito.

Nessun caso di eval viene toccato.
"""
from __future__ import annotations

import json
import logging
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.auditor import AuditWorker  # noqa: E402
from CORE.memory import AgentMemory  # noqa: E402
from CORE.tools import ToolSet  # noqa: E402
from CORE.worker import Worker  # noqa: E402

logger = logging.getLogger("test-harness-truthfulness")
logger.addHandler(logging.NullHandler())

TEST_ROSSO = (
    "PYTEST REPORT:\nexit_code=1\n"
    "tests/test_hello_regression.py::test_main FAILED\n"
    "assert None == 'Hello, World!'"
)


class _ScriptedModel:
    def __init__(self, replies):
        self.replies = list(replies)
        self.models_cfg = {"worker_coder": {"think": False}}

    def call_streaming(self, **_kwargs):
        if self.replies:
            return self.replies.pop(0)
        return json.dumps({"thought": "fine", "action": "none", "args": [],
                           "done": True, "result": "fatto"})


def _reply(action, *args):
    return json.dumps({"thought": action, "action": action,
                       "args": list(args), "done": False})


def _make_worker(tmp_path: Path, replies):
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
    memory = AgentMemory("harness-truthfulness", state, None, logger)
    worker = Worker("harness-truthfulness", "worker_coder", tools, memory,
                    _ScriptedModel(replies), logger,
                    enable_test_generation=False)
    worker.tools.run_test_suite = lambda: TEST_ROSSO
    return worker, memory, project


class _FakeLog:
    def info(self, *a, **k):
        pass

    def warning(self, *a, **k):
        pass

    def error(self, *a, **k):
        pass

    def debug(self, *a, **k):
        pass


def _auditor(gate: bool = True) -> AuditWorker:
    return AuditWorker(None, _FakeLog(),
                       config={"audit": {"deterministic_gate": gate}})


def _write_file_event(name: str = "hello.py") -> dict:
    return {
        "type": "tool_result",
        "content": f"write_file(['{name}']) -> OK: wrote 42 bytes to {name}",
    }


def _test_event(output: str = TEST_ROSSO) -> dict:
    return {"type": "tool_result", "content": f"test([]) -> {output}"}


def _verification_event(status: str) -> dict:
    return {
        "type": "verification",
        "content": f"[UNVERIFIED verification_status={status}]",
        "status": status,
        "override": False,
        "mode": "fallback",
    }


def test_worker_fallback_test_rosso_non_dichiara_completed(tmp_path: Path):
    """Caso hello: write + test rosso + max steps → ERROR, non COMPLETED."""
    replies = [
        _reply("write_file", "hello.py",
               "def main():\n    print('Hello BYTE-SWARMY')\n"),
        _reply("test"),
        _reply("list_files", "."),
    ]
    worker, memory, project = _make_worker(tmp_path, replies)
    worker.MAX_STEPS = 3

    result = worker.execute({
        "id": "hello-rosso",
        "title": "Crea hello.py",
        "description": "stampa Hello BYTE-SWARMY",
    })

    assert result.startswith("ERROR"), result
    assert (project / "hello.py").is_file()
    assert worker.last_verification_status == "failed"
    events = list(memory.short_term)
    assert any(e.get("type") == "verification"
               and e.get("status") == "failed" for e in events)
    assert any(e.get("type") == "fallback_rejected" for e in events)
    assert not any(e.get("type") == "fallback_done" for e in events)


def test_worker_breaker_con_test_rosso_non_dichiara_completed(tmp_path: Path):
    patch = _reply("patch_code", "calcolo.py", "manca", "x")
    replies = [
        _reply("write_file", "calcolo.py",
               "def add(a, b):\n    return a + b\n"),
        _reply("test"),
        patch, patch, patch,   # stessa azione ripetuta -> tool bloccato
        patch, patch,          # retry bloccato 1/1 poi stop del breaker
    ]
    worker, memory, _project = _make_worker(tmp_path, replies)

    result = worker.execute({
        "id": "breaker-test-rosso",
        "title": "Crea add",
        "description": "Scrivi add in calcolo.py",
        "allow_unverified_done": True,
    })

    assert result.startswith("ERROR"), result
    assert "verifica fallita" in result.lower()
    assert worker.last_verification_status == "failed"
    assert any(e.get("type") == "fallback_rejected"
               for e in list(memory.short_term))
    assert not any(e.get("type") == "fallback_done"
                   for e in list(memory.short_term))


def test_fallback_senza_test_resta_completed_ma_unverified(tmp_path: Path):
    """Il contratto storico del breaker resta, ma lo stato è tracciato."""
    replies = [
        _reply("write_file", "calcolo.py",
               "def add(a, b):\n    return a + b\n"),
        _reply("list_files", "."),
        _reply("list_files", "sub"),
    ]
    worker, memory, _project = _make_worker(tmp_path, replies)
    worker.MAX_STEPS = 3

    result = worker.execute({
        "id": "fallback-unverified",
        "title": "Crea add",
        "description": "Scrivi add in calcolo.py",
        "allow_unverified_done": True,
    })

    assert result.startswith("COMPLETED (fallback)"), result
    assert worker.last_verification_status == "not_tested"
    events = list(memory.short_term)
    assert any(e.get("type") == "verification"
               and e.get("status") == "not_tested" for e in events)
    assert any(e.get("type") == "fallback_done" for e in events)


def test_auditor_deterministic_gate_non_bypassato_da_write_file(tmp_path: Path):
    (tmp_path / "rotto.py").write_text("def f(:\n  pass\n", encoding="utf-8")
    det = _auditor(gate=True).audit(
        {"id": "t-broken", "title": "Crea rotto.py"},
        "fatto",
        [_write_file_event("rotto.py")],
        project_path=str(tmp_path),
        started_at=time.time() - 1,
    )
    assert det["decision"] == "REJECT"
    assert "SyntaxError" in det["feedback"]


def test_auditor_rifiuta_verifica_failed_anche_con_write(tmp_path: Path):
    (tmp_path / "hello.py").write_text(
        "def main():\n    print('Hello BYTE-SWARMY')\n", encoding="utf-8")
    det = _auditor().audit(
        {"id": "t-failed", "title": "Crea hello.py"},
        "COMPLETED (fallback): file written.",
        [_write_file_event(),
         _test_event(),
         _verification_event("failed")],
        project_path=str(tmp_path),
        started_at=time.time() - 1,
    )
    assert det["decision"] == "REJECT"
    assert "verifica" in det["feedback"].lower()


def test_auditor_rifiuta_test_rosso_anche_senza_evento_verification(tmp_path: Path):
    (tmp_path / "hello.py").write_text("x = 1\n", encoding="utf-8")
    det = _auditor().audit(
        {"id": "t-test-rosso", "title": "Crea hello.py"},
        "fatto",
        [_write_file_event(), _test_event()],
        project_path=str(tmp_path),
        started_at=time.time() - 1,
    )
    assert det["decision"] == "REJECT"
    assert "verifica" in det["feedback"].lower()


def test_auditor_rifiuta_fallback_senza_verifica(tmp_path: Path):
    (tmp_path / "hello.py").write_text("x = 1\n", encoding="utf-8")
    det = _auditor().audit(
        {"id": "t-fallback", "title": "Crea hello.py"},
        "COMPLETED (fallback): file written.",
        [_write_file_event(),
         _verification_event("not_tested"),
         {"type": "fallback_done", "content": "file written"}],
        project_path=str(tmp_path),
        started_at=time.time() - 1,
    )
    assert det["decision"] == "REJECT"
    assert "fallback" in det["feedback"].lower()


def test_auditor_rifiuta_py_non_verificato_senza_override(tmp_path: Path):
    (tmp_path / "hello.py").write_text("x = 1\n", encoding="utf-8")
    history = [_write_file_event(),
               _verification_event("not_tested")]
    task = {"id": "t-unverified", "title": "Crea hello.py"}
    det = _auditor().audit(
        task, "fatto", history,
        project_path=str(tmp_path), started_at=time.time() - 1)
    assert det["decision"] == "REJECT"
    assert "non verificat" in det["feedback"].lower() or \
        "not_tested" in det["feedback"]

    # Override esplicito: l'unico modo per accettare un .py non testato.
    task_override = dict(task, allow_unverified_done=True)
    det_ok = _auditor().audit(
        task_override, "fatto", history,
        project_path=str(tmp_path), started_at=time.time() - 1)
    assert det_ok["decision"] == "APPROVE"


def test_auditor_approva_test_verde_e_fallback_verificato(tmp_path: Path):
    (tmp_path / "hello.py").write_text("x = 1\n", encoding="utf-8")
    verde = "PYTEST REPORT:\nexit_code=0\n1 passed in 0.01s"
    det = _auditor().audit(
        {"id": "t-verde", "title": "Crea hello.py"},
        "COMPLETED (fallback): file written.",
        [_write_file_event(),
         _test_event(verde),
         {"type": "verification", "status": "verified"},
         {"type": "fallback_done", "content": "file written"}],
        project_path=str(tmp_path),
        started_at=time.time() - 1,
    )
    assert det["decision"] == "APPROVE"


def test_auditor_task_non_python_senza_test_resta_autoapprove(tmp_path: Path):
    (tmp_path / "README.md").write_text("# docs\n", encoding="utf-8")
    det = _auditor().audit(
        {"id": "t-doc", "title": "Scrivi README"},
        "fatto",
        [_write_file_event("README.md"),
         _verification_event("not_tested")],
        project_path=str(tmp_path),
        started_at=time.time() - 1,
    )
    assert det["decision"] == "APPROVE"
