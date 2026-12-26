# -*- coding: utf-8 -*-
"""Generalizzazione hardware CPU ARM/Intel/AMD + GPU NVIDIA/ATI/Intel.

Tutti i test sono offline: nessun LLM, nessuna rete, nessun probe reale
(le funzioni di rilevamento sono mockate o usano file temporanei).
"""
from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE import hardware_detector as hd  # noqa: E402
from CORE import context_budget as cb  # noqa: E402
from CORE.ollama_client import ModelClient  # noqa: E402


# ── CPU: normalizzazione, lscpu, /proc/cpuinfo, fallback ──────────

@pytest.mark.parametrize("raw,expected", [
    ("x86_64", "x86_64"), ("amd64", "x86_64"), ("AArch64", "arm64"),
    ("arm64e", "arm64"), ("armv7l", "armv7l"), ("", ""),
])
def test_normalize_cpu_arch(raw, expected):
    assert hd.normalize_cpu_arch(raw) == expected


@pytest.mark.parametrize("raw,expected", [
    ("GenuineIntel", "intel"), ("AuthenticAMD", "amd"),
    ("0x41", "arm"), ("0x61", "apple"), ("Apple", "apple"),
])
def test_normalize_cpu_vendor(raw, expected):
    assert hd.normalize_cpu_vendor(raw) == expected


def _lscpu_proc(fields: dict):
    rows = [{"field": f"{k}:", "data": str(v)} for k, v in fields.items()]
    return SimpleNamespace(returncode=0,
                           stdout=json.dumps({"lscpu": rows}))


@pytest.mark.parametrize("fields,vendor,arch,physical,logical,tpc", [
    ({"Architecture": "x86_64", "Vendor ID": "GenuineIntel",
      "Model name": "Intel(R) Core(TM) i7-7700HQ CPU @ 2.80GHz",
      "CPU(s)": 8, "Core(s) per socket": 4, "Socket(s)": 1,
      "Thread(s) per core": 2}, "intel", "x86_64", 4, 8, 2),
    ({"Architecture": "x86_64", "Vendor ID": "AuthenticAMD",
      "Model name": "AMD Ryzen 7 5800X 8-Core Processor",
      "CPU(s)": 16, "Core(s) per socket": 8, "Socket(s)": 1,
      "Thread(s) per core": 2}, "amd", "x86_64", 8, 16, 2),
    ({"Architecture": "aarch64", "Vendor ID": "ARM",
      "Model name": "Cortex-A76",
      "CPU(s)": 8, "Core(s) per socket": 4, "Socket(s)": 2,
      "Thread(s) per core": 1}, "arm", "arm64", 8, 8, 1),
])
def test_cpu_from_lscpu_architetture(monkeypatch, fields, vendor, arch,
                                     physical, logical, tpc):
    monkeypatch.setattr(hd.subprocess, "run", lambda *a, **k: _lscpu_proc(fields))
    info = hd._cpu_from_lscpu()
    assert info is not None
    assert info["vendor"] == vendor
    assert info["arch"] == arch
    assert info["physical_cores"] == physical
    assert info["logical_cores"] == logical
    assert info["threads_per_core"] == tpc
    assert info["source"] == "lscpu"


def test_parse_cpuinfo_x86_physical_cores_smt():
    text = "\n\n".join(
        f"processor : {i}\n"
        f"vendor_id : GenuineIntel\n"
        f"model name : Intel(R) Core(TM) i7-7700HQ CPU @ 2.80GHz\n"
        f"physical id : 0\n"
        f"siblings : 4\n"
        f"core id : {i // 2}\n"
        f"cpu cores : 2\n"
        for i in range(4)
    )
    info = hd._parse_cpuinfo_text(text)
    assert info["vendor"] == "intel"
    assert info["logical_cores"] == 4
    assert info["physical_cores"] == 2
    assert info["threads_per_core"] == 2
    assert "i7-7700HQ" in info["model"]


def test_parse_cpuinfo_arm(monkeypatch):
    monkeypatch.setattr(hd.platform, "machine", lambda: "aarch64")
    text = "\n\n".join(
        f"processor : {i}\n"
        f"CPU implementer : 0x41\n"
        f"CPU architecture: 8\n"
        f"CPU part : 0xd08\n"
        f"Hardware : Raspberry Pi 4 Model B\n"
        for i in range(4)
    )
    info = hd._parse_cpuinfo_text(text)
    assert info["arch"] == "arm64"
    assert info["vendor"] == "arm"
    assert info["logical_cores"] == 4
    assert info["physical_cores"] == 4
    assert "Raspberry Pi" in info["model"]


