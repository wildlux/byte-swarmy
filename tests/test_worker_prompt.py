import inspect
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import CORE.persistent_memory as pm
from CORE.worker import Worker
from CORE.worker_prompt import WorkerPromptMixin


class _FakeTools:
    def __init__(self, root: Path):
        self.project_root = root
    def allowed_tools(self):
        return {"write_file", "read_file", "patch_code", "lint_code"}


class _FakeModels:
    models_cfg = {}


class _FakeMemory:
    def build_context(self, max_tokens: int = 0) -> str:
        return ""


def _fake_refs_worker(tmp_path: Path):
    fake = type("W", (), {})()
    fake.tools = _FakeTools(tmp_path)
    for name in ("_REF_KEYWORDS", "_REF_TRIGGERS", "_REF_THRESHOLD", "_REF_FAMILY_TRIGGERS", "_REF_CONFLICTS"):
        setattr(fake, name, getattr(Worker, name))
    return fake


def test_worker_inherits_prompt_mixin():
    assert issubclass(Worker, WorkerPromptMixin)


def test_build_refs_block_empty_task_returns_none(tmp_path):
    fake = _fake_refs_worker(tmp_path)
    out = Worker._build_refs_block(fake, {"title": "", "description": ""})
    assert out == "(none)"


def test_build_refs_block_explicit_ref_from_task_context(tmp_path):
    ref = tmp_path / "GUI" / "refs"
    ref.mkdir(parents=True)
    (ref / "demo.md").write_text("# Demo\nhello\n", encoding="utf-8")
    fake = _fake_refs_worker(tmp_path)
    out = Worker._build_refs_block(fake, {"title": "x", "description": "y", "context": {"refs": ["GUI/refs/demo.md"]}})
    assert "GUI/refs/demo.md" in out
    assert "Demo" in out


def test_build_initial_prompt_has_sections_and_uses_build_ctx(tmp_path, monkeypatch):
    monkeypatch.setattr(pm, "MEMORY_FILE", tmp_path / "persistent_memory.json")
    w = Worker.__new__(Worker)
    w.agent_id = "p3a"
    w.model_key = "qwen2.5-coder:3b"
    w.models = _FakeModels()
    w.memory = _FakeMemory()
    w.tools = _FakeTools(tmp_path)
    w._last_task = None
    w._task_plan = None
    Worker._system_prompt_cache = {}

    calls = {}
    def fake_build_ctx(task, model_key=None):
        calls["task"] = task
        calls["model_key"] = model_key
        return "CTX-BLOCK"
    w._build_ctx = fake_build_ctx
    w._project_state = lambda: "(empty project)"

    task = {"id": "t1", "title": "Crea file", "description": "crea main.py"}
    prompt = w._build_initial_prompt(task, model_key="qwen2.5-coder:3b")

    # prompt must include task/context info and use _build_ctx
    assert "Crea file" in prompt
    assert "crea main.py" in prompt
    assert "CTX-BLOCK" in prompt
    assert "REFS" in prompt
    assert "PLAN" in prompt or "PLAN:" in prompt
    assert calls["task"]["id"] == "t1"

    src = inspect.getsource(Worker._build_initial_prompt)
    assert "_build_ctx" in src
