import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.worker import Worker
from CORE.worker_toolcall import WorkerToolCallMixin
from CORE import tool_contract as tool_contract_module


class FakeTools:
    def allowed_tools(self):
        return {"read_file", "list_tools"}

    def read_file(self, path):
        return f"CONTENT:{path}"


class FakeLog:
    def info(self, *a, **k):
        pass

    def warning(self, *a, **k):
        pass

    def debug(self, *a, **k):
        pass


def _fake_worker():
    w = Worker.__new__(Worker)
    w.agent_id = "t"
    w.tools = FakeTools()
    w.log = FakeLog()
    w._last_tool_call = None
    w._last_tool_result = None
    w._record_tool_gap = lambda name: None
    w._active_plugin = None
    return w


def test_worker_inherits_toolcall_mixin():
    assert issubclass(Worker, WorkerToolCallMixin)


def test_meta_action_hint_and_real_tool():
    hint = Worker._meta_action_hint("retry")
    assert "not a tool" in hint.lower()
    assert Worker._meta_action_hint("read_file") == ""


def test_parse_and_summarize_align_with_tool_contract():
    raw = '{"thought":"x","action":"read_file","args":["a.py"],"done":false}'
    parsed = Worker._parse_action(None, raw)
    assert parsed == tool_contract_module.parse_action(raw)
    assert parsed["action"] == "read_file"

    res = "x" * 500
    w = _fake_worker()
    got = w._summarize_result("read_file", res)
    assert got == tool_contract_module.compact_observation("read_file", res)


def test_call_tool_always_returns_str():
    w = _fake_worker()
    w._call_tool_impl = lambda name, args: True
    assert w._call_tool("x", []) == "True"
    w._call_tool_impl = lambda name, args: 7
    assert w._call_tool("x", []) == "7"


def test_call_tool_impl_dedup_and_unknown_tool():
    w = _fake_worker()
    out1 = w._call_tool_impl("read_file", ["a.py"])
    # execute() stores the result for dedup; simulate that contract
    w._last_tool_result = out1
    out2 = w._call_tool_impl("read_file", ["a.py"])
    assert out1 == "CONTENT:a.py"
    assert "(cached" in out2.lower()

    bad = w._call_tool_impl("nope_tool", [])
    assert bad.startswith("ERROR:")
    assert "list_tools()" in bad