def test_cpu_fallback_platform_senza_lscpu_ne_proc(monkeypatch):
    monkeypatch.setattr(hd, "_cpu_from_lscpu", lambda: None)
    monkeypatch.setattr(hd, "_cpu_from_proc_cpuinfo", lambda: None)
    monkeypatch.setattr(hd, "_detect_cpu_cores", lambda: 6)
    monkeypatch.setattr(hd.platform, "system", lambda: "Linux")
    monkeypatch.setattr(hd.platform, "machine", lambda: "armv7l")
    monkeypatch.setattr(hd.platform, "processor", lambda: "ARMv7")
    info = hd._detect_cpu_info()
    assert info["arch"] == "armv7l"
    assert info["vendor"] == "arm"
    assert info["model"] == "ARMv7"
    assert info["logical_cores"] == 6
    assert info["physical_cores"] == 6
    assert info["source"] == "platform"


# ── GPU: fallback sysfs Linux + tool proprietari assenti ──────────

def _make_card(root: Path, name: str, vendor: str, *, driver: str = "",
               vram_bytes: int = 0) -> Path:
    card = root / name
    dev = card / "device"
    dev.mkdir(parents=True)
    (dev / "vendor").write_text(vendor + "\n")
    if driver:
        (dev / "uevent").write_text(f"DRIVER={driver}\n")
    if vram_bytes:
        (dev / "mem_info_vram_total").write_text(str(vram_bytes) + "\n")
    return card


def test_sysfs_rileva_intel_amd_nvidia_e_filtra_vendor(tmp_path):
    _make_card(tmp_path, "card1", "0x8086", driver="i915")
    _make_card(tmp_path, "card2", "0x1002", driver="amdgpu",
               vram_bytes=8 * 1024 ** 3)
    _make_card(tmp_path, "card3", "0x10de", driver="nvidia",
               vram_bytes=6 * 1024 ** 3)
    (tmp_path / "card0").mkdir()  # senza device → ignorata

    all_gpus = hd._detect_sysfs_gpus(drm_root=tmp_path)
    vendors = [g["vendor"] for g in all_gpus]
    assert vendors == ["intel", "amd", "nvidia"]
    assert all(g["source"] == "sysfs" for g in all_gpus)
    assert all_gpus[0]["gpu_type"] == "intel_gpu"
    assert "i915" in all_gpus[0]["name"]
    assert all_gpus[1]["gpu_type"] == "amd_rocm"
    assert round(all_gpus[1]["vram_gb"], 2) == 8.0
    assert all_gpus[2]["gpu_type"] == "nvidia_cuda"
    assert round(all_gpus[2]["vram_gb"], 2) == 6.0

    amd_only = hd._detect_sysfs_gpus(vendor="amd", drm_root=tmp_path)
    assert [g["vendor"] for g in amd_only] == ["amd"]


def test_fallback_linux_nvidia_e_amd_senza_tool_proprietari(
        tmp_path, monkeypatch):
    _make_card(tmp_path, "card1", "0x10de", driver="nvidia",
               vram_bytes=4 * 1024 ** 3)
    monkeypatch.setattr(hd, "_SYS_DRM", tmp_path)

    def _boom(*a, **k):
        raise FileNotFoundError("tool assente")

    monkeypatch.setattr(hd.subprocess, "run", _boom)
    nv = hd._detect_nvidia()
    assert nv is not None and nv["vendor"] == "nvidia"
    assert nv["source"] == "sysfs"
    assert round(nv["vram_gb"], 2) == 4.0

    # Aggiunge una scheda ATI/AMD (0x1002): rilevata via sysfs senza ROCm.
    _make_card(tmp_path, "card2", "0x1002", driver="amdgpu",
               vram_bytes=8 * 1024 ** 3)
    amd = hd._detect_amd()
    assert amd is not None and amd["vendor"] == "amd"
    assert amd["gpu_type"] == "amd_rocm"
    assert amd["source"] == "sysfs"
    assert round(amd["vram_gb"], 2) == 8.0

    intel = hd._detect_intel_gpu()
    assert intel is None


# ── detect(): profili completi, secondarie, fallback ──────────────

def _cpu_intel():
    return {
        "arch": "x86_64", "vendor": "intel",
        "model": "Intel(R) Core(TM) i7-7700HQ CPU @ 2.80GHz",
        "physical_cores": 4, "logical_cores": 8,
        "threads_per_core": 2, "source": "lscpu",
    }


