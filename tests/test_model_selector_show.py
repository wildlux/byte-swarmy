# -*- coding: utf-8 -*-
from CORE import model_selector as ms


def test_get_ollama_models_prefers_api_show(monkeypatch, tmp_path):
    calls = []

    def fake_fetch(url, timeout=5, payload=None):
        calls.append((url, payload))
        if url.endswith('/api/tags'):
            return {"models": [{"name": "m1", "size": 1, "details": {"family": "qwen2"}}]}
        if url.endswith('/api/show'):
            return {"capabilities": ["completion", "tools"], "details": {"family": "qwen2", "parameter_size": "3B"}}
        raise AssertionError(url)

    monkeypatch.setattr(ms, "_fetch_json", fake_fetch)
    monkeypatch.setattr(ms, "ROOT", tmp_path)

    models = ms.get_ollama_models(host="http://x")

    assert models[0]["capabilities"] == ["completion", "tools"]
    assert models[0]["capabilities_source"] == "api/show"
    assert (tmp_path / "state" / "model_compat_report.json").exists()


def test_get_ollama_models_fallback_to_tags(monkeypatch, tmp_path):
    def fake_fetch(url, timeout=5, payload=None):
        if url.endswith('/api/tags'):
            return {"models": [{"name": "m2", "size": 1, "details": {"capabilities": ["embedding"]}}]}
        if url.endswith('/api/show'):
            raise RuntimeError("show down")
        raise AssertionError(url)

    monkeypatch.setattr(ms, "_fetch_json", fake_fetch)
    monkeypatch.setattr(ms, "ROOT", tmp_path)

    models = ms.get_ollama_models(host="http://x")

    assert models[0]["capabilities"] == ["embedding"]
    assert models[0]["capabilities_source"] == "api/tags"


def test_get_ollama_models_unknown_capabilities_fallback(monkeypatch, tmp_path):
    def fake_fetch(url, timeout=5, payload=None):
        if url.endswith('/api/tags'):
            return {"models": [{"name": "m3", "size": 1, "details": {}}]}
        if url.endswith('/api/show'):
            return {"details": {}}
        raise AssertionError(url)

    monkeypatch.setattr(ms, "_fetch_json", fake_fetch)
    monkeypatch.setattr(ms, "ROOT", tmp_path)

    models = ms.get_ollama_models(host="http://x")

    assert models[0]["capabilities"] == ["completion"]
    assert models[0]["capabilities_source"] == "fallback"


def test_get_openai_compatible_models(monkeypatch):
    monkeypatch.setattr(ms, "get_ollama_models", ms.get_ollama_models)
    from CORE import provider_adapter as pa
    monkeypatch.setattr(pa, "list_openai_compatible_models", lambda base_url: [{"name":"m1","provider":"openai-compatible"}])
    out = ms.get_openai_compatible_models("http://x")
    assert out[0]["name"] == "m1"
    assert out[0]["provider"] == "openai-compatible"


def test_get_models_dispatch(monkeypatch):
    monkeypatch.setattr(ms, "get_ollama_models", lambda host=ms.OLLAMA_HOST: [{"name":"o"}])
    monkeypatch.setattr(ms, "get_openai_compatible_models", lambda base_url: [{"name":"x"}])
    assert ms.get_models("ollama")[0]["name"] == "o"
    assert ms.get_models("openai-compatible", base_url="http://x")[0]["name"] == "x"
