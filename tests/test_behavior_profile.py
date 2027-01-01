# -*- coding: utf-8 -*-
from CORE.behavior_profile import save_behavior_profile, get_behavior_profile


def test_behavior_profile_roundtrip(tmp_path):
    p = {"provider": "ollama", "model": "m1", "role": "worker_coder", "prompt": {"system": "x"}, "api_key": "SECRET"}
    save_behavior_profile(tmp_path, p)
    got = get_behavior_profile(tmp_path, "ollama", "m1", "worker_coder")
    assert got["profile_id"] == "ollama:m1:worker_coder"
    assert got["prompt"]["system"] == "x"
    assert "api_key" not in got


def test_preview_behavior_diff():
    from CORE.behavior_profile import preview_behavior_diff
    d = preview_behavior_diff({"a":1,"b":2}, {"a":1,"b":3,"c":4})
    assert d["changed"] is True
    fields = {c["field"] for c in d["changes"]}
    assert fields == {"b","c"}


def test_validate_behavior_profile():
    from CORE.behavior_profile import validate_behavior_profile
    assert validate_behavior_profile({"model":"m","role":"chat"}) == []
    errs = validate_behavior_profile({"role":"bad","disable_sandbox":True})
    assert "model required" in errs
    assert "role invalid" in errs
    assert "disable_sandbox not allowed" in errs