def _cpu_arm():
    return {
        "arch": "arm64", "vendor": "arm", "model": "Cortex-A76",
        "physical_cores": 6, "logical_cores": 6,
        "threads_per_core": 1, "source": "lscpu",
    }


def _patch_detect_base(monkeypatch, *, ram=32.0, cpu=None, model_gb=1.0):
    monkeypatch.setattr(hd, "_detect_ram_gb", lambda: ram)
    monkeypatch.setattr(hd, "_detect_cpu_info",
                        lambda: dict(cpu or _cpu_intel()))
    monkeypatch.setattr(hd, "_largest_configured_model_gb",
                        lambda: model_gb)
    monkeypatch.setattr(hd, "detect_npu", lambda: ("none", ""))
    monkeypatch.setattr(hd, "_resolved_actor_models", lambda: [
        ("llm", "m1.5b", False),
        ("decision_model", "m0.5b", False),
        ("timestral", "m0.5b", True),
    ])
    monkeypatch.setattr(hd, "_estimate_model_size_gb",
                        lambda m: {"m1.5b": 1.0, "m0.5b": 0.4}.get(m, 1.0))


def test_detect_nvidia_con_intel_igpu_secondaria(monkeypatch):
    _patch_detect_base(monkeypatch, cpu=_cpu_intel(), model_gb=1.0)
    monkeypatch.setattr(hd, "_detect_apple", lambda: None)
    monkeypatch.setattr(hd, "_detect_nvidia", lambda: {
        "name": "NVIDIA GeForce GTX 1050", "vram_gb": 4.0,
        "vendor": "nvidia", "gpu_type": "nvidia_cuda",
        "source": "nvidia-smi",
    })
    monkeypatch.setattr(hd, "_detect_amd", lambda: None)
    monkeypatch.setattr(hd, "_detect_intel_gpu", lambda: {
        "name": "Intel GPU (i915)", "vram_gb": 0.0,
        "vendor": "intel", "gpu_type": "intel_gpu",
        "source": "sysfs",
    })
    p = hd.detect()
    assert p.detection_ok is True
    assert p.gpu_type == "nvidia_cuda"
    assert p.gpu_vendor == "nvidia"
    assert p.gpu_source == "nvidia-smi"
    assert p.gpu_name == "NVIDIA GeForce GTX 1050"
    assert p.vram_total_gb == 4.0
    assert p.strategy == "nvidia_light"
    assert p.placement == "gpu"
    assert p.num_gpu == -1
    assert p.num_thread == 4  # core fisici, non 8 logici SMT
    assert (p.ram_margin_gb, p.ram_runtime_factor,
            p.vram_margin_gb, p.vram_headroom_factor) == (2.5, 1.2, 1.0, 0.85)
    assert p.cpu_vendor == "intel"
    assert p.cpu_arch == "x86_64"
    assert p.cpu_physical_cores == 4
    assert p.cpu_threads_per_core == 2
    assert p.raw_data["intel_gpu"]["vendor"] == "intel"
    assert [g["vendor"] for g in p.raw_data["secondary_gpus"]] == ["intel"]


def test_detect_amd_sysfs_con_cpu_arm(monkeypatch):
    _patch_detect_base(monkeypatch, ram=16.0, cpu=_cpu_arm(), model_gb=2.0)
    monkeypatch.setattr(hd, "_detect_apple", lambda: None)
    monkeypatch.setattr(hd, "_detect_nvidia", lambda: None)
    monkeypatch.setattr(hd, "_detect_amd", lambda: {
        "name": "AMD/ATI Radeon GPU (amdgpu)", "vram_gb": 8.0,
        "vendor": "amd", "gpu_type": "amd_rocm", "source": "sysfs",
    })
    monkeypatch.setattr(hd, "_detect_intel_gpu", lambda: None)
    p = hd.detect()
    assert p.gpu_type == "amd_rocm"
    assert p.gpu_vendor == "amd"
    assert p.gpu_source == "sysfs"
    assert p.vram_total_gb == 8.0
    assert p.strategy == "amd_light"
    assert p.placement == "gpu"
    assert p.num_gpu == -1
    assert p.num_thread == 6
    assert p.cpu_arch == "arm64"
    assert p.cpu_vendor == "arm"


