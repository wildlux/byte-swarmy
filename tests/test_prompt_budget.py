"""Test budget prompt: il CTX viene troncato se supera il num_ctx del modello."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import CORE.persistent_memory as pm  # noqa: E402
from CORE.worker import Worker  # noqa: E402


class _FakeTools:
    def __init__(self, root: Path):
        self.project_root = root

    def allowed_tools(self):
        return {"write_file", "read_file", "patch_code", "lint_code"}


class _FakeModels:
    models_cfg = {"worker_coder": {"num_ctx": 2048, "num_predict": 512}}


class _FakeMemory:
    def build_context(self, max_tokens: int = 0) -> str:
        return ""


def test_ctx_troncato_dentro_budget_modello(tmp_path, monkeypatch):
    monkeypatch.setattr(pm, "MEMORY_FILE", tmp_path / "persistent_memory.json")
    w = Worker.__new__(Worker)
    w.agent_id = "budget"
    w.model_key = "worker_coder"
    w.models = _FakeModels()
    w.memory = _FakeMemory()
    w.tools = _FakeTools(tmp_path)
    w._last_task = None
    w._task_plan = None
    Worker._system_prompt_cache = {}
    w._build_ctx = lambda task, model_key=None: (
        "HEAD-MARK " + "x" * 20000 + " TAIL-MARK"
    )
    w._project_state = lambda: "(empty project)"

    task = {"id": "t1", "title": "Crea file", "description": "crea main.py"}
    prompt = w._build_initial_prompt(task, model_key="worker_coder")
    max_chars = (2048 - 512) * 3
    assert len(prompt) <= max_chars
    assert "TAIL-MARK" in prompt
    assert "First step (JSON only):" in prompt
    assert "context trimmed" in prompt
    assert "HEAD-MARK" not in prompt


def test_budget_tiene_conto_del_system_prompt(tmp_path, monkeypatch):
    monkeypatch.setattr(pm, "MEMORY_FILE", tmp_path / "persistent_memory.json")
    w = Worker.__new__(Worker)
    w.agent_id = "budget-sys"
    w.model_key = "worker_coder"
    w.models = _FakeModels()
    w.memory = _FakeMemory()
    w.tools = _FakeTools(tmp_path)
    w._last_task = None
    w._task_plan = None
    Worker._system_prompt_cache = {}
    w._build_ctx = lambda task, model_key=None: (
        "HEAD " + "y" * 20000 + " TAIL")
    w._project_state = lambda: "(empty project)"
    w._system_for_step = lambda task, step: "S" * 3000

    task = {"id": "t2", "title": "Crea file", "description": "crea main.py"}
    prompt = w._build_initial_prompt(task, model_key="worker_coder")
    max_chars = (2048 - 512) * 3
    assert len(prompt) + 3000 <= max_chars
    assert "TAIL" in prompt
    assert "First step (JSON only):" in prompt
    assert "context trimmed" in prompt
