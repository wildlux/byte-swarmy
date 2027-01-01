# -*- coding: utf-8 -*-
import json
from pathlib import Path
from CORE.worker_routing import WorkerRoutingMixin


class _Log:
    def info(self, *a, **k): pass


class _Tools:
    def __init__(self, state):
        self.cfg = {"paths": {"state_dir": str(state)}}


class _Models:
    models_cfg = {"worker_coder": {"name": "m1"}}


class _W(WorkerRoutingMixin):
    agent_id = "w"
    model_key = "worker_coder"
    log = _Log()
    tools = None
    models = _Models()


def test_auto_no_tools_from_profile(tmp_path):
    (tmp_path / "model_compat_profiles.json").write_text(json.dumps({
        "m1": {"model": "m1", "checks": [
            {"name": "chat", "ok": True},
            {"name": "json", "ok": True},
            {"name": "tool_schema", "ok": False},
        ]}
    }), encoding="utf-8")
    w = _W(); w.tools = _Tools(tmp_path)
    assert w._direct_mode_enabled() is True


def test_no_profile_keeps_default(tmp_path):
    w = _W(); w.tools = _Tools(tmp_path)
    assert w._direct_mode_enabled() is False


def test_stale_profile_ignored(tmp_path):
    (tmp_path / "model_compat_profiles.json").write_text(json.dumps({
        "m1": {"model": "m1", "stale": True, "checks": [
            {"name": "tool_schema", "ok": False},
        ]}
    }), encoding="utf-8")
    w = _W(); w.tools = _Tools(tmp_path)
    assert w._direct_mode_enabled() is False
