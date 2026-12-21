import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import CORE.tool_proposer as tp


def _setup(tmp_path, monkeypatch):
    proposals = tmp_path / "state" / "tool_proposals"
    proposals.mkdir(parents=True)
    monkeypatch.setattr(tp, "PROPOSALS_DIR", proposals)
    monkeypatch.setattr(tp, "REGISTRY_FILE", proposals / "registry.json")
    monkeypatch.setattr(tp, "GENERATED_FILE", tmp_path / "CORE" / "generated_tools.py")
    (tmp_path / "CORE").mkdir(exist_ok=True)
    return proposals


def test_record_tool_usage_does_not_auto_approve_by_default(tmp_path, monkeypatch):
    proposals = _setup(tmp_path, monkeypatch)
    code = "def my_tool(x):\n    return x\n"
    tp.propose("my_tool", code)
    out = None
    for _ in range(3):
        out = tp.record_tool_usage("my_tool", True)
    assert out is None
    reg = tp._load_registry()
    assert reg["my_tool"]["status"] == "pending"
    # not moved to approved/
    assert not (proposals / "approved" / "my_tool.py").exists()
    # generated file not created
    assert not tp.GENERATED_FILE.exists()


def test_record_tool_usage_never_auto_approves_even_when_explicit(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    code = "def my_tool2(x):\n    return x\n"
    tp.propose("my_tool2", code)
    out = None
    for _ in range(3):
        out = tp.record_tool_usage("my_tool2", True, auto_approve=True)
    # P3 disabilitato: nessuna approvazione runtime, solo manuale CLI.
    assert out is None
    reg = tp._load_registry()
    assert reg["my_tool2"]["status"] == "pending"
    assert reg["my_tool2"]["usage"]["success"] == 3
