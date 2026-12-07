# -*- coding: utf-8 -*-
"""think=false deve arrivare a Ollama per i reasoning model configurati.

Senza questo flag deepseek-r1 produce una lunga chain-of-thought anche
quando il worker ha bisogno solo del JSON: tempo e calore inutili, fino
al first_token_timeout. Offline: nessuna chiamata reale.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.ollama_client import ModelClient  # noqa: E402

logger = logging.getLogger("test-ollama-think")
logger.addHandler(logging.NullHandler())


def _client(think):
    cfg = {
        "ollama": {"host": "http://localhost:11434",
                   "request_timeout": 5},
        "models": {
            "worker_r1": {
                "name": "fake-r1:7b",
                "temperature": 0.1,
                "num_ctx": 4096,
                "num_predict": 384,
                "think": think,
            },
        },
    }
    return ModelClient(cfg, logger)


def test_call_invia_think_false(monkeypatch):
    client = _client(False)
    captured = {}

    def fake_post(endpoint, payload, timeout=None):
        captured["endpoint"] = endpoint
        captured["payload"] = payload
        return {"message": {"content": "{}"},
                "prompt_eval_count": 1, "eval_count": 1}

    monkeypatch.setattr(client, "_post", fake_post)
    assert client.call("worker_r1", "ciao") == "{}"
    assert captured["payload"].get("think") is False


def test_call_senza_think_non_aggiunge_il_campo(monkeypatch):
    client = _client(None)
    captured = {}

    def fake_post(endpoint, payload, timeout=None):
        captured["payload"] = payload
        return {"message": {"content": "{}"},
                "prompt_eval_count": 1, "eval_count": 1}

    monkeypatch.setattr(client, "_post", fake_post)
    client.call("worker_r1", "ciao")
    assert "think" not in captured["payload"]
