# -*- coding: utf-8 -*-
from CORE.model_compat import probe_model, save_compat_profile


def test_probe_model_supported(tmp_path):
    def call_fn(prompt, model):
        if 'PONG' in prompt:
            return 'PONG'
        if '"ok":true' in prompt:
            return '{"ok": true}'
        return '{"action":"none","args":[],"done":true}'

    p = probe_model('m1', call_fn, metadata={"capabilities": ["completion","tools"], "capabilities_source": "api/show", "context_length": 32768, "family": "qwen35"})
    assert p['status'] == 'supported'
    assert p['level'] == 1
    assert p['recommended_mode'] == 'react'
    assert p['passed'] == 3
    assert p['context_length'] == 32768
    assert p['capabilities_source'] == 'api/show'
    assert p['probe_mode'] == 'prompt-based'
    assert p['tool_calling_native'] == 'unknown'
    out = save_compat_profile(tmp_path, p)
    assert out.exists()


def test_probe_model_partial(tmp_path):
    def call_fn(prompt, model):
        if 'PONG' in prompt:
            return 'pong'
        return 'not json'

    p = probe_model('m2', call_fn)
    assert p['status'] == 'partial'
    assert p['level'] == 2
    assert p['recommended_mode'] == 'direct'
    assert p['passed'] == 1


def test_render_compat_matrix(tmp_path):
    from CORE.model_compat import render_compat_matrix
    profiles = {
        "m1": {"status": "supported", "level": 1, "recommended_mode": "react", "checks": [
            {"name": "chat", "ok": True},
            {"name": "json", "ok": True},
            {"name": "tool_schema", "ok": False},
        ]}
    }
    m = render_compat_matrix(profiles)
    assert "| m1 | supported | 1 | react | OK | OK | NO | ? |" in m


def test_prune_marks_stale(tmp_path):
    from CORE.model_compat import save_compat_profile, prune_compat_profiles, load_compat_profiles
    save_compat_profile(tmp_path, {"model": "old", "status": "supported", "level": 1, "checks": []})
    save_compat_profile(tmp_path, {"model": "keep", "status": "supported", "level": 1, "checks": []})
    changed = prune_compat_profiles(tmp_path, ["keep"])
    profs = load_compat_profiles(tmp_path)
    assert "old" in changed
    assert profs["old"]["stale"] is True
    assert profs["keep"]["stale"] is False


def test_coding_smoke_check():
    import importlib.util, pathlib
    spec = importlib.util.spec_from_file_location("mcb", pathlib.Path(__file__).resolve().parents[1] / "scripts" / "model_compat_bench.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    coding_smoke = mod.coding_smoke
    ok = coding_smoke(lambda prompt, model: "def add(a,b):\n    return a+b", "m")
    bad = coding_smoke(lambda prompt, model: "nope", "m")
    assert ok["ok"] is True
    assert bad["ok"] is False


def test_probe_diagnostics_classify_timeout(tmp_path):
    def call_fn(prompt, model):
        raise TimeoutError("timed out")
    p = probe_model("m3", call_fn)
    assert p["status"] == "unsupported"
    assert p["diagnostics"]
    assert all(d["kind"] == "timeout" for d in p["diagnostics"])


def test_probe_deep_adds_context_check():
    seen = []
    def call_fn(prompt, model):
        seen.append(prompt)
        if 'PONG' in prompt: return 'PONG'
        if 'ZEBRA42' in prompt: return 'ZEBRA42'
        if '"ok":true' in prompt: return '{"ok":true}'
        return '{"action":"none","args":[],"done":true}'
    p = probe_model('m', call_fn, deep=True)
    names = [c['name'] for c in p['checks']]
    assert 'context_follow' in names
    assert p['passed'] == 4


def test_probe_native_tool_calling_ollama(monkeypatch):
    from CORE import model_compat as mc
    class R:
        def read(self):
            return b'{"message":{"tool_calls":[{"function":{"name":"get_time","arguments":{"timezone":"UTC"}}}]}}'
        def __enter__(self): return self
        def __exit__(self, *a): return False
    monkeypatch.setattr(mc.urllib.request, "urlopen", lambda req, timeout=60: R())
    out = mc.probe_native_tool_calling_ollama("m1", host="http://x")
    assert out["ok"] is True
    assert out["mode"] == "native_ollama_tools"
