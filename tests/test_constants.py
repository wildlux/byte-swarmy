from CORE.constants import weight_default_model


def test_weight_default_model_known_and_fallback():
    v = weight_default_model("orchestrator", "light")
    assert isinstance(v, str) and v
    assert weight_default_model("unknown", "x") == "qwen2.5:1.5b"
