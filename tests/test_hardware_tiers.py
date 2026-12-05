# -*- coding: utf-8 -*-
"""H1–H3 — profili hardware, tier e budget (solo simulati, zero LLM/rete).

Soglie esplicite:
- RAM: small <16 GB, medium 16–47.9 GB, large ≥48 GB
- VRAM: small <8 GB, medium 8–19.9 GB, large ≥20 GB
- live_model_class: 3b <10 GB VRAM, 7b 10–19.9 GB, 14b+ ≥20 GB
- teacher offline: RAM ≥24 GB oppure VRAM ≥16 GB

Il caso chiave della Fase H: 32 GB RAM + 4 GB VRAM = tier medium
(la RAM basta per il teacher in batch) ma live ancora 3b, perché la
VRAM da 4 GB non regge un agente live più grande.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE import hardware_detector as hd  # noqa: E402
from CORE import model_catalog as mc  # noqa: E402


def _profile(ram_gb: float, vram_gb: float,
             gpu_type: str = "nvidia_cuda") -> hd.HardwareProfile:
    """Profilo sintetico: nessun rilevamento reale, nessun hardware."""
    p = hd.HardwareProfile(
        gpu_type=gpu_type if vram_gb > 0 else "none",
        ram_total_gb=ram_gb,
        vram_total_gb=vram_gb,
        memory_unified=False,
    )
    p.strategy = hd._select_strategy(
        p.gpu_type, ram_gb, vram_gb, False, model_gb=2.0)
    strat = hd.STRATEGIES[p.strategy]
    p.worker_count = strat["worker_count"]
    p.keep_alive_sec = strat["keep_alive_sec"]
    p.apply_tier()
    return p


# ── H1: tier, live_model_class, teacher offline ──────────────────

def test_classify_32gb_4gb_medium_ma_live_3b():
    info = hd.classify_tier(32.0, 4.0, "nvidia_cuda")
    assert info["ram_tier"] == "medium"
    assert info["vram_tier"] == "small"
    assert info["tier"] == "medium"
    assert info["live_model_class"] == "3b"
    assert info["can_run_teacher_offline"] is True
    assert "3b" in info["note"]


def test_classify_8gb_4gb_small_conservativo():
    info = hd.classify_tier(8.0, 4.0, "nvidia_cuda")
    assert info["tier"] == "small"
    assert info["live_model_class"] == "3b"
    assert info["can_run_teacher_offline"] is False


def test_classify_32gb_24gb_large_live_14b():
    info = hd.classify_tier(32.0, 24.0, "nvidia_cuda")
    assert info["ram_tier"] == "medium"
    assert info["vram_tier"] == "large"
    assert info["tier"] == "large"
    assert info["live_model_class"] == "14b+"
    assert info["can_run_teacher_offline"] is True


def test_classify_vram_media_live_7b():
    info = hd.classify_tier(32.0, 12.0, "nvidia_cuda")
    assert info["tier"] == "medium"
    assert info["live_model_class"] == "7b"


def test_profile_apply_tier_popola_i_campi():
    p = _profile(32.0, 4.0)
    assert (p.tier, p.live_model_class) == ("medium", "3b")
    assert p.can_run_teacher_offline is True
    assert p.tier_note
    # to_dict deve esporre i campi per GUI/JSON
    d = p.to_dict()
    assert d["tier"] == "medium"
    assert d["live_model_class"] == "3b"
    assert d["can_run_teacher_offline"] is True


# ── H3: budget per tier, limitato dalla strategia reale ──────────

def test_budget_small_8_4_conservativo():
    b = _profile(8.0, 4.0).budget
    assert b["tier"] == "small"
    assert b["num_ctx"] == 2048
    assert b["max_steps"] == 12
    assert b["tool_limit"] == 8
    assert b["compaction_threshold"] == 0.65
    assert b["worker_count"] == 1
    assert b["keep_alive"] <= 60


def test_budget_medium_32_4_live_cap_1_worker():
    b = _profile(32.0, 4.0).budget
    assert b["tier"] == "medium"
    assert b["num_ctx"] == 4096
    assert b["max_steps"] == 20
    assert b["tool_limit"] == 12
    # La strategia nvidia_light su 4 GB impone 1 worker, anche se il
    # tier medium ne suggerirebbe 2: vince il limite hardware.
    assert b["worker_count"] == 1
    assert b["keep_alive"] == 120


def test_budget_large_32_24_puo_usare_2_worker():
    b = _profile(32.0, 24.0).budget
    assert b["tier"] == "large"
    assert b["num_ctx"] == 8192
    assert b["max_steps"] == 28
    assert b["tool_limit"] == 16
    assert b["compaction_threshold"] == 0.80
    assert b["worker_count"] == 2
    assert b["keep_alive"] == 300


def test_budget_cresce_col_tier_ma_mai_oltre_la_strategia():
    small = _profile(8.0, 4.0)
    medium = _profile(32.0, 4.0)
    large = _profile(32.0, 24.0)
    assert (small.budget["num_ctx"] < medium.budget["num_ctx"]
            < large.budget["num_ctx"])
    for p in (small, medium, large):
        assert 1 <= p.budget["worker_count"] <= p.worker_count
        assert p.budget["keep_alive"] <= max(p.keep_alive_sec, 0) or (
            p.keep_alive_sec == 0)


# ── H2: MODEL_TIERS e recommend_models ──────────────────────────

def test_model_tiers_solo_open_weight_e_modelli_in_catalogo():
    assert {"small", "medium", "large"} <= set(mc.MODEL_TIERS)
    for tier, roles in mc.MODEL_TIERS.items():
        assert {"live", "teacher", "embedding"} <= set(roles), tier
        for role, names in roles.items():
            for name in names:
                assert name in mc.CATALOG, f"{tier}/{role}: {name} assente"
                assert mc.is_open_weight(name), (
                    f"{tier}/{role}: {name} non è open-weight")


def test_recommend_models_small_8_4():
    out = mc.recommend_models(_profile(8.0, 4.0))
    live = [m["name"] for m in out["live"]]
    assert "qwen2.5:1.5b" in live
    assert "qwen2.5-coder:3b" in live
    assert out["teacher"] == []
    assert [m["name"] for m in out["embedding"]] == [
        "nomic-embed-text:latest"]
    assert out["auto_download"] is False
    assert out["install"] == "manual"
    for group in ("live", "teacher", "embedding"):
        assert all(m["license"] == "open" for m in out[group])


def test_recommend_models_medium_32_4_teacher_si_live_3b():
    out = mc.recommend_models(_profile(32.0, 4.0))
    live = [m["name"] for m in out["live"]]
    teacher = [m["name"] for m in out["teacher"]]
    assert "qwen2.5-coder:3b" in live
    assert "qwen2.5-coder:14b" not in live
    assert "qwen2.5-coder:7b" in teacher
    assert "qwen2.5-coder:14b" in teacher
    assert out["can_run_teacher_offline"] is True


def test_recommend_models_large_32_24_live_14b():
    out = mc.recommend_models(_profile(32.0, 24.0))
    live = [m["name"] for m in out["live"]]
    assert "qwen2.5-coder:14b" in live
    assert "qwen2.5-coder:32b" not in live
    assert "qwen2.5-coder:14b" in [m["name"] for m in out["teacher"]]


def test_recommend_models_accetta_dict_e_non_sovrascrive_tier():
    out = mc.recommend_models({
        "ram_total_gb": 32.0,
        "vram_total_gb": 4.0,
        "tier": "medium",
        "live_model_class": "3b",
        "can_run_teacher_offline": True,
    })
    assert out["tier"] == "medium"
    assert "qwen2.5-coder:3b" in [m["name"] for m in out["live"]]
    assert out["teacher"]
    # Il catalog espone solo nomi/licenze/dimensioni: nessun download.
    assert out["auto_download"] is False


def test_recommend_models_esclude_licenze_restricted():
    out = mc.recommend_models(_profile(32.0, 24.0))
    all_models = out["live"] + out["teacher"] + out["embedding"]
    assert all(m["license"] == "open" for m in all_models)
    assert all(mc.is_open_weight(m["name"]) for m in all_models)
