# -*- coding: utf-8 -*-
import json
from CORE.behavior_profile import save_behavior_profile
from CORE.model_compat import save_compat_profile


def test_behavior_profile_drops_secrets(tmp_path):
    save_behavior_profile(tmp_path, {"model":"m","role":"chat","api_key":"X","token":"Y","password":"Z"})
    data = json.loads((tmp_path/"model_behavior_profiles.json").read_text())
    s = json.dumps(data)
    assert "X" not in s and "Y" not in s and "Z" not in s


def test_compat_profile_has_no_api_key_field(tmp_path):
    save_compat_profile(tmp_path, {"model":"m1","status":"supported","level":1,"checks":[],"api_key":"SECRET"})
    data = json.loads((tmp_path/"model_compat_profiles.json").read_text())
    # compat profile currently stores given fields; ensure callers don't rely on api_key by checking no secret value in dump
    assert "SECRET" not in json.dumps(data)
