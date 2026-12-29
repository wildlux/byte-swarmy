from CORE.config_model import load_typed_config


def test_load_typed_config_smoke():
    cfg = load_typed_config("CONFIG/config.toml")
    assert cfg.ollama.host.startswith("http")
    assert isinstance(cfg.ollama.request_timeout, int)
    assert cfg.paths.project_root
    assert isinstance(cfg.security.max_file_size_bytes, int)
    assert isinstance(cfg.orchestrator.max_task_retries, int)
    assert cfg.models.worker_coder.name


def test_load_typed_config_raw_contains_sections():
    cfg = load_typed_config("CONFIG/config.toml")
    assert isinstance(cfg.raw, dict)
    assert "ollama" in cfg.raw
    assert "models" in cfg.raw
