"""Test offline per tools/crea_agenti_op.py (nessuna rete, nessun LLM).

Verifica che il calcolo di num_ctx usi architettura e metadati reali
(CORE.context_budget), applichi il cap pratico e distingua creazione/update.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import crea_agenti_op as c  # noqa: E402

GIB = 1024 ** 3
RAM_32 = 31.22658920288086
VRAM_4 = 4.0

ARCH_MIO = {"layers": 48, "kv_heads": 4, "key_length": 128,
            "value_length": 128}
ARCH_NEM = {"layers": 24, "kv_heads": 2, "key_length": 128,
            "value_length": 128}
ARCH_SMALL = {"layers": 28, "kv_heads": 2, "key_length": 128,
              "value_length": 128}


def _model(name: str, size_gb: float, native: int, arch: dict,
           is_llm: bool = True) -> dict:
    return {
        "name": name,
        "size_bytes": int(size_gb * GIB),
        "native_ctx": native,
        "model_max_ctx": native,
        "architecture": arch,
        "arch": arch,
        "quantization": "Q4_K_M",
        "is_llm": is_llm,
    }


def test_norm_model_legge_architettura_e_contesto_da_show():
    entry = {
        "name": "demo:7b",
        "size": int(7.5 * GIB),
        "capabilities": ["completion", "tools"],
        "details": {"parameter_size": "7B", "quantization_level": "Q4_K_M"},
    }
    show = {
        "details": {"parameter_size": "7B", "context_length": 32768},
        "model_info": {
            "qwen2.block_count": 28,
            "qwen2.attention.head_count_kv": 4,
            "qwen2.attention.key_length": 128,
            "qwen2.attention.value_length": 128,
            "qwen2.context_length": 32768,
        },
    }
    m = c.norm_model(entry, show=show)
    assert m["is_llm"] is True
    assert m["arch"]["layers"] == 28
    assert m["arch"]["kv_heads"] == 4
    assert m["model_max_ctx"] == 32768
    assert round(m["weights_gb"], 1) == 7.5


def test_compute_ctx_cap_pratico_e_architettura_reale():
    # Stesso caso che prima dava 262144 (stima fissa 10 KiB/token).
    mio = _model("MIO_qwen3-coder:30b-cpu8k", 17.28, 262144, ARCH_MIO)
    assert c.compute_ctx(mio, RAM_32, VRAM_4) == c.DEFAULT_MAX_CTX
    assert c.DEFAULT_MAX_CTX == 16384


def test_compute_ctx_memoria_stretta_riduce_sotto_il_cap():
    mio = _model("MIO_qwen3-coder:30b-cpu8k", 17.28, 262144, ARCH_MIO)
    ctx = c.compute_ctx(mio, 24.0, VRAM_4)
    assert 2048 <= ctx < c.DEFAULT_MAX_CTX
    assert ctx == 8192


def test_compute_ctx_rispetta_contesto_nativo():
    small = _model("tiny:1b", 1.0, 2048, ARCH_SMALL)
    assert c.compute_ctx(small, RAM_32, VRAM_4) == 2048


def test_compute_ctx_override_max_ctx():
    mio = _model("MIO_qwen3-coder:30b-cpu8k", 17.28, 262144, ARCH_MIO)
    assert c.compute_ctx(mio, RAM_32, VRAM_4, max_ctx=8192) == 8192


def test_compute_ctx_pesi_troppo_grandi_torna_min_ctx():
    nem = _model("nemotron3:latest", 25.74, 131072, ARCH_NEM)
    assert c.compute_ctx(nem, RAM_32, VRAM_4) == c.MIN_CTX


def test_build_plan_salta_prefix_e_non_llm():
    models = [
        _model("demo:7b", 4.0, 32768, ARCH_SMALL),
        _model("AGENTE_OP_altro:1b", 1.0, 32768, ARCH_SMALL),
        _model("embed:latest", 0.3, 2048, ARCH_SMALL, is_llm=False),
    ]
    plan = c.build_plan(models, RAM_32, VRAM_4)
    assert [p["new"] for p in plan] == ["AGENTE_OP_demo:7b"]
    assert plan[0]["action"] == "create"
    assert plan[0]["ctx"] == c.DEFAULT_MAX_CTX


def test_build_plan_update_existing_solo_su_richiesta():
    models = [
        _model("demo:7b", 4.0, 32768, ARCH_SMALL),
        _model("AGENTE_OP_demo:7b", 4.0, 32768, ARCH_SMALL),
    ]
    assert c.build_plan(models, RAM_32, VRAM_4) == []
    plan = c.build_plan(models, RAM_32, VRAM_4, update_existing=True)
    assert len(plan) == 1
    assert plan[0]["action"] == "update"
    assert plan[0]["new"] == "AGENTE_OP_demo:7b"
