import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.worker import Worker


class FakeModels:
    def __init__(self, cfg=None):
        self.models_cfg = cfg or {}
    def estimate_tokens(self, *a, **k):
        return 10
    def pick_model_for(self, *a, **k):
        return self.models_cfg.get("picked")


def _base_worker(tmp_path):
    w = Worker.__new__(Worker)
    w.agent_id = "w"
    w.model_key = "qwen2.5-coder:3b"
    w.models = FakeModels({"qwen2.5-coder:3b": {"no_tools": False}})
    w.tools = type("T", (), {"project_root": tmp_path})()
    w.memory = type("M", (), {"add_event": lambda *a, **k: None})()
    w.log = type("L", (), {"info": lambda *a, **k: None, "warning": lambda *a, **k: None, "debug": lambda *a, **k: None})()
    return w


def test_direct_mode_enabled(tmp_path, monkeypatch):
    w = _base_worker(tmp_path)
    assert w._direct_mode_enabled() is False
    w.models = FakeModels({"qwen2.5-coder:3b": {"no_tools": True}})
    assert w._direct_mode_enabled() is True
    # actors override
    w2 = _base_worker(tmp_path)
    monkeypatch.setattr("GUI.actors_panel.load_actors", lambda: {"llm": {"no_tools": True}})
    assert w2._direct_mode_enabled() is True


def test_route_model_key_fallback_to_self(tmp_path):
    w = _base_worker(tmp_path)
    mk, reason, why = w._route_model_key({"title": "t", "description": "d"})
    assert mk == w.model_key
    assert reason == ""
    assert why == ""


def test_make_clarify_ask_fn_non_tty_writes_file_and_reads_answer(tmp_path, monkeypatch):
    w = _base_worker(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    clar_file = tmp_path / "state" / "clarification.txt"
    ans_file = tmp_path / "state" / "clarification_answer.txt"

    def fake_sleep(s):
        # simulate user/GUI answer after question file is written
        if clar_file.exists() and not ans_file.exists():
            ans_file.parent.mkdir(parents=True, exist_ok=True)
            ans_file.write_text("hello", encoding="utf-8")
    monkeypatch.setattr("time.sleep", fake_sleep)

    ask = w._make_clarify_ask_fn()
    ans = ask("domanda?")
    assert ans == "hello"
    # answer file consumed/cleaned; question file cleaned on success path
    assert not ans_file.exists()


def test_record_tool_gap_counts_and_proposes(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    w = _base_worker(tmp_path)
    called = {}
    def fake_propose(gap, count, context=""):
        called["gap"] = gap
        called["count"] = count
        return {"status": "queued"}
    import CORE.tool_proposer as tp
    monkeypatch.setattr(tp, "propose", fake_propose)

    w._record_tool_gap("missing_tool")
    w._record_tool_gap("missing_tool")
    rec = json.loads((tmp_path / "state" / "tool_gaps.json").read_text(encoding="utf-8"))
    assert rec["missing_tool"]["count"] == 2
    assert called == {}

    w._record_tool_gap("missing_tool")
    rec = json.loads((tmp_path / "state" / "tool_gaps.json").read_text(encoding="utf-8"))
    assert rec["missing_tool"]["count"] == 3
    assert called["gap"] == "missing_tool"
    # second arg is the skeleton source passed to propose(name, skeleton)
    assert "missing_tool" in str(called["count"])


def test_execute_direct_ok_and_error(tmp_path, monkeypatch):
    w = _base_worker(tmp_path)
    w._last_attempts = 0
    w._last_code = ""

    import CORE.skill_executor as se
    monkeypatch.setattr(se, "run_direct", lambda *a, **k: {"ok": True, "result": "DONE", "skill": "s1", "skill_block": "block", "path": "project/main.py", "attempts": 1, "error": "", "code": "print(1)"})
    out = w._execute_direct({"id": "t1", "title": "task"})
    assert "File generato in modalità diretta" in out
    assert "project/main.py" in out
    assert w.last_attempts == 1
    assert w.last_code == "print(1)"

    monkeypatch.setattr(se, "run_direct", lambda *a, **k: {"ok": False, "error": "boom", "attempts": 2, "code": ""})
    out2 = w._execute_direct({"id": "t2", "title": "task"})
    assert "ERROR: generazione diretta fallita: boom" in out2
    assert w.last_attempts == 2
    assert w.last_code == ""
