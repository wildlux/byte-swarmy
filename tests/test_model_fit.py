from CORE.model_fit import assess_model


def test_assess_model_returns_shape(monkeypatch):
    monkeypatch.setattr("CORE.model_fit._gpu_vram_mb", lambda: (4096, 500))
    monkeypatch.setattr("CORE.model_fit._model_size_gb", lambda name: 3.0)
    r = assess_model("m:1", context=8192)
    assert r["status"] in {"ok", "warn", "big", "unknown"}
    assert "note" in r
