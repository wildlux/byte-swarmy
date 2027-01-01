# -*- coding: utf-8 -*-
import json
from CORE import provider_adapter as pa


class _Resp:
    def __init__(self, payload):
        self._b = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_call_openai_compatible(monkeypatch):
    captured = {}

    def fake_urlopen(req, timeout=60):
        captured["url"] = req.full_url
        captured["timeout"] = timeout
        captured["body"] = json.loads(req.data.decode("utf-8"))
        return _Resp({"choices": [{"message": {"content": "ciao"}}]})

    monkeypatch.setattr(pa.urllib.request, "urlopen", fake_urlopen)

    out = pa.call_openai_compatible(
        "http://localhost:1234", "m1", "hi", system="sys", timeout=12, max_tokens=99)

    assert out == "ciao"
    assert captured["url"] == "http://localhost:1234/v1/chat/completions"
    assert captured["timeout"] == 12
    assert captured["body"]["model"] == "m1"
    assert captured["body"]["messages"][0]["role"] == "system"
    assert captured["body"]["messages"][1]["content"] == "hi"
    assert captured["body"]["max_tokens"] == 99


def test_list_openai_compatible_models(monkeypatch):
    def fake_urlopen(req, timeout=10):
        assert req.full_url == "http://localhost:1234/v1/models"
        return _Resp({"data": [{"id": "m1"}, {"id": "m2"}]})
    monkeypatch.setattr(pa.urllib.request, "urlopen", fake_urlopen)
    out = pa.list_openai_compatible_models("http://localhost:1234")
    assert out == [{"name": "m1", "provider": "openai-compatible"}, {"name": "m2", "provider": "openai-compatible"}]


def test_openai_compatible_adapter(monkeypatch):
    def fake_urlopen(req, timeout=60):
        if req.full_url.endswith('/v1/models'):
            return _Resp({"data": [{"id": "m1"}]})
        return _Resp({"choices": [{"message": {"content": "ok"}}]})
    monkeypatch.setattr(pa.urllib.request, "urlopen", fake_urlopen)
    ad = pa.OpenAICompatibleAdapter("http://localhost:1234")
    assert ad.discover_models()[0]["name"] == "m1"
    assert ad.generate("m1", "hi") == "ok"


def test_openai_auth_header(monkeypatch):
    captured = {}
    def fake_urlopen(req, timeout=60):
        captured['auth'] = req.headers.get('Authorization')
        return _Resp({"choices": [{"message": {"content": "ok"}}]})
    monkeypatch.setattr(pa.urllib.request, "urlopen", fake_urlopen)
    pa.call_openai_compatible("http://x", "m1", "hi", api_key="secret")
    assert captured['auth'] == "Bearer secret"
