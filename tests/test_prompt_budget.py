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


def test_args_lunghi_troncati_nel_next_step_prompt(tmp_path, monkeypatch):
    monkeypatch.setattr(pm, "MEMORY_FILE", tmp_path / "persistent_memory.json")
    w = Worker.__new__(Worker)
    w.agent_id = "args-preview"
    w.model_key = "worker_coder"
    w.models = _FakeModels()
    w.memory = _FakeMemory()
    w.tools = _FakeTools(tmp_path)
    w._last_task = None
    w._task_plan = None
    Worker._system_prompt_cache = {}

    huge_args = ["main.py", "z" * 10000]
    p = w._build_next_step_prompt(
        {"id": "t", "title": "x", "description": "y"},
        "write_file", huge_args, "OK: written", set(), True, 0)
    assert len(p) < 1000
    assert "args trimmed" in p
    assert "Next step (JSON only):" in p

    e = w._build_error_next_step_prompt(
        {"id": "t", "title": "x", "description": "y"},
        "write_file", huge_args, "ERROR: " + "e" * 5000, "write_file",
        "runtime", "hint", "", "", True, 0)
    assert len(e) < 1500
    assert "args trimmed" in e


def test_fit_step_prompt_rispetta_budget_e_preserva_la_coda():
    w = Worker.__new__(Worker)
    w.model_key = "worker_coder"
    w.models = _FakeModels()
    system = "S" * 1000
    prompt = ("Last action: write_file(" + "x" * 20000
              + ")\nResult:\nOK\n\nNext step (JSON only):")
    out = w._fit_step_prompt(prompt, system, "worker_coder",
                            output_tokens=512)
    max_chars = (2048 - 512) * 3
    assert len(out) + len(system) <= max_chars
    assert "prompt trimmed" in out
    assert out.endswith("Next step (JSON only):")


def test_call_model_step_applica_budget_anche_agli_step_successivi(
        tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    captured = {}

    class _StreamModels:
        models_cfg = {"worker_coder": {"num_ctx": 2048, "num_predict": 512}}

        def call_streaming(self, **kwargs):
            captured["prompt"] = kwargs["prompt"]
            captured["system"] = kwargs["system"]
            yield '{"thought":"ok","action":"none","args":[],"done":true,"result":"done"}'

    import logging
    w = Worker.__new__(Worker)
    w.agent_id = "budget-step"
    w.log = logging.getLogger("test-prompt-budget")
    w.model_key = "worker_coder"
    w.models = _StreamModels()
    w._system_for_step = lambda task, step: "S" * 1000
    big = "x" * 20000 + "\nNext step (JSON only):"
    raw, err = w._call_model_step(
        {"id": "t", "title": "x", "description": "y"},
        step=1, routed_key="worker_coder", prompt=big, step_max_tokens=512)
    assert err == ""
    assert raw.startswith("{")
    assert len(captured["prompt"]) + len(captured["system"]) <= (2048 - 512) * 3
    assert captured["prompt"].endswith("Next step (JSON only):")
