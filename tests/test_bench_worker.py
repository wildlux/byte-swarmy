"""test_bench_worker — benchmark del worker: ollama_reachable, CallRecorder, _totals, compare.

Nessun LLM, nessuna rete reale (monkeypatch su urlopen) e nessun worker:
si testano solo le componenti pure della misura (recorder, aggregazione,
confronto, liveness Ollama).
"""
from __future__ import annotations

import logging
import sys
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import tools.bench_worker as bw  # noqa: E402


class _FakeClient:
    """Client in-memory con gli stessi metodi usati dal recorder."""

    def __init__(self):
        self.call_streaming = lambda **kw: iter(["alpha", "beta"])
        self.call = lambda **kw: "hello world"


def test_ollama_reachable_true_quando_ollama_risponde(monkeypatch):
    class _Resp:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr("tools.bench_worker.urllib.request.urlopen",
                        lambda *a, **k: _Resp())
    assert bw.ollama_reachable("http://localhost:11434") is True


def test_ollama_reachable_fail_open_sulla_connessione(monkeypatch):
    def _boom(*a, **k):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr("tools.bench_worker.urllib.request.urlopen", _boom)
    assert bw.ollama_reachable("http://localhost:11434") is False


def test_call_recorder_stream_wrap_registra_riga():
    recorder = bw.CallRecorder()
    client = _FakeClient()
    recorder.attach(client)
    rows = list(client.call_streaming(
        model_key="worker_coder", prompt="crea file",
        system="SYS", max_tokens=8, options_override=None))
    assert rows == ["alpha", "beta"]
    assert len(recorder.rows) == 1
    r = recorder.rows[0]
    assert r["kind"] == "stream"
    assert r["model"] == "worker_coder"
    assert r["prompt_chars"] == len("crea file")
    assert r["system_chars"] == len("SYS")
    assert r["out_chars"] == len("alphabeta")
    assert r["chunks"] == 2
    assert r["seconds"] >= 0


def test_call_recorder_call_wrap_registra_riga():
    recorder = bw.CallRecorder()
    client = _FakeClient()
    recorder.attach(client)
    out = client.call(model_key="worker_coder", prompt="p", system="s",
                     max_tokens=8, options_override=None)
    assert out == "hello world"
    assert len(recorder.rows) == 1
    assert recorder.rows[0]["kind"] == "call"
    assert recorder.rows[0]["out_chars"] == len("hello world")
    assert recorder.rows[0]["chunks"] == 0


def test_totals_vuote():
    t = bw._totals([])
    assert t["calls"] == 0
    assert t["in_chars"] == 0
    assert t["est_in_tokens"] == 0
    assert t["est_out_tokens"] == 0
    assert t["llm_seconds"] == 0


def test_totals_aggrega_le_righe():
    rows = [
        {"kind": "stream", "model": "worker_coder", "prompt_chars": 10,
         "system_chars": 5, "out_chars": 4, "chunks": 2, "seconds": 1.5},
        {"kind": "call", "model": "worker_coder", "prompt_chars": 10,
         "system_chars": 5, "out_chars": 20, "chunks": 0, "seconds": 2.5},
    ]
    t = bw._totals(rows)
    assert t["calls"] == 2
    assert t["in_chars"] == 30   # 2 chiamate × (prompt + system)
    assert t["est_in_tokens"] == 7  # 30 // 4
    assert t["est_out_tokens"] == 7  # 2 chunk + 20 // 4
    assert t["llm_seconds"] == 4.0


def test_compare_stampa_confronto_baseline(caplog):
    baseline = {
        "timestamp": "2026-12-01T00:00:00",
        "prompt_version": "v1",
        "grand": {"wall_seconds": 10.0, "est_in_tokens": 100,
                  "est_out_tokens": 50, "calls": 20},
        "tasks": [{"id": "bench-create", "wall_seconds": 10.0}],
    }
    current = {
        "timestamp": "2026-12-05T00:00:00",
        "prompt_version": "v2",
        "grand": {"wall_seconds": 8.0, "est_in_tokens": 90,
                  "est_out_tokens": 45, "calls": 18},
        "tasks": [{"id": "bench-create", "wall_seconds": 8.0}],
    }
    log = logging.getLogger("bench-worker")
    with caplog.at_level(logging.INFO, logger="bench-worker"):
        bw.compare(current, baseline, log)
    out = caplog.text
    assert "CONFRONTO" in out
    assert "bench-create" in out
    assert "10.0" in out and "8.0" in out
    assert "wall" in out.lower()