def test_detect_solo_cpu_arm(monkeypatch):
    _patch_detect_base(monkeypatch, ram=16.0, cpu=_cpu_arm(), model_gb=1.0)
    monkeypatch.setattr(hd, "_detect_apple", lambda: None)
    monkeypatch.setattr(hd, "_detect_nvidia", lambda: None)
    monkeypatch.setattr(hd, "_detect_amd", lambda: None)
    monkeypatch.setattr(hd, "_detect_intel_gpu", lambda: None)
    p = hd.detect()
    assert p.gpu_type == "none"
    assert p.gpu_vendor == "none"
    assert p.gpu_source == ""
    assert p.strategy == "cpu_only"
    assert p.placement == "cpu"
    assert p.num_gpu == 0
    assert p.num_thread == 6
    assert p.cpu_arch == "arm64"
    assert "secondary_gpus" not in p.raw_data


def test_detect_apple_unified_margini_dedicati(monkeypatch):
    _patch_detect_base(monkeypatch, ram=32.0, cpu={
        "arch": "arm64", "vendor": "arm", "model": "",
        "physical_cores": 16, "logical_cores": 16,
        "threads_per_core": 1, "source": "platform",
    }, model_gb=1.0)
    monkeypatch.setattr(hd, "_detect_apple", lambda: {
        "chip": "Apple M3 Max", "ram_gb": 32.0, "bandwidth_gbps": 400.0,
    })
    monkeypatch.setattr(hd, "_detect_nvidia", lambda: None)
    monkeypatch.setattr(hd, "_detect_amd", lambda: None)
    monkeypatch.setattr(hd, "_detect_intel_gpu", lambda: None)
    p = hd.detect()
    assert p.gpu_type == "apple_metal"
    assert p.gpu_vendor == "apple"
    assert p.gpu_source == "system_profiler"
    assert p.memory_unified is True
    assert p.strategy == "unified_parallel"
    assert p.placement == "unified"
    assert p.num_gpu == -1
    assert p.num_thread == 16
    assert p.ram_margin_gb == 4.0
    assert p.vram_margin_gb == 0.0
    # macOS senza /proc/cpuinfo: vendor/modello CPU dedotti dal chip Apple.
    assert p.cpu_vendor == "apple"
    assert p.cpu_model == "Apple M3 Max"


def test_detect_fallimento_resta_coerente_e_cpu_only(monkeypatch):
    def _boom():
        raise RuntimeError("probe rotto")

    monkeypatch.setattr(hd, "_detect_ram_gb", _boom)
    p = hd.detect()
    assert p.detection_ok is False
    assert p.strategy == "cpu_only"
    assert p.placement == "cpu"
    assert p.num_gpu == 0
    assert p.num_thread >= 1
    assert p.detection_warnings
    assert p.ram_margin_gb == 2.5


# ── Margini e parametri derivati: budget, capacity, context ───────

def test_budget_espone_thread_placement_e_margini_dal_profilo():
    p = hd.HardwareProfile(
        ram_total_gb=16.0, vram_total_gb=0.0, memory_unified=False,
        gpu_type="none", cpu_cores=8, cpu_physical_cores=4,
        cpu_threads_per_core=2, strategy="cpu_only",
        placement="cpu", num_gpu=0, num_thread=0,
    )
    b = p.budget
    assert b["num_thread"] == 4
    assert b["placement"] == "cpu"
    assert b["num_gpu"] == 0
    assert (b["ram_margin_gb"], b["ram_runtime_factor"],
            b["vram_margin_gb"], b["vram_headroom_factor"]) == (
        2.5, 1.2, 1.0, 0.85)
    p2 = hd.HardwareProfile(
        ram_total_gb=32.0, vram_total_gb=4.0, gpu_type="nvidia_cuda",
        strategy="nvidia_light", placement="gpu", num_gpu=-1,
        num_thread=4, ram_margin_gb=1.5, ram_runtime_factor=1.1,
        vram_margin_gb=0.5, vram_headroom_factor=0.9,
    )
    b2 = p2.budget
    assert b2["num_gpu"] == -1
    assert b2["ram_margin_gb"] == 1.5
    assert b2["ram_runtime_factor"] == 1.1
    assert b2["vram_margin_gb"] == 0.5
    assert b2["vram_headroom_factor"] == 0.9


def test_derive_memory_margins_piattaforme():
    assert hd.derive_memory_margins({
        "memory_unified": True, "platform": "darwin"})["ram_margin_gb"] == 4.0
    linux = hd.derive_memory_margins({
        "memory_unified": False, "platform": "linux"})
    assert linux == {"ram_margin_gb": 2.5, "ram_runtime_factor": 1.2,
                     "vram_margin_gb": 1.0, "vram_headroom_factor": 0.85}
    win = hd.derive_memory_margins({
        "memory_unified": False, "platform": "win32"})
    assert win["ram_margin_gb"] == 3.5


