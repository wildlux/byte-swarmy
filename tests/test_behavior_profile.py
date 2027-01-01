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


def test_apply_and_rollback_behavior_profile(tmp_path):
    from CORE.behavior_profile import apply_behavior_profile, rollback_behavior_profiles, get_behavior_profile
    r1 = apply_behavior_profile(tmp_path, {"model":"m1","role":"chat","prompt":{"system":"v1"}})
    assert r1["ok"] is True
    r2 = apply_behavior_profile(tmp_path, {"model":"m1","role":"chat","prompt":{"system":"v2"}})
    assert r2["ok"] is True
    assert get_behavior_profile(tmp_path, "ollama", "m1", "chat")["prompt"]["system"] == "v2"
    rb = rollback_behavior_profiles(tmp_path)
    assert rb["ok"] is True
    assert get_behavior_profile(tmp_path, "ollama", "m1", "chat")["prompt"]["system"] == "v1"


def test_chat_context_loads_behavior_prompt(tmp_path, monkeypatch):
    from CORE import chat_context as cc
    from CORE.behavior_profile import save_behavior_profile
    monkeypatch.setattr(cc, "BASE_DIR", tmp_path)
    save_behavior_profile(tmp_path / "state", {"provider":"ollama","model":"m1","role":"chat","prompt":{"system":"Sii breve"}})
    got = cc.load_behavior_system_prompt("ollama","m1","chat")
    assert "Sii breve" in got
