from CORE.ollama_client import ModelClient


class _Log:
    def info(self, *a, **k): pass
    def warning(self, *a, **k): pass
    def error(self, *a, **k): pass
    def debug(self, *a, **k): pass


def _mk():
    cfg = {
        "ollama": {"host": "http://localhost:11434", "request_timeout": 30, "first_token_timeout": 12},
        "models": {
            "worker_coder": {
                "name": "qwen2.5-coder:3b",
                "num_ctx": 4096,
                "num_predict": 256,
                "temperature": 0.2,
            }
        },
    }
    return ModelClient(cfg, _Log())


def test_init_parses_timeouts():
    c = _mk()
    assert c.timeout == 30
    assert c.first_token_timeout == 12.0


def test_get_tuned_options_uses_model_cfg(monkeypatch):
    c = _mk()
    monkeypatch.setattr("CORE.ollama_modelfile.get_modelfile_params", lambda name: {})
    opts = c._get_tuned_options("worker_coder", c.models_cfg["worker_coder"], max_tokens=None)
    assert opts["num_ctx"] == 4096
    assert opts["num_predict"] == 256
    assert opts["temperature"] == 0.2
def test_clamp_options_enforces_bounds():
    c = _mk()
    out = c._clamp_options({
        "repeat_penalty": 1.0,
        "temperature": 0,
        "repeat_last_n": 9999,
        "num_predict": 999999,
        "num_thread": 0,
        "num_gpu": -5,
    })
    assert out["repeat_penalty"] >= 1.05
    assert out["temperature"] >= 0.05
    assert out["repeat_last_n"] == 256
    assert out["num_predict"] == 4096
    assert out["num_thread"] == 1
    assert out["num_gpu"] == -1
class _Tuner:
    def get_params(self, model_key):
        return {"temperature": 0.7, "num_predict": 123, "top_p": 0.9}


def test_get_tuned_options_applies_tuner(monkeypatch):
    c = _mk()
    monkeypatch.setattr("CORE.ollama_modelfile.get_modelfile_params", lambda name: {})
    c.llm_tuner = _Tuner()
    opts = c._get_tuned_options("worker_coder", c.models_cfg["worker_coder"], max_tokens=None)
    assert opts["temperature"] == 0.7
    assert opts["num_predict"] == 123
    assert opts["top_p"] == 0.9
