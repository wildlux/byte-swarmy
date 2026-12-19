# -*- coding: utf-8 -*-
"""Test offline per CORE.context_budget.

Verifica il fit contesto-vs-hardware senza Ollama, senza LLM e senza rete.
Il caso chiave: MIO 30B su 32GB RAM + 4GB VRAM entra in RAM ma non in VRAM;
un contesto troppo grande per la RAM disponibile viene segnalato/clampato.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.context_budget import (  # noqa: E402
    apply_context_fit,
    evaluate_config,
    evaluate_context_fit,
    kv_cache_mb,
    parse_model_info,
    parse_show_response,
)


PROFILE_32_4 = {
    "ram_total_gb": 32.0,
    "vram_total_gb": 4.0,
    "memory_unified": False,
    "gpu_type": "nvidia_cuda",
}
PROFILE_8_0 = {
    "ram_total_gb": 8.0,
    "vram_total_gb": 0.0,
    "memory_unified": False,
    "gpu_type": "none",
}

MIO_META = {
    "weights_gb": 17.28,
    "model_max_ctx": 262144,
    "arch": {"layers": 48, "kv_heads": 4, "key_length": 128, "value_length": 128},
}
QWEN3B_META = {
    "weights_gb": 1.8,
    "model_max_ctx": 32768,
    "arch": {"layers": 36, "kv_heads": 2, "key_length": 128, "value_length": 128},
}


def test_qwen3b_8k_fits_in_vram_on_4gb():
    rep = evaluate_context_fit("qwen2.5-coder:3b", 8192,
                               profile=PROFILE_32_4, metadata=QWEN3B_META)
    assert rep["fits"] is True
    assert rep["placement"] == "gpu"
    assert rep["recommended_ctx"] == 8192
    assert rep["clamp_safe"] is True


def test_mio_30b_32k_fits_in_ram_not_vram():
    rep = evaluate_context_fit("MIO_qwen3-coder:30bn-32k", 32768,
                               profile=PROFILE_32_4, metadata=MIO_META)
    assert rep["fits"] is True
    assert rep["placement"] == "cpu"
    assert rep["vram_required_gb"] > rep["vram_available_gb"]
    assert rep["ram_required_gb"] <= rep["ram_available_gb"]
    assert rep["recommended_ctx"] == 32768


def test_mio_30b_does_not_fit_on_8gb_ram():
    rep = evaluate_context_fit("MIO_qwen3-coder:30bn-32k", 32768,
                               profile=PROFILE_8_0, metadata=MIO_META)
    assert rep["fits"] is False
    assert rep["placement"] == "none"
    # pesi da soli non entrano: ridurre ctx non basta
    assert rep["recommended_ctx"] == 32768


def test_ctx_clamped_when_memory_insufficient_but_reducible():
    # Pesi 1.8GB entrano in 5GB RAM (avail 2.5, req pesi 2.16), ma KV 32k no.
    small_ram = {"ram_total_gb": 5.0, "vram_total_gb": 0.0,
                 "memory_unified": False, "gpu_type": "none"}
    rep = evaluate_context_fit("qwen2.5-coder:3b", 32768,
                               profile=small_ram, metadata=QWEN3B_META)
    assert rep["fits"] is False
    assert rep["recommended_ctx"] < 32768
    assert rep["recommended_ctx"] >= 512


def test_apply_context_fit_clamps_only_when_trusted():
    cfg = {
        "models": {
            "worker_mio30b": {"name": "MIO_qwen3-coder:30bn-32k", "num_ctx": 32768},
            "worker_coder": {"name": "qwen2.5-coder:3b", "num_ctx": 8192},
        }
    }
    # name-only, arch sconosciuta per MIO => clamp_safe False, nessuna mutazione
    reports = apply_context_fit(cfg, profile=PROFILE_8_0, live_metadata=False)
    assert cfg["models"]["worker_mio30b"]["num_ctx"] == 32768
    assert reports["worker_mio30b"]["clamped"] is False
    # qwen2.5-coder:3b è noto nella tabella arch: se non entra, clamp_safe True
    # ma su 8GB RAM 3B entra (pesi ~2GB + KV piccolo) quindi fits.
    assert reports["worker_coder"]["fits"] is True


def test_apply_context_fit_clamps_trusted_when_ctx_too_large():
    # Pesi 3B entrano in 5GB RAM, ma KV 32k no: clamp sicuro (arch nota da tabella).
    small_ram = {"ram_total_gb": 5.0, "vram_total_gb": 0.0,
                 "memory_unified": False, "gpu_type": "none"}
    cfg = {"models": {"worker_coder": {"name": "qwen2.5-coder:3b", "num_ctx": 32768}}}
    reports = apply_context_fit(cfg, profile=small_ram, live_metadata=False)
    assert reports["worker_coder"]["clamp_safe"] is True
    assert reports["worker_coder"]["fits"] is False
    assert cfg["models"]["worker_coder"]["num_ctx"] < 32768
    assert reports["worker_coder"]["clamped"] is True


def test_apply_context_fit_respects_allow_estimated_clamp():
    small_ram = {"ram_total_gb": 4.0, "vram_total_gb": 0.0,
                 "memory_unified": False, "gpu_type": "none"}
    cfg = {"models": {"m": {"name": "unknown-model:30b", "num_ctx": 32768}}}
    reports = apply_context_fit(cfg, profile=small_ram, live_metadata=False,
                                allow_estimated_clamp=True)
    # 30b non entra nemmeno come pesi su 4GB: no clamp possibile
    assert reports["m"]["clamped"] is False
    assert cfg["models"]["m"]["num_ctx"] == 32768


def test_native_ctx_limit_reported_and_clamped_when_known():
    meta = dict(QWEN3B_META)
    meta["model_max_ctx"] = 4096
    rep = evaluate_context_fit("qwen2.5-coder:3b", 8192,
                               profile=PROFILE_32_4, metadata=meta)
    assert rep["fits"] is False
    assert rep["model_max_ctx"] == 4096
    assert rep["recommended_ctx"] == 4096


def test_parse_model_info_qwen3moe():
    info = {
        "qwen3moe.context_length": 262144,
        "qwen3moe.block_count": 48,
        "qwen3moe.attention.head_count": 32,
        "qwen3moe.attention.head_count_kv": 4,
        "qwen3moe.attention.key_length": 128,
        "qwen3moe.attention.value_length": 128,
    }
    parsed = parse_model_info(info)
    assert parsed["model_max_ctx"] == 262144
    arch = parsed["arch"]
    assert arch["layers"] == 48
    assert arch["kv_heads"] == 4
    assert arch["key_length"] == 128


def test_parse_show_response_uses_size_and_model_info():
    show = {
        "details": {"parameter_size": "30.5B", "quantization_level": "Q4_K_M"},
        "model_info": {
            "qwen3moe.context_length": 262144,
            "qwen3moe.block_count": 48,
            "qwen3moe.attention.head_count_kv": 4,
            "qwen3moe.attention.key_length": 128,
            "qwen3moe.attention.value_length": 128,
        },
    }
    meta = parse_show_response(show, size_bytes=18 * 1024**3)
    assert round(meta["weights_gb"], 1) == 18.0
    assert meta["model_max_ctx"] == 262144
    assert meta["arch"]["layers"] == 48


def test_kv_cache_mb_known_model():
    mb = kv_cache_mb(8192, None, "qwen2.5-coder:3b")
    # 36 layers * 2 kv_heads * (128+128) * 2 bytes * 8192 = 288 MiB
    assert 280 <= mb <= 296


def test_evaluate_config_reports_all_models():
    cfg = {
        "ollama": {"host": "http://127.0.0.1:11434"},
        "models": {
            "a": {"name": "qwen2.5-coder:3b", "num_ctx": 8192},
            "b": {"name": "MIO_qwen3-coder:30bn-32k", "num_ctx": 32768},
            "bad": {"name": "qwen2.5:1.5b"},  # no num_ctx -> skipped
        },
    }
    reports = evaluate_config(cfg, profile=PROFILE_32_4, metadata={
        "MIO_qwen3-coder:30bn-32k": MIO_META,
        "qwen2.5-coder:3b": QWEN3B_META,
    })
    assert set(reports.keys()) == {"a", "b"}
    assert reports["a"]["fits"] is True
    assert reports["b"]["fits"] is True
