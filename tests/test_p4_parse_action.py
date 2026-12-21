import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from CORE.tool_contract import parse_action


def test_inline_call_with_commas_inside_string():
    raw = """{"thought":"x","action":"write_file('a.py','x=[1, 2, 3]')","done":false}"""
    out = parse_action(raw)
    assert out is not None
    assert out["action"] == "write_file"
    assert out["args"][0].endswith("a.py")
    assert out["args"][1] == "x=[1, 2, 3]"


def test_inline_call_with_newline_and_quotes():
    raw = '{"thought":"x","action":"write_file(\\"a.py\\", \\"hello\\\\nworld\\")","done":false}'
    out = parse_action(raw)
    assert out is not None
    assert out["args"][1] == "hello\nworld"


def test_conflicting_aliases_rejected():
    raw = '{"thought":"x","action":"write_file","args":{"path":"a.py","file":"b.py","content":"x"},"done":false}'
    out = parse_action(raw)
    # conflicting aliases -> normalized to [] which makes action invalid for execution; parse_action may still return dict
    # but args should not silently pick one conflicting value
    assert out is not None
    assert out["args"] == [] or out["args"][0] != "b.py"
