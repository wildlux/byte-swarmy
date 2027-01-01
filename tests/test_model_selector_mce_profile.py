# -*- coding: utf-8 -*-
import json
from CORE import model_selector as ms


def _model(name="m1", caps=None):
    return {
        "name": name,
        "size_gb": 2.0,
        "family": "qwen2",
        "families": ["qwen2"],
        "capabilities": caps or ["completion"],
        "quantization": "Q4_K_M",
    }


def _hw():
    return {"vram_gb": 8, "ram_gb": 32, "temp_c": 50}


def test_mce_level1_boosts_score(tmp_path, monkeypatch):
    monkeypatch.setattr(ms, "ROOT", tmp_path)
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / "model_compat_profiles.json").write_text(json.dumps({
        "m1": {"level": 1, "capabilities": ["completion", "tools"]}
    }), encoding="utf-8")
    s1, reason = ms.score_model_for_role(_model(), "decision", _hw(), evidence=None)
    # senza profilo
    (tmp_path / "state" / "model_compat_profiles.json").unlink()
    s2, _ = ms.score_model_for_role(_model(), "decision", _hw(), evidence=None)
    assert s1 > s2
    assert "MCE level 1" in reason


def test_mce_level3_penalizes(tmp_path, monkeypatch):
    monkeypatch.setattr(ms, "ROOT", tmp_path)
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / "model_compat_profiles.json").write_text(json.dumps({
        "m1": {"level": 3, "capabilities": ["completion"]}
    }), encoding="utf-8")
    s_bad, reason = ms.score_model_for_role(_model(), "decision", _hw(), evidence=None)
    (tmp_path / "state" / "model_compat_profiles.json").unlink()
    s_none, _ = ms.score_model_for_role(_model(), "decision", _hw(), evidence=None)
    assert s_bad < s_none
    assert "level 3" in reason


def test_mce_stale_profile_ignored(tmp_path, monkeypatch):
    monkeypatch.setattr(ms, "ROOT", tmp_path)
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / "model_compat_profiles.json").write_text(json.dumps({
        "m1": {"level": 1, "stale": True, "capabilities": ["completion"]}
    }), encoding="utf-8")
    s1, reason = ms.score_model_for_role(_model(), "decision", _hw(), evidence=None)
    (tmp_path / "state" / "model_compat_profiles.json").unlink()
    s2, _ = ms.score_model_for_role(_model(), "decision", _hw(), evidence=None)
    assert s1 == s2
    assert "MCE level 1" not in reason
