# -*- coding: utf-8 -*-
from CORE.behavior_profile import save_behavior_profile, get_behavior_profile


def test_behavior_profile_roundtrip(tmp_path):
    p = {"provider": "ollama", "model": "m1", "role": "worker_coder", "prompt": {"system": "x"}, "api_key": "SECRET"}
    save_behavior_profile(tmp_path, p)
    got = get_behavior_profile(tmp_path, "ollama", "m1", "worker_coder")
    assert got["profile_id"] == "ollama:m1:worker_coder"
    assert got["prompt"]["system"] == "x"
    assert "api_key" not in got
