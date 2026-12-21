import os, sys
from pathlib import Path
import pytest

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


def test_propose_rejects_traversal_and_absolute(tmp_path, monkeypatch):
    proposals = _setup(tmp_path, monkeypatch)
    bad = ["../evil", "..\\evil", "/tmp/evil", "C:\\evil", "a/b", "a b", "", "123bad", "bad-name"]
    for name in bad:
        with pytest.raises(ValueError):
            tp.propose(name, "def x():\n    return 1\n")
    # no files written
    assert list(proposals.glob("*.py")) == []


def test_propose_accepts_valid_name_and_writes_safely(tmp_path, monkeypatch):
    proposals = _setup(tmp_path, monkeypatch)
    pid = tp.propose("good_tool", "def good_tool():\n    return 1\n")
    assert pid == "good_tool"
    p = proposals / "good_tool.py"
    assert p.exists()
    reg = tp._load_registry()
    assert reg["good_tool"]["status"] == "pending"
    assert Path(reg["good_tool"]["file"]).resolve().is_relative_to(proposals.resolve())


def test_gate_rejects_bad_name(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    rep = tp.gate("../evil")
    assert rep.ok is False
    assert any("invalid" in c.detail.lower() or c.name == "nome" for c in rep.checks)
