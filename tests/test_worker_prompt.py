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


def test_model_family_and_override():
    w = Worker.__new__(Worker)
    w.model_key = "qwen2.5-coder:3b"
    w.models = type("M", (), {"models_cfg": {}})()
    assert w._model_family() == "qwen"
    w.model_key = "llama3"
    assert w._model_family() == "llama"
    w.model_key = "deepseek-coder"
    assert w._model_family() == "deepseek"
    w.model_key = "mistral-7b"
    assert w._model_family() == "mistral"
    w.model_key = "granite3"
    assert w._model_family() == "granite"
    w.model_key = "unknown-model"
    assert w._model_family() == "other"
    # override via models_cfg name
    w.model_key = "alias"
    w.models = type("M", (), {"models_cfg": {"alias": {"name": "my-llama"}}})()
    assert w._model_family() == "llama"


def test_no_think():
    w = Worker.__new__(Worker)
    w.model_key = "m"
    w.models = type("M", (), {"models_cfg": {"m": {"think": False}}})()
    assert w._no_think() is True
    w.models = type("M", (), {"models_cfg": {"m": {"no_think": True}}})()
    assert w._no_think() is True
    w.models = type("M", (), {"models_cfg": {"m": {}}})()
    assert w._no_think() is False


def test_classify_task_tools_git_analysis_usb_create_default():
    w = Worker.__new__(Worker)
    w._match_plugin = lambda task: None
    # git
    sel = w._classify_task_tools({"title": "git commit", "description": ""})
    assert "git_status" in sel and "read" in sel
    # analysis
    sel = w._classify_task_tools({"title": "refactor", "description": "analyze code"})
    assert "analyze" in sel and "git_status" in sel
    # usb off
    sel = w._classify_task_tools({"title": "usb device", "description": ""})
    assert "read" in sel
    # create
    sel = w._classify_task_tools({"title": "crea script", "description": "write file"})
    assert "write" in sel and "git_status" not in sel
    # default
    sel = w._classify_task_tools({"title": "qualcosa", "description": "boh"})
    assert "read" in sel and "write" in sel


def test_tool_lines_base_and_plugin_signature():
    w = Worker.__new__(Worker)
    w.tools = _FakeTools(Path('.'))
    lines = w._tool_lines({"read", "write"})
    assert "read=read_file(path)" in lines
    assert "write=write_file(path,content)" in lines
    assert isinstance(lines, str)


def test_build_system_cache_and_family_rules():
    w = Worker.__new__(Worker)
    w.agent_id = "p3b"
    w.model_key = "qwen2.5-coder:3b"
    w.models = _FakeModels()
    w.memory = _FakeMemory()
    w.tools = _FakeTools(Path('.'))
    Worker._system_prompt_cache = {}
    w._match_plugin = lambda task: None
    task = {"id": "t1", "title": "crea file", "description": "scrivi main.py"}
    s1 = w._build_system(task)
    assert "REGOLE QWEN" in s1 or "JSON rules" in s1 or "TOOLS" in s1
    # cache hit
    s2 = w._build_system(task)
    assert s2 == s1
    # different task -> miss (different selected/tools context may still cache by key; ensure key differs)
    task2 = {"id": "t2", "title": "git commit", "description": "fai commit"}
    s3 = w._build_system(task2)
    assert isinstance(s3, str) and len(s3) > 10


def test_build_system_compact_includes_task_tools_rules_and_plan():
    w = Worker.__new__(Worker)
    w.agent_id = "p3b"
    w.model_key = "qwen2.5-coder:3b"
    w.models = _FakeModels()
    w.memory = _FakeMemory()
    w.tools = _FakeTools(Path('.'))
    w._task_plan = type("P", (), {"steps":[1,2,3], "current":1})()
    w._match_plugin = lambda task: None
    task = {"id": "t1", "title": "crea file", "description": "scrivi main.py"}
    out = w._build_system_compact(step=2, task=task)
    assert "TASK:" in out
    assert "TOOLS" in out or "tools" in out.lower()
    assert "RULES" in out or "rules" in out.lower()
