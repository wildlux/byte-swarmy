# -*- coding: utf-8 -*-
import json
from CORE.ollama_client import ModelClient


class _Resp:
    def __init__(self, payload):
        self._b = json.dumps(payload).encode("utf-8")
    def read(self):
        return self._b
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False


def test_modelclient_call_openai_compatible(monkeypatch):
    captured = {}
    def fake_urlopen(req, timeout=60):
        captured["url"] = req.full_url
        captured["body"] = json.loads(req.data.decode("utf-8"))
        return _Resp({"choices": [{"message": {"content": "ok"}}]})
    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    cfg = {
        "ollama": {"host": "http://localhost:11434", "request_timeout": 30},
        "models": {
            "worker_coder": {
                "name": "local-model",
                "provider": "openai-compatible",
                "base_url": "http://localhost:1234",
                "timeout": 12,
            }
        },
    }
    mc = ModelClient.__new__(ModelClient)
    # minimal init
    mc.cfg = cfg
    mc.models_cfg = cfg["models"]
    mc.host = "http://localhost:11434"
    mc.timeout = 30
    mc.current_model = None
    mc.last_call_ts = 0
    mc.log = __import__("logging").getLogger("t")
    mc.last_options_used = {}
    mc._explicit_keep_alive = lambda: None
    mc._prepare_chat_options = lambda *a, **k: {}
    mc._build_chat_payload = lambda *a, **k: {}
    mc._post = lambda *a, **k: (_ for _ in ()).throw(AssertionError("should not post to ollama"))
    mc._save_call_metrics = lambda *a, **k: None
    mc._unload = lambda *a, **k: None

    out = mc.call("worker_coder", "hello", system="sys", max_tokens=55)
    assert out == "ok"
    assert captured["url"] == "http://localhost:1234/v1/chat/completions"
    assert captured["body"]["model"] == "local-model"