def test_context_budget_usa_margini_del_profilo():
    meta = {"weights_gb": 1.8, "model_max_ctx": 32768,
            "arch": {"layers": 36, "kv_heads": 2,
                     "key_length": 128, "value_length": 128}}
    base_prof = {"ram_total_gb": 5.0, "vram_total_gb": 0.0,
                 "memory_unified": False, "gpu_type": "none"}
    base = cb.evaluate_context_fit("qwen2.5-coder:3b", 1024,
                                   profile=base_prof, metadata=meta)
    assert base["ram_available_gb"] == 2.5  # 5.0 - 2.5 (default)
    tight_prof = dict(base_prof, ram_margin_gb=4.0)
    tight = cb.evaluate_context_fit("qwen2.5-coder:3b", 1024,
                                    profile=tight_prof, metadata=meta)
    assert tight["ram_available_gb"] == 1.0
    assert tight["fits"] is False

    gpu_prof = {"ram_total_gb": 32.0, "vram_total_gb": 4.0,
                "memory_unified": False, "gpu_type": "nvidia_cuda"}
    default_gpu = cb.evaluate_context_fit("qwen2.5-coder:3b", 1024,
                                          profile=gpu_prof, metadata=meta)
    assert default_gpu["vram_available_gb"] == 2.55
    custom_gpu = cb.evaluate_context_fit(
        "qwen2.5-coder:3b", 1024,
        profile=dict(gpu_prof, vram_margin_gb=2.0,
                     vram_headroom_factor=0.5),
        metadata=meta)
    assert custom_gpu["vram_available_gb"] == 1.0


def test_compute_capacity_usa_margini_del_profilo(monkeypatch):
    monkeypatch.setattr(hd, "_resolved_actor_models", lambda: [
        ("llm", "m1", False), ("decision_model", "m2", False),
    ])
    monkeypatch.setattr(hd, "_estimate_model_size_gb", lambda m: 1.0)
    p = hd.HardwareProfile(
        gpu_type="none", ram_total_gb=8.0, vram_total_gb=0.0,
        cpu_cores=4, strategy="cpu_only", placement="cpu",
        ram_margin_gb=6.0, ram_runtime_factor=1.2,
    )
    hd.compute_capacity(p)
    # RAM utile = 8 - 6 = 2 GB; ogni modello 1 GB * 1.2 = 1.2 GB → 1 solo.
    assert p.capacity_cpu_models == 1
    assert p.capacity_gpu_models == 0


# ── Ollama client / Modelfile / tuner / tool ─────────────────────

def _client():
    cfg = {
        "ollama": {"host": "http://localhost:11434",
                   "request_timeout": 30, "first_token_timeout": 60},
        "models": {"worker_coder": {"name": "fake:3b",
                                    "temperature": 0.2,
                                    "num_ctx": 4096,
                                    "num_predict": 256}},
    }
    return ModelClient(cfg, logging.getLogger("test-hw"))


def test_client_deriva_num_thread_e_num_gpu_dal_profilo(
        monkeypatch):
    monkeypatch.setattr(hd, "get_profile", lambda: hd.HardwareProfile(
        strategy="cpu_only", placement="cpu", num_gpu=0, num_thread=6,
        cpu_cores=8, cpu_physical_cores=6, cpu_threads_per_core=1))
    monkeypatch.setattr("CORE.ollama_modelfile.get_modelfile_params",
                        lambda *a, **k: {})
    mc = _client()
    opts = mc._get_tuned_options("worker_coder",
                                 mc.models_cfg["worker_coder"], None)
    assert opts["num_thread"] == 6
    assert opts["num_gpu"] == 0


def test_client_config_e_modelfile_hanno_priorita_sul_profilo(
        monkeypatch):
    monkeypatch.setattr(hd, "get_profile", lambda: hd.HardwareProfile(
        strategy="nvidia_light", placement="gpu", num_gpu=-1,
        num_thread=4, cpu_cores=8, cpu_physical_cores=4,
        cpu_threads_per_core=2))
    monkeypatch.setattr("CORE.ollama_modelfile.get_modelfile_params",
                        lambda *a, **k: {})
    mc = _client()
    cfg = dict(mc.models_cfg["worker_coder"], num_thread=2, num_gpu=0)
    opts = mc._get_tuned_options("worker_coder", cfg, None)
    assert opts["num_thread"] == 2
    assert opts["num_gpu"] == 0

    monkeypatch.setattr("CORE.ollama_modelfile.get_modelfile_params",
                        lambda *a, **k: {"num_thread": 3, "num_gpu": 1})
    opts = mc._get_tuned_options("worker_coder", cfg, None)
    assert opts["num_thread"] == 3
    assert opts["num_gpu"] == 1


