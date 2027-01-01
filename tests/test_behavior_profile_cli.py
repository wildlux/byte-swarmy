# -*- coding: utf-8 -*-
import json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_behavior_profile_cli_preview_apply(tmp_path):
    prof = tmp_path / "p.json"
    prof.write_text(json.dumps({"provider":"ollama","model":"m1","role":"chat","prompt":{"system":"ciao"}}), encoding="utf-8")
    cmd = [sys.executable, "scripts/behavior_profile_cli.py", "--state-dir", str(tmp_path/"state"), "--file", str(prof)]
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0
    data = json.loads(r.stdout)
    assert data["changed"] is True

    r2 = subprocess.run(cmd + ["--apply"], cwd=ROOT, capture_output=True, text=True)
    assert r2.returncode == 0
    d2 = json.loads(r2.stdout)
    assert d2["ok"] is True
    saved = tmp_path/"state"/"model_behavior_profiles.json"
    assert saved.exists()