def test_modelfile_parsa_num_thread_e_num_gpu(monkeypatch):
    from CORE import ollama_modelfile as om
    out = ("FROM fake:3b\n"
           "PARAMETER num_ctx 8192\n"
           "PARAMETER num_thread 4\n"
           "PARAMETER num_gpu 0\n"
           "PARAMETER temperature 0.2\n")
    monkeypatch.setattr(om.subprocess, "run",
                        lambda *a, **k: SimpleNamespace(
                            returncode=0, stdout=out))
    params = om.get_modelfile_params("fake:3b")
    assert params["num_thread"] == 4
    assert params["num_gpu"] == 0
    assert params["num_ctx"] == 8192


def test_llm_tuner_override_isolati_per_istanza():
    from CORE.llm_tuner import PROFILES, TimestralLLMTuner
    orig_temp = PROFILES["fast"].temperature
    orig_last_n = PROFILES["fast"].repeat_last_n
    t1 = TimestralLLMTuner(config={"llm_tuner": {
        "fast": {"temperature": 0.99, "repeat_last_n": 77}}})
    assert t1.profiles["fast"].temperature == 0.99
    assert t1.profiles["fast"].repeat_last_n == 77
    assert PROFILES["fast"].temperature == orig_temp
    assert PROFILES["fast"].repeat_last_n == orig_last_n
    t2 = TimestralLLMTuner(config={})
    assert t2.profiles["fast"].temperature == orig_temp
    assert t2.profiles["fast"].repeat_last_n == orig_last_n


def test_sync_modelfiles_usa_core_fisici_e_num_gpu_dal_profilo(
        monkeypatch):
    from tools import sync_modelfiles as sm
    p = hd.HardwareProfile(
        gpu_type="none", strategy="cpu_only", placement="cpu", num_gpu=0,
        cpu_cores=8, cpu_physical_cores=4, cpu_threads_per_core=2,
        ram_total_gb=16.0, vram_total_gb=0.0, memory_unified=False,
        tier="medium", live_model_class="3b",
    )
    model = {"name": "qwen2.5-coder:3b", "size_gb": 3.0, "family": "qwen2",
             "quantization": "Q4_K_M", "context_length": 8192}
    text = sm.generate_modelfile(model, profile=p)
    assert "PARAMETER num_thread 4" in text
    assert "PARAMETER num_gpu 0" in text


def test_settings_store_gpu_da_profilo_amd(monkeypatch):
    from GUI import settings_store as ss
    monkeypatch.setattr(hd, "get_profile", lambda: hd.HardwareProfile(
        gpu_type="amd_rocm", detection_ok=True, strategy="amd_light"))
    monkeypatch.setattr(ss.shutil, "which", lambda name: None)
    assert ss._detect_gpu() is True
    assert ss.auto_detect_hardware_strategy() == "gpu+cpu"

    monkeypatch.setattr(hd, "get_profile", lambda: hd.HardwareProfile(
        gpu_type="none", detection_ok=True, strategy="cpu_only"))
    assert ss._detect_gpu() is False
    assert ss.auto_detect_hardware_strategy() == "cpu_only"

    # GPU vista in sysfs ma senza VRAM → strategia conservativa CPU.
    monkeypatch.setattr(hd, "get_profile", lambda: hd.HardwareProfile(
        gpu_type="nvidia_cuda", detection_ok=True, strategy="cpu_only"))
    assert ss._detect_gpu() is False


def test_hardware_panel_mostra_cpu_e_parametri_llm():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtWidgets import QApplication
    from GUI.hardware_panel import HardwarePanel
    QApplication.instance() or QApplication(sys.argv[:1])
    panel = HardwarePanel()
    panel._refresh_profile()
    labels = panel.info_labels
    assert "cpu_model" in labels and "cpu_arch" in labels
    assert "llm_params" in labels and "gpu_vendor" in labels
    assert labels["llm_params"].text().startswith("num_thread=")
    assert "placement=" in labels["llm_params"].text()
