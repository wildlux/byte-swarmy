"""hardware_detector.py — Rilevamento hardware automatico per BYTE-SWARMY.

Rileva il tipo di GPU (Apple Metal / NVIDIA CUDA / AMD ROCm / nessuna),
la memoria disponibile (unificata vs dedicata) e suggerisce automaticamente:
  - numero di Worker paralleli ottimale
  - keep_alive (secondi di permanenza modelli in RAM)
  - strategia di distribuzione CPU/GPU
  - modelli raccomandati in base alla RAM/VRAM

Compatibile con:
  - Apple Silicon (M1/M2/M3/M4) — memoria unificata, Metal
  - NVIDIA (RTX 30/40/50, H100, A100) — VRAM dedicata, CUDA
  - AMD/ATI (Radeon, Instinct) — ROCm se presente, altrimenti fallback sysfs
  - Intel iGPU/Arc — rilevamento sysfs, fallback conservativo CPU
  - CPU ARM / Intel / AMD — architettura, vendor, core fisici e num_thread
  - Solo CPU (no GPU) — fallback

I parametri LLM derivati dal profilo (num_thread, num_gpu/placement,
num_ctx, keep_alive, margini RAM/VRAM) sono esposti su HardwareProfile e
usati da context_budget, ollama_client e dai tool Modelfile.

L'auto-rilevamento avviene al boot di byte-swarmy. L'utente può anche
forzare una configurazione manuale via CONFIG/config.toml [hardware].
"""
from __future__ import annotations

import json
import os
import platform
import re
import subprocess
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional
import logging
_OUT = sys.stdout

log = logging.getLogger("byte-swarmy.hardware_detector")


# Path della root del progetto (parent di CORE/)
_BASE = Path(__file__).resolve().parent.parent


# ═══════════════════════════════════════════════════════════════
# Dataclass: profilo hardware
# ═══════════════════════════════════════════════════════════════

@dataclass
class HardwareProfile:
    """Profilo hardware rilevato + suggerimenti di strategia.

    Tutti i campi sono auto-popolati da detect(). L'utente può leggere
    questi valori dalla GUI (pannello "Hardware & Modelli") e l'orchestratore
    li usa per configurare ModelClient e WorkerPool.
    """
    # ── Rilevamento grezzo ────────────────────────────────────────
    gpu_type: str = "none"           # "apple_metal"|"nvidia_cuda"|"amd_rocm"|"intel_gpu"|"none"
    gpu_name: str = ""               # es. "Apple M3 Max", "NVIDIA GeForce RTX 4090"
    gpu_vendor: str = "none"         # "apple" | "nvidia" | "amd" | "intel" | "none"
    gpu_source: str = ""             # "system_profiler"|"nvidia-smi"|"rocm-smi"|"sysfs"
    memory_unified: bool = False     # True per Apple Silicon, False per NVIDIA/AMD dedicata
    ram_total_gb: float = 0.0        # RAM sistema (totale)
    vram_total_gb: float = 0.0       # VRAM GPU (= ram_total_gb se unified)
    bandwidth_gbps: float = 0.0      # bandwidth memoria (100-400 Apple, 10-20 PCIe)
    cpu_cores: int = 0               # core logici CPU
    cpu_physical_cores: int = 0      # core fisici CPU (senza SMT)
    cpu_threads_per_core: int = 1    # thread per core
    cpu_arch: str = ""               # "x86_64" | "arm64" | "armv7l" | ...
    cpu_vendor: str = ""             # "intel" | "amd" | "arm" | "apple" | ...
    cpu_model: str = ""              # es. "Intel(R) Core(TM) i7-7700HQ CPU"
    platform: str = ""               # "darwin" | "linux" | "win32"

    # ── NPU (neural processing unit, UX pending) ─────────────────
    npu_type: str = "none"           # "none" | "nvidia" | "intel_gaudi" | ...
    npu_name: str = ""               # nome NPU es. "NVIDIA NPU"

    # ── Suggerimenti strategia ────────────────────────────────────
    strategy: str = "cpu_only"       # nome strategia (vedi STRATEGIES sotto)
    worker_count: int = 1            # Worker paralleli raccomandati
    keep_alive_sec: int = 0          # secondi keep_alive per Ollama
    models_in_ram: int = 1           # modelli caricati simultaneamente
    description: str = ""            # descrizione umana della strategia
    model_size_gb: float = 0.0       # dimensione stimata del modello più grande
    model_fits_vram: bool = False    # True se il modello entra in VRAM disponibile
    num_thread: int = 0              # thread CPU consigliati per Ollama
    num_gpu: int = 0                 # 0 = CPU only, -1 = offload automatico
    placement: str = "cpu"           # "cpu" | "gpu" | "unified" | "gpu+cpu"
    # Margini memoria derivati dal profilo (usati da capacity/context budget)
    ram_margin_gb: float = 2.5
    ram_runtime_factor: float = 1.2
    vram_margin_gb: float = 1.0
    vram_headroom_factor: float = 0.85

    # ── Tier hardware (H1/H3) ─────────────────────────────────────
    tier: str = "small"              # "small" | "medium" | "large"
    live_model_class: str = "3b"     # "3b" | "7b" | "14b+"
    can_run_teacher_offline: bool = False  # 7b/14b in batch, non live
    tier_note: str = ""              # spiegazione umana delle soglie

    # ── Capacità calcolata dai modelli REALI (compute_capacity) ──
    capacity_gpu_models: int = 0     # attori che stanno in VRAM
    capacity_cpu_models: int = 0     # attori che stanno in RAM (CPU)
    capacity_note: str = ""          # nota umana sul piano di carico

    # ── Stato rilevamento ─────────────────────────────────────────
    detection_ok: bool = True        # False se rilevamento fallito (fallback a cpu_only)
    detection_warnings: list = field(default_factory=list)  # warning non fatali
    raw_data: dict = field(default_factory=dict)  # dati grezzi per debug

    def to_dict(self) -> dict:
        return asdict(self)

    def apply_tier(self) -> dict:
        """Calcola e applica tier/live class/teacher offline (H1)."""
        info = classify_tier(
            self.ram_total_gb, self.vram_total_gb,
            self.gpu_type, self.memory_unified)
        self.tier = info["tier"]
        self.live_model_class = info["live_model_class"]
        self.can_run_teacher_offline = info["can_run_teacher_offline"]
        self.tier_note = info["note"]
        return info

    @property
    def budget(self) -> dict:
        """Budget operativo per tier, limitato dalla strategia reale (H3)."""
        return budget_for_profile(self)

    @property
    def supports_multi_model(self) -> bool:
        """True se l'hardware supporta più modelli in RAM simultaneamente."""
        return self.models_in_ram >= 2

    @property
    def supports_parallel_workers(self) -> bool:
        """True se l'hardware supporta Worker paralleli."""
        return self.worker_count >= 2

    @property
    def summary(self) -> str:
        """Riepilogo one-line per GUI/log."""
        gpu_str = self.gpu_name or self.gpu_type.upper()
        mem_str = (f"{self.ram_total_gb:.0f}GB unified"
                   if self.memory_unified
                   else f"{self.ram_total_gb:.0f}GB RAM + {self.vram_total_gb:.0f}GB VRAM")
        cpu_bits = " ".join(
            x for x in (self.cpu_vendor, self.cpu_arch) if x)
        cpu_str = f", cpu={cpu_bits}" if cpu_bits else ""
        text = (f"{gpu_str} ({mem_str}) → strategy={self.strategy}, "
                f"workers={self.worker_count}, keep_alive={self.keep_alive_sec}s, "
                f"tier={self.tier}/{self.live_model_class}{cpu_str}, "
                f"threads={self.num_thread}, num_gpu={self.num_gpu}")
        if self.npu_type and self.npu_type != "none":
            text += f", npu={self.npu_type}"
            if self.npu_name:
                text += f" ({self.npu_name})"
        return text


# ═══════════════════════════════════════════════════════════════
# Strategie predefinite
# ═══════════════════════════════════════════════════════════════

STRATEGIES = {
    "unified_parallel": {
        "description": "Memoria unificata Apple Silicon con ≥32GB — 4 Worker paralleli, "
                       "4 modelli caricati simultaneamente, keep_alive lungo",
        "worker_count": 4,
        "keep_alive_sec": 600,
        "models_in_ram": 4,
    },
    "unified_light": {
        "description": "Memoria unificata Apple Silicon con 16GB — 2 Worker, "
                       "2 modelli simultanei, keep_alive medio",
        "worker_count": 2,
        "keep_alive_sec": 300,
        "models_in_ram": 2,
    },
    "nvidia_dual": {
        "description": "NVIDIA con VRAM ≥20GB — 2 Worker su GPU, 2 modelli simultanei",
        "worker_count": 2,
        "keep_alive_sec": 300,
        "models_in_ram": 2,
    },
    "nvidia_cpu_split": {
        "description": "NVIDIA con VRAM 8-20GB — 1 Worker su GPU + 1 su CPU, "
                       "context switching rapido",
        "worker_count": 2,
        "keep_alive_sec": 60,
        "models_in_ram": 2,
    },
    "nvidia_light": {
        "description": "NVIDIA con VRAM 4-8GB e modello piccolo — 1 Worker su GPU, "
                       "keep_alive medio. La GPU viene usata per modelli che entrano "
                       "in VRAM (es. qwen2.5:1.5b su GTX 1050 4GB).",
        "worker_count": 1,
        "keep_alive_sec": 120,
        "models_in_ram": 1,
    },
    "amd_dual": {
        "description": "AMD ROCm con VRAM ≥16GB — 2 Worker su GPU, 2 modelli simultanei",
        "worker_count": 2,
        "keep_alive_sec": 300,
        "models_in_ram": 2,
    },
    "amd_light": {
        "description": "AMD ROCm con VRAM 4-16GB e modello piccolo — 1 Worker su GPU",
        "worker_count": 1,
        "keep_alive_sec": 120,
        "models_in_ram": 1,
    },
    "cpu_only": {
        "description": "Solo CPU (no GPU) — 1 Worker, 1 modello, context switch immediato",
        "worker_count": 1,
        "keep_alive_sec": 0,
        "models_in_ram": 1,
    },
}


# ═══════════════════════════════════════════════════════════════
# Tier hardware e budget operativo (H1–H3)
# ═══════════════════════════════════════════════════════════════

# Soglie ESPLICITE. La RAM da sola non alza il live: il tier è il massimo
# tra la classe RAM (batch/teacher) e la classe VRAM (inferenza live).
TIER_ORDER = {"small": 0, "medium": 1, "large": 2}
TIER_RAM_THRESHOLDS_GB = {"medium": 16.0, "large": 48.0}
TIER_VRAM_THRESHOLDS_GB = {"medium": 8.0, "large": 20.0}
LIVE_CLASS_VRAM_THRESHOLDS_GB = {"7b": 10.0, "14b+": 20.0}
TEACHER_MIN_RAM_GB = 24.0
TEACHER_MIN_VRAM_GB = 16.0

TIER_BUDGETS = {
    "small": {
        "num_ctx": 2048,
        "max_steps": 12,
        "tool_limit": 8,
        "compaction_threshold": 0.65,
        "worker_count": 1,
        "keep_alive": 60,
    },
    "medium": {
        "num_ctx": 4096,
        "max_steps": 20,
        "tool_limit": 12,
        "compaction_threshold": 0.75,
        "worker_count": 2,
        "keep_alive": 120,
    },
    "large": {
        "num_ctx": 8192,
        "max_steps": 28,
        "tool_limit": 16,
        "compaction_threshold": 0.80,
        "worker_count": 4,
        "keep_alive": 300,
    },
}


def _tier_from_gb(value: float, medium: float, large: float) -> str:
    if value >= large:
        return "large"
    if value >= medium:
        return "medium"
    return "small"


def classify_tier(ram_gb: float, vram_gb: float,
                  gpu_type: str = "none",
                  memory_unified: bool = False) -> dict:
    """Classifica un profilo hardware con soglie esplicite (H1).

    - RAM: small <16, medium 16–47.9, large ≥48 GB
    - VRAM: small <8, medium 8–19.9, large ≥20 GB
    - live_model_class: 3b <10, 7b 10–19.9, 14b+ ≥20 GB VRAM
    - teacher offline: RAM ≥24 GB oppure VRAM ≥16 GB

    Il tier è il massimo tra RAM e VRAM. Esempio Fase H: 32 GB RAM +
    4 GB VRAM → tier medium (teacher possibile) ma live_model_class 3b.
    """
    ram_gb = max(0.0, float(ram_gb or 0.0))
    vram_gb = max(0.0, float(vram_gb or 0.0))

    ram_tier = _tier_from_gb(
        ram_gb, TIER_RAM_THRESHOLDS_GB["medium"],
        TIER_RAM_THRESHOLDS_GB["large"])
    vram_tier = _tier_from_gb(
        vram_gb, TIER_VRAM_THRESHOLDS_GB["medium"],
        TIER_VRAM_THRESHOLDS_GB["large"])
    tier = max(
        (ram_tier, vram_tier),
        key=lambda t: TIER_ORDER[t])

    if vram_gb >= LIVE_CLASS_VRAM_THRESHOLDS_GB["14b+"]:
        live_model_class = "14b+"
    elif vram_gb >= LIVE_CLASS_VRAM_THRESHOLDS_GB["7b"]:
        live_model_class = "7b"
    else:
        live_model_class = "3b"

    can_teacher = (
        ram_gb >= TEACHER_MIN_RAM_GB or vram_gb >= TEACHER_MIN_VRAM_GB)

    unified = " (unificata)" if memory_unified else ""
    note = (f"RAM {ram_gb:.0f}GB ({ram_tier}) + "
            f"VRAM {vram_gb:.0f}GB{unified} ({vram_tier}) → "
            f"tier {tier}, live {live_model_class}")
    if can_teacher and live_model_class == "3b":
        note += "; teacher offline possibile via RAM, live no"

    return {
        "ram_tier": ram_tier,
        "vram_tier": vram_tier,
        "tier": tier,
        "live_model_class": live_model_class,
        "can_run_teacher_offline": can_teacher,
        "note": note,
    }


def budget_for_tier(tier: str) -> dict:
    """Budget base per tier (copia, così il chiamante non muta la tabella)."""
    base = dict(TIER_BUDGETS.get(str(tier), TIER_BUDGETS["small"]))
    base["tier"] = tier if tier in TIER_BUDGETS else "small"
    return base


# ── H7 (2026-12-05): matrice decisionale hardware live/teacher ──────
HARDWARE_DECISION_MATRIX: dict[str, dict] = {
    # GTX 1050 4GB (limite hardware) + 32GB RAM: teacher via RAM, live 3b.
    "teacher_32_4": {
        "ram_gb": 32.0, "vram_gb": 4.0, "gpu_type": "nvidia_cuda",
        "memory_unified": False, "tier": "medium", "live_model_class": "3b",
        "teacher_unlocks": True,
        "note": "GTX 1050 4GB resta il limite: teacher via RAM, live 3b",
    },
    # Wide: 64GB RAM + 24GB VRAM → teacher + live 14b+.
    "wide_64_24": {
        "ram_gb": 64.0, "vram_gb": 24.0, "gpu_type": "nvidia_cuda",
        "memory_unified": False, "tier": "large", "live_model_class": "14b+",
        "teacher_unlocks": True,
        "note": "Wide: teacher e live 14b+",
    },
}


def hardware_decision(ram_gb: float, vram_gb: float, gpu_type: str = "none",
                     memory_unified: bool = False) -> dict:
    """H7: matrice decisionale hardware — cosa sblocca live vs teacher.

    Deriva la decisione dalle soglie di classificazione (H1) e la espone
    nella forma della matrice decisionale: per configurazione hardware
    (es. 32GB RAM vs 24GB VRAM vs 64GB) indica il tier, la live model class
    e se il teacher offline è unlockato.
    """
    info = classify_tier(ram_gb, vram_gb, gpu_type, memory_unified)
    return {
        "ram_gb": float(ram_gb or 0.0),
        "vram_gb": float(vram_gb or 0.0),
        "gpu_type": gpu_type,
        "memory_unified": bool(memory_unified),
        "ram_tier": info["ram_tier"],
        "vram_tier": info["vram_tier"],
        "tier": info["tier"],
        "live_model_class": info["live_model_class"],
        "teacher_unlocks": info["can_run_teacher_offline"],
        "note": info["note"],
    }


def _profile_value(profile, key: str, default=None):
    if isinstance(profile, dict):
        return profile.get(key, default)
    return getattr(profile, key, default)


def _profile_float(profile, key: str, default: float) -> float:
    """Legge un margine numerico dal profilo con fallback sicuro."""
    raw = _profile_value(profile, key, None)
    if raw is None:
        return float(default)
    try:
        return float(raw)
    except (TypeError, ValueError):
        return float(default)


_CPU_ARCH_ALIASES = {
    "x86_64": "x86_64",
    "amd64": "x86_64",
    "x64": "x86_64",
    "x86-64": "x86_64",
    "i386": "x86",
    "i686": "x86",
    "i86pc": "x86",
    "aarch64": "arm64",
    "arm64": "arm64",
    "arm64e": "arm64",
    "armv8": "arm64",
    "armv8l": "arm64",
    "armv7l": "armv7l",
    "armv7": "armv7l",
    "armv6l": "armv6l",
}

_CPU_IMPLEMENTER_VENDORS = {
    "0x41": "arm",
    "0x42": "broadcom",
    "0x43": "cavium",
    "0x44": "dec",
    "0x48": "hisilicon",
    "0x4e": "nvidia",
    "0x51": "qualcomm",
    "0x53": "samsung",
    "0x61": "apple",
    "0xc0": "ampere",
}

# Placement dei modelli e offload GPU derivati dalla strategia.
_STRATEGY_PLACEMENT = {
    "unified_parallel": "unified",
    "unified_light": "unified",
    "nvidia_dual": "gpu",
    "nvidia_cpu_split": "gpu+cpu",
    "nvidia_light": "gpu",
    "amd_dual": "gpu",
    "amd_light": "gpu",
    "cpu_only": "cpu",
}


def normalize_cpu_arch(raw: str) -> str:
    """Normalizza l'architettura CPU (es. x86_64, arm64, armv7l)."""
    value = str(raw or "").strip().lower()
    if not value:
        return ""
    return _CPU_ARCH_ALIASES.get(value, value)


def normalize_cpu_vendor(raw: str) -> str:
    """Normalizza il vendor CPU (Intel, AMD, ARM, Apple, ...)."""
    value = str(raw or "").strip()
    if not value:
        return ""
    low = value.lower()
    if low.startswith("0x"):
        return _CPU_IMPLEMENTER_VENDORS.get(low, low)
    if "genuineintel" in low or low == "intel" or "intel" in low:
        return "intel"
    if ("authenticamd" in low or low == "amd"
            or "advanced micro devices" in low or "amd" in low):
        return "amd"
    if "apple" in low:
        return "apple"
    if low in ("arm", "arm ltd", "arm limited") or low.startswith("arm "):
        return "arm"
    return low


def recommended_num_threads(profile) -> int:
    """Thread CPU consigliati per Ollama: core fisici, non thread logici.

    Evita di far competere SMT con l'inferenza e mantiene il carico termico
    prevedibile. Fallback: core logici / thread-per-core, minimo 1.
    """
    logical = int(_profile_value(profile, "cpu_cores", 0) or 0)
    physical = int(_profile_value(profile, "cpu_physical_cores", 0) or 0)
    try:
        tpc = max(1, int(_profile_value(profile, "cpu_threads_per_core", 1) or 1))
    except (TypeError, ValueError):
        tpc = 1
    if physical > 0:
        threads = physical
    elif logical > 0:
        threads = logical // tpc if tpc > 1 else logical
    else:
        threads = 1
    return max(1, int(threads))


def placement_for_strategy(strategy: str) -> str:
    """Placement principale dei modelli per la strategia data."""
    return _STRATEGY_PLACEMENT.get(str(strategy or "cpu_only"), "cpu")


def num_gpu_for_strategy(strategy: str) -> int:
    """Valore num_gpu consigliato: 0 su CPU-only, -1 (auto) su GPU/unified."""
    return 0 if placement_for_strategy(strategy) == "cpu" else -1


def derive_memory_margins(profile) -> dict:
    """Margini memoria derivati dal profilo (piattaforma + memoria unificata).

    I margini sono campi del profilo, non costanti universali: un chiamante
    può sovrascriverli (es. server headless o GUI più pesante) e capacity /
    context_budget li usano direttamente. I default restano conservativi e
    coerenti con i valori storici su Linux dedicato.
    """
    unified = bool(_profile_value(profile, "memory_unified", False))
    platform_name = str(_profile_value(profile, "platform", "") or "").lower()
    if unified:
        ram_margin = 4.0
        vram_margin = 0.0
        vram_headroom = 0.85
    else:
        ram_margin = 2.5
        vram_margin = 1.0
        vram_headroom = 0.85
        if platform_name in ("win32", "windows"):
            ram_margin = 3.5
    return {
        "ram_margin_gb": ram_margin,
        "ram_runtime_factor": 1.2,
        "vram_margin_gb": vram_margin,
        "vram_headroom_factor": vram_headroom,
    }


def budget_for_profile(profile) -> dict:
    """Budget effettivo: base del tier, limitata dalla strategia reale.

    `worker_count` e `keep_alive` non possono superare quelli scelti per
    l'hardware concreto (es. 32 GB RAM + 4 GB VRAM resta a 1 worker).
    Accetta un HardwareProfile o un dict (es. profilo serializzato in JSON).
    """
    tier = _profile_value(profile, "tier")
    if tier not in TIER_BUDGETS:
        info = classify_tier(
            _profile_value(profile, "ram_total_gb", 0.0) or 0.0,
            _profile_value(profile, "vram_total_gb", 0.0) or 0.0,
            _profile_value(profile, "gpu_type", "none") or "none",
            bool(_profile_value(profile, "memory_unified", False)))
        tier = info["tier"]

    budget = budget_for_tier(tier)
    budget["live_model_class"] = (
        _profile_value(profile, "live_model_class")
        or classify_tier(
            _profile_value(profile, "ram_total_gb", 0.0) or 0.0,
            _profile_value(profile, "vram_total_gb", 0.0) or 0.0,
        )["live_model_class"])

    worker_cap = _profile_value(profile, "worker_count", 1)
    try:
        worker_cap = max(1, int(worker_cap or 1))
    except (TypeError, ValueError):
        worker_cap = 1
    budget["worker_count"] = min(budget["worker_count"], worker_cap)

    keep_cap = _profile_value(profile, "keep_alive_sec", None)
    try:
        keep_cap = int(keep_cap) if keep_cap is not None else None
    except (TypeError, ValueError):
        keep_cap = None
    if keep_cap is None:
        keep_cap = budget["keep_alive"]
    budget["keep_alive"] = max(0, min(budget["keep_alive"], keep_cap))

    # Parametri LLM derivati dal profilo hardware (non costanti globali).
    budget["num_thread"] = int(
        _profile_value(profile, "num_thread", 0) or 0) or recommended_num_threads(profile)
    placement = _profile_value(profile, "placement", None)
    if not placement:
        placement = placement_for_strategy(_profile_value(profile, "strategy", "cpu_only"))
    budget["placement"] = placement
    raw_num_gpu = _profile_value(profile, "num_gpu", None)
    budget["num_gpu"] = (
        int(raw_num_gpu) if raw_num_gpu is not None
        else (0 if placement == "cpu" else -1))
    for key, default in (
        ("ram_margin_gb", 2.5),
        ("ram_runtime_factor", 1.2),
        ("vram_margin_gb", 1.0),
        ("vram_headroom_factor", 0.85),
    ):
        budget[key] = _profile_float(profile, key, default)
    return budget


# ═══════════════════════════════════════════════════════════════
# Rilevamento: Apple Silicon
# ═══════════════════════════════════════════════════════════════

def _detect_apple() -> Optional[dict]:
    """Rileva Apple Silicon e ritorna dict con chiavi: chip, ram_gb, bandwidth_gbps.

    Ritorna None se non è un Mac o se il rilevamento fallisce.
    """
    if platform.system() != "Darwin":
        return None
    try:
        # system_profiler per dettagli hardware
        result = subprocess.run(
            ["system_profiler", "SPHardwareDataType"],
            capture_output=True, text=True, timeout=5,
        )
        if result.returncode != 0:
            return None
        output = result.stdout
        # Estrai chip name
        chip_match = re.search(r"Chip:\s*(.+)", output)
        chip = chip_match.group(1).strip() if chip_match else "Apple Silicon"
        # Estrai RAM
        ram_match = re.search(r"Memory:\s*(\d+)\s*GB", output)
        ram_gb = float(ram_match.group(1)) if ram_match else 16.0
        # Bandwidth stimata per famiglia chip
        bandwidth = _estimate_apple_bandwidth(chip)
        return {
            "chip": chip,
            "ram_gb": ram_gb,
            "bandwidth_gbps": bandwidth,
        }
    except Exception:
        return None


def _estimate_apple_bandwidth(chip: str) -> float:
    """Stima bandwidth memoria Apple Silicon (GB/s) basandosi sul chip name."""
    chip_lower = chip.lower()
    # Fonti: benchmark pubblici Apple
    if "ultra" in chip_lower:
        return 800.0  # M1/M2/M3 Ultra
    elif "max" in chip_lower:
        return 400.0  # M1/M2/M3/M4 Max
    elif "m4" in chip_lower:
        return 120.0  # M4 base
    elif "m3" in chip_lower:
        return 100.0  # M3 base
    elif "m2" in chip_lower:
        return 100.0  # M2 base
    elif "m1" in chip_lower:
        return 68.0   # M1 base
    return 100.0  # default


# ═══════════════════════════════════════════════════════════════
# Rilevamento: NVIDIA
# ═══════════════════════════════════════════════════════════════

def detect_npu() -> tuple[str, str]:
    """Rileva una NPU (neural processing unit) disponibile.

    Prova `nvidia-smi -i NPU -L`; fail-open → ("none", "") quando la NPU è
    assente o lo strumento non è disponibile. L'NPU non alza il tier live: è
    solo visibilità/affiancamento opzionale.
    """
    try:
        result = subprocess.run(
            ["nvidia-smi", "-i", "NPU", "-L"],
            capture_output=True, text=True, timeout=5,
        )
        if result.returncode == 0 and (result.stdout or "").strip():
            names = [ln.strip() for ln in result.stdout.strip().splitlines()
                     if ln.strip()]
            return ("nvidia", names[0]) if names else ("none", "")
    except Exception:
        pass
    return ("none", "")


# Fallback Linux senza tool proprietari: /sys/class/drm/card*/device.
_SYS_DRM = Path("/sys/class/drm")

_PCI_VENDOR_IDS = {
    "0x10de": ("nvidia", "nvidia_cuda", "NVIDIA GPU"),
    "0x1002": ("amd", "amd_rocm", "AMD/ATI Radeon GPU"),
    "0x8086": ("intel", "intel_gpu", "Intel GPU"),
}


def _read_text_file(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except Exception:
        return ""


def _parse_sysfs_gpu(card_dir: Path) -> Optional[dict]:
    """Legge vendor/device/VRAM di una card DRM Linux (fail-open)."""
    dev = card_dir / "device"
    vendor_id = _read_text_file(dev / "vendor").lower()
    if not vendor_id:
        return None
    meta = _PCI_VENDOR_IDS.get(vendor_id)
    if meta is None:
        return None
    vendor, gpu_type, default_name = meta
    device_id = _read_text_file(dev / "device").lower()
    uevent = {}
    for line in _read_text_file(dev / "uevent").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            uevent[k.strip()] = v.strip()
    driver = uevent.get("DRIVER", "")
    name = _read_text_file(dev / "product_name") or _read_text_file(dev / "label")
    if not name:
        # Se il driver espone un nome prodotto leggibile usalo, altrimenti
        # resta il nome vendor + driver (es. "AMD/ATI Radeon GPU (amdgpu)").
        name = default_name
        if driver:
            name = f"{name} ({driver})"
    vram_gb = 0.0
    raw_vram = _read_text_file(dev / "mem_info_vram_total")
    if raw_vram:
        try:
            vram_gb = int(raw_vram) / (1024 ** 3)
        except (TypeError, ValueError):
            vram_gb = 0.0
    return {
        "vendor": vendor,
        "gpu_type": gpu_type,
        "name": name,
        "vram_gb": vram_gb,
        "vendor_id": vendor_id,
        "device_id": device_id,
        "driver": driver,
        "source": "sysfs",
    }


def _detect_sysfs_gpus(vendor: Optional[str] = None,
                       drm_root: Optional[Path] = None) -> list[dict]:
    """Elenca GPU riconosciute in /sys/class/drm (NVIDIA/AMD-ATI/Intel).

    ``vendor`` filtra per vendor normalizzato ("nvidia"|"amd"|"intel").
    Fail-open: directory assente o file illeggibili → lista vuota.
    """
    root = Path(drm_root) if drm_root is not None else _SYS_DRM
    out: list[dict] = []
    try:
        cards = sorted(
            (p for p in root.glob("card*")
             if re.fullmatch(r"card\d+", p.name) and p.is_dir()),
            key=lambda p: int(p.name[4:]),
        )
    except Exception:
        return out
    for card in cards:
        info = _parse_sysfs_gpu(card)
        if not info:
            continue
        if vendor and info.get("vendor") != vendor:
            continue
        out.append(info)
    return out


def _detect_nvidia() -> Optional[dict]:
    """Rileva GPU NVIDIA (nvidia-smi, fallback sysfs DRM Linux).

    Ritorna dict con name/vram_gb/vendor/source o None se assente.
    """
    try:
        result = subprocess.run(
            ["nvidia-smi",
             "--query-gpu=name,memory.total",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5,
        )
        if result.returncode == 0 and (result.stdout or "").strip():
            # Prendi la prima GPU (multi-GPU non gestito in questa versione)
            first_line = result.stdout.strip().split("\n")[0]
            parts = [p.strip() for p in first_line.split(",")]
            if len(parts) >= 2:
                name = parts[0]
                vram_mb = float(parts[1])
                return {
                    "name": name,
                    "vram_gb": vram_mb / 1024.0,
                    "vendor": "nvidia",
                    "gpu_type": "nvidia_cuda",
                    "source": "nvidia-smi",
                }
    except Exception:
        pass
    # Fallback: GPU NVIDIA visibile via DRM ma nvidia-smi assente/rotto.
    gpus = _detect_sysfs_gpus(vendor="nvidia")
    return gpus[0] if gpus else None


# ═══════════════════════════════════════════════════════════════
# Rilevamento: AMD/ATI (ROCm o sysfs)
# ═══════════════════════════════════════════════════════════════

def _detect_amd() -> Optional[dict]:
    """Rileva GPU AMD/ATI (rocm-smi, fallback sysfs DRM Linux)."""
    try:
        result = subprocess.run(
            ["rocm-smi", "--showproductname", "--showmeminfo", "vram",
             "--format", "json"],
            capture_output=True, text=True, timeout=5,
        )
        if result.returncode == 0 and (result.stdout or "").strip():
            data = json.loads(result.stdout)
            # rocm-smi ritorna dict con chiavi "card0", "card1", ecc.
            for card_key, card_data in data.items():
                if not str(card_key).startswith("card"):
                    continue
                if not isinstance(card_data, dict):
                    continue
                name = (card_data.get("Card series")
                        or card_data.get("Card model") or "AMD GPU")
                vram_bytes = card_data.get("VRAM Total Memory (B)", 0)
                try:
                    vram_bytes = float(vram_bytes or 0)
                except (TypeError, ValueError):
                    vram_bytes = 0.0
                if vram_bytes > 0:
                    return {
                        "name": name,
                        "vram_gb": vram_bytes / (1024 ** 3),
                        "vendor": "amd",
                        "gpu_type": "amd_rocm",
                        "source": "rocm-smi",
                    }
    except Exception:
        pass
    # Fallback Linux: schede AMD/ATI (PCI 0x1002) senza ROCm installato.
    gpus = _detect_sysfs_gpus(vendor="amd")
    return gpus[0] if gpus else None


def _detect_intel_gpu() -> Optional[dict]:
    """Rileva GPU Intel (integrata o Arc) tramite sysfs DRM (0x8086)."""
    gpus = _detect_sysfs_gpus(vendor="intel")
    return gpus[0] if gpus else None


# ═══════════════════════════════════════════════════════════════
# Rilevamento: RAM sistema
# ═══════════════════════════════════════════════════════════════

def _detect_ram_gb() -> float:
    """Rileva RAM totale del sistema in GB.

    Su Apple Silicon legge da system_profiler (fonte autorevole per
    memoria unificata). Su Linux/Windows usa psutil o file di sistema.
    """
    # Su Apple Silicon, system_profiler è la fonte più affidabile
    if platform.system() == "Darwin":
        apple = _detect_apple()
        if apple and "ram_gb" in apple:
            return apple["ram_gb"]
    # Fallback cross-platform: psutil
    try:
        import psutil
        return psutil.virtual_memory().total / (1024 ** 3)
    except ImportError:
        pass
    # Fallback OS-specific
    try:
        if platform.system() == "Linux":
            with open("/proc/meminfo") as f:
                for line in f:
                    if line.startswith("MemTotal:"):
                        return int(line.split()[1]) / (1024 ** 2)  # kB → GB
        elif platform.system() == "Windows":
            result = subprocess.run(
                ["wmic", "ComputerSystem", "get", "TotalPhysicalMemory"],
                capture_output=True, text=True, timeout=5,
            )
            return float(result.stdout.strip().split("\n")[-1]) / (1024 ** 3)
    except Exception:
        pass
    return 8.0  # fallback conservativo


def _detect_cpu_cores() -> int:
    """Numero di core logici CPU."""
    try:
        return os.cpu_count() or 4
    except Exception:
        return 4


# ── CPU: architettura, vendor, modello, core fisici (ARM/Intel/AMD) ──

_PROC_CPUINFO = Path("/proc/cpuinfo")


def _parse_int(value) -> int:
    try:
        return int(str(value).strip().replace(",", "").split()[0])
    except (TypeError, ValueError, IndexError):
        return 0


def _cpu_from_lscpu() -> Optional[dict]:
    """Legge architettura/vendor/modello/core da ``lscpu --json`` (Linux)."""
    try:
        env = dict(os.environ)
        env.setdefault("LC_ALL", "C")
        env.setdefault("LANG", "C")
        result = subprocess.run(
            ["lscpu", "--json"], capture_output=True, text=True,
            timeout=3, env=env,
        )
        if result.returncode != 0 or not (result.stdout or "").strip():
            return None
        data = json.loads(result.stdout)
        rows = data.get("lscpu") if isinstance(data, dict) else data
        fields: dict[str, str] = {}
        if isinstance(rows, list):
            for row in rows:
                if isinstance(row, dict) and row.get("field") is not None:
                    key = str(row["field"]).rstrip(":").strip()
                    fields[key] = str(row.get("data", "")).strip()
        elif isinstance(rows, dict):
            for key, val in rows.items():
                fields[str(key).rstrip(":").strip()] = str(val).strip()
        if not fields:
            return None
        arch = normalize_cpu_arch(
            fields.get("Architecture", "")
            or fields.get("CPU architecture", ""))
        vendor = normalize_cpu_vendor(
            fields.get("Vendor ID", "") or fields.get("CPU implementer", ""))
        model = fields.get("Model name", "") or fields.get("Model", "")
        logical = _parse_int(fields.get("CPU(s)", ""))
        cores_per_socket = _parse_int(fields.get("Core(s) per socket", ""))
        sockets = _parse_int(fields.get("Socket(s)", "")) or 1
        tpc = _parse_int(fields.get("Thread(s) per core", "")) or 1
        physical = cores_per_socket * sockets if cores_per_socket > 0 else 0
        if not (arch or vendor or model):
            return None
        return {
            "arch": arch,
            "vendor": vendor,
            "model": model,
            "physical_cores": physical,
            "logical_cores": logical,
            "threads_per_core": max(1, tpc),
            "source": "lscpu",
        }
    except Exception:
        return None


def _parse_cpuinfo_text(text: str) -> dict:
    """Parser deterministico di /proc/cpuinfo (x86_64 e ARM)."""
    records: list[dict] = []
    current: dict[str, str] = {}
    for line in (text or "").splitlines():
        if not line.strip():
            if current:
                records.append(current)
                current = {}
            continue
        if ":" in line:
            key, val = line.split(":", 1)
            current[key.strip().lower()] = val.strip()
    if current:
        records.append(current)
    if not records:
        return {}
    first = records[0]
    vendor_raw = (first.get("vendor_id") or first.get("cpu implementer")
                  or first.get("vendor") or "")
    vendor = normalize_cpu_vendor(vendor_raw)
    model = (first.get("model name") or first.get("model")
             or first.get("hardware") or first.get("cpu model") or "")
    if not model:
        proc = first.get("processor", "")
        if proc and not proc.strip().isdigit():
            model = proc
    logical = sum(1 for r in records if "processor" in r) or len(records)
    cores_per_socket = _parse_int(first.get("cpu cores"))
    siblings = _parse_int(first.get("siblings"))
    tpc = 1
    if cores_per_socket > 0 and siblings >= cores_per_socket:
        tpc = max(1, siblings // cores_per_socket)
    core_pairs = {
        (r.get("physical id", "0"), r.get("core id"))
        for r in records if r.get("core id") is not None
    }
    sockets = {
        r.get("physical id") for r in records if r.get("physical id") is not None
    }
    if core_pairs:
        physical = len(core_pairs)
    elif cores_per_socket > 0:
        physical = cores_per_socket * max(1, len(sockets))
    elif tpc > 1 and logical:
        physical = max(1, logical // tpc)
    else:
        physical = logical
    return {
        "arch": normalize_cpu_arch(platform.machine() or platform.processor() or ""),
        "vendor": vendor,
        "model": model,
        "physical_cores": physical,
        "logical_cores": logical,
        "threads_per_core": max(1, tpc),
        "source": "proc_cpuinfo",
    }


def _cpu_from_proc_cpuinfo() -> Optional[dict]:
    text = _read_text_file(_PROC_CPUINFO)
    if not text:
        return None
    try:
        info = _parse_cpuinfo_text(text)
        return info or None
    except Exception:
        return None


def _detect_cpu_info() -> dict:
    """Rileva CPU (arch/vendor/model/core) con fallback piattaforma."""
    fallback_logical = _detect_cpu_cores()
    info = {
        "arch": normalize_cpu_arch(platform.machine() or platform.processor() or ""),
        "vendor": "",
        "model": "",
        "physical_cores": 0,
        "logical_cores": fallback_logical,
        "threads_per_core": 1,
        "source": "platform",
    }
    primary: Optional[dict] = None
    secondary: Optional[dict] = None
    if platform.system() == "Linux":
        primary = _cpu_from_lscpu()
        secondary = _cpu_from_proc_cpuinfo()
    chosen = primary or secondary or {}
    other = secondary if primary is not None else primary
    other = other or {}
    for key in ("arch", "vendor", "model"):
        value = chosen.get(key) or other.get(key)
        if value:
            info[key] = value
    for key in ("physical_cores", "logical_cores", "threads_per_core"):
        value = chosen.get(key) or other.get(key)
        if value:
            info[key] = int(value)
    if chosen.get("source"):
        info["source"] = str(chosen["source"])
    # Fallback vendor dal modello quando il sistema non lo espone.
    if not info["vendor"]:
        low = f"{info.get('model', '')} {platform.processor() or ''}".lower()
        if "intel" in low:
            info["vendor"] = "intel"
        elif "amd" in low:
            info["vendor"] = "amd"
        elif "apple" in low:
            info["vendor"] = "apple"
        elif ("arm" in low or "aarch" in low
              or str(info.get("arch", "")).startswith("arm")):
            info["vendor"] = "arm"
    # Modello leggibile dal fallback piattaforma (non macOS, dove il chip
    # viene ricavato da system_profiler).
    if not info["model"] and platform.system() != "Darwin":
        info["model"] = (platform.processor() or "").strip()
    info["physical_cores"] = max(
        1, int(info.get("physical_cores") or 0)
        or (info["logical_cores"] // max(1, int(info.get("threads_per_core") or 1)))
    )
    info["logical_cores"] = max(1, int(info.get("logical_cores") or fallback_logical))
    return info


# ═══════════════════════════════════════════════════════════════
# Stima dimensione modello
# ═══════════════════════════════════════════════════════════════

# Mappa nome modello → dimensione stimata in GB (formato Q4_K_M, il default di Ollama)
# Fonte: dimensioni reali dei modelli Ollama più comuni
_MODEL_SIZE_GB = {
    # Modelli molto piccoli (< 1GB)
    "0.5b": 0.4, "270m": 0.3, "1b": 0.7, "tiny": 0.3,
    # Modelli piccoli (1-2GB)
    "1.3b": 0.8, "1.5b": 1.0, "1.7b": 1.1, "1.8b": 1.2,
    # Modelli medi (2-4GB)
    "2b": 1.5, "3b": 2.0, "4b": 2.6, "3.8b": 2.5,
    # Modelli grandi (4-8GB)
    "7b": 4.5, "6.7b": 4.0, "8b": 5.2, "6b": 3.8,
    # Modelli molto grandi (8-15GB)
    "13b": 8.0, "14b": 9.0, "12b": 7.5,
    # Modelli enormi (>15GB) — non supportati su GPU piccole
    "30b": 20.0, "31b": 21.0, "33b": 22.0, "70b": 40.0,
}


def _estimate_model_size_gb(model_name: str) -> float:
    """Stima la dimensione di un modello Ollama in GB (formato Q4 default).

    Cerca nel nome del modello pattern come '1.5b', '7b', '13b' e ritorna
    la dimensione stimata. Fallback: 2GB (modello medio-piccolo).

    Esempi:
        'qwen2.5:1.5b' → 1.0 GB
        'qwen2.5:7b'   → 4.5 GB
        'llama3:8b'    → 5.2 GB
        'phi3:mini'    → 2.0 GB (fallback)
    """
    if not model_name:
        return 2.0
    name_lower = model_name.lower()
    # Cerca pattern N.Nb o Nb (es. 1.5b, 7b, 13b, 270m)
    import re
    match = re.search(r'(\d+(?:\.\d+)?)(b|m)\b', name_lower)
    if match:
        size_str = match.group(1) + match.group(2)
        if size_str in _MODEL_SIZE_GB:
            return _MODEL_SIZE_GB[size_str]
        # Se non è nella mappa, stima: 1B ≈ 0.65GB in Q4
        try:
            num = float(match.group(1))
            unit = match.group(2)
            if unit == "b":
                return num * 0.65  # stima Q4
            else:  # 'm'
                return num * 0.001  # 270m ≈ 0.27GB
        except ValueError:
            pass
    return 2.0  # fallback conservativo


# Peso di default per attore quando actors.json non lo specifica
_ACTOR_DEFAULT_WEIGHTS = {"llm": "medium", "decision_model": "light",
                          "timestral": "light"}


def _resolved_actor_models() -> list[tuple[str, str, bool]]:
    """Risolve (attore, modello, force_cpu) per i 3 attori del sistema.

    Il software usa 3 LLM con ruoli diversi:
      - llm:            il "pesante" che scrive il codice
      - decision_model: decide l'ordine/strategia per codice migliore
      - timestral:      gatekeeper TERMICO — ferma o rallenta gli altri
                        (SEMPRE light e SEMPRE su CPU, force_cpu)
    Il modello esplicito di actors.json vince; altrimenti default per
    peso (H3). Il Timestral è force_cpu per design (H4).
    """
    from CORE.constants import ACTOR_FORCE_CPU, weight_default_model
    try:
        import json
        actors_file = _BASE / "CONFIG" / "actors.json"
        data = {}
        if actors_file.exists():
            with open(actors_file, "r", encoding="utf-8") as f:
                data = json.load(f)
    except Exception:
        data = {}

    out = []
    for actor in ("llm", "decision_model", "timestral"):
        a = data.get(actor, {}) if isinstance(data, dict) else {}
        weight = a.get("weight") or _ACTOR_DEFAULT_WEIGHTS[actor]
        if actor == "timestral":
            weight = "light"           # H4: mai altro peso
        model = a.get("model") or weight_default_model(actor, weight)
        out.append((actor, model, actor in ACTOR_FORCE_CPU))
    return out


def _get_configured_models() -> list[str]:
    """Nomi dei modelli dei 3 attori risolti (LLM + Decision + Timestral)."""
    return [m for (_, m, _) in _resolved_actor_models()]


def _largest_configured_model_gb() -> float:
    """Ritorna la dimensione del modello più grande configurato in actors.json.

    Usato per decidere se la GPU ha abbastanza VRAM. Se actors.json non
    è leggibile, ritorna 2.0GB (assunzione conservativa modello medio).
    """
    models = _get_configured_models()
    if not models:
        return 2.0
    sizes = [_estimate_model_size_gb(m) for m in models]
    return max(sizes) if sizes else 2.0


# ═══════════════════════════════════════════════════════════════
# Selettore strategia
# ═══════════════════════════════════════════════════════════════

# Overhead di sicurezza per VRAM (Ollama ha bisogno di ~1GB per KV cache + compute)
_VRAM_OVERHEAD_GB = 1.0
# Margine extra sulla VRAM utile: le KV cache crescono col contesto e i
# buffer compute variano; senza margine un piano "esatto" finisce in OOM.
_VRAM_HEADROOM_FACTOR = 0.85
# RAM riservata a OS + GUI + orchestratore quando si calcola quanto resta
# ai modelli su CPU (conservativo: chi svuota la RAM va in swap).
_RAM_OS_OVERHEAD_GB = 2.5
# Overhead runtime di un modello caricato su CPU (~20% sopra il peso file)
_RAM_RUNTIME_FACTOR = 1.2
# Ogni modello su GPU usa comunque un po' di RAM di sistema (buffer/copy)
_RAM_RESERVED_PER_GPU_MODEL_GB = 0.3


def compute_capacity(profile: "HardwareProfile") -> "HardwareProfile":
    """Ricalcola models_in_ram e il piano GPU/CPU dai MODELLI REALI.

    La tabella STRATEGIES dà valori fissi conservativi per fascia (es.
    nvidia_light = 1 modello); qui si affina col calcolo vero: si stima
    la dimensione di ogni attore configurato in actors.json e si riempiono
    VRAM e RAM finché c'è spazio, con margini di sicurezza.

    Così il multi-modello NON è più vietato per firma: se cambi hardware
    (più VRAM/RAM) o scegli modelli più piccoli nel pannello Attori,
    basta rieseguire il rilevamento e la capacità si aggiorna.
    """
    actors = _resolved_actor_models()
    # (attore, size, force_cpu); Timestral per design NON va mai su GPU:
    # è il gatekeeper termico, deve girare su CPU anche a VRAM vuota.
    entries = [(a, _estimate_model_size_gb(m), fc) for (a, m, fc) in actors]
    if not entries:
        entries = [("(fallback)", profile.model_size_gb or 2.0, False)]
    # GPU-first per i NON-force-cpu, dal più grande al più piccolo
    entries.sort(key=lambda e: (e[2], -e[1]))

    vram_overhead = max(0.0, _profile_float(
        profile, "vram_margin_gb", _VRAM_OVERHEAD_GB))
    vram_headroom = min(1.0, max(0.1, _profile_float(
        profile, "vram_headroom_factor", _VRAM_HEADROOM_FACTOR)))
    ram_margin = max(0.0, _profile_float(
        profile, "ram_margin_gb", _RAM_OS_OVERHEAD_GB))
    ram_factor = max(1.0, _profile_float(
        profile, "ram_runtime_factor", _RAM_RUNTIME_FACTOR))

    vram_usable = max(0.0, profile.vram_total_gb - vram_overhead) * vram_headroom
    ram_budget = max(0.0, profile.ram_total_gb - ram_margin)
    ram_used = 0.0

    gpu: list = []
    cpu: list = []
    overflow: list = []
    force_cpu_actor: str = ""
    for actor, size, force_cpu in entries:
        on_gpu = (not force_cpu and profile.vram_total_gb > 0
                  and (sum(gpu) + size) <= vram_usable)
        if on_gpu:
            gpu.append(size)
            ram_used += _RAM_RESERVED_PER_GPU_MODEL_GB
        elif (ram_budget - ram_used) >= size * ram_factor:
            cpu.append(size)
            ram_used += size * ram_factor
            if force_cpu:
                force_cpu_actor = actor
        else:
            overflow.append(size)

    profile.capacity_gpu_models = len(gpu)
    profile.capacity_cpu_models = len(cpu)
    # models_in_ram = quanti attori possono restare RESIDENTI insieme.
    # Non scende mai sotto 1 (almeno il Worker deve girare).
    profile.models_in_ram = max(1, len(gpu) + len(cpu))
    parts = []
    if gpu:
        parts.append(f"{len(gpu)} su GPU")
    if cpu:
        parts.append(f"{len(cpu)} su CPU")
    if overflow:
        parts.append(f"{len(overflow)} NON residente (memoria insufficiente)")
    profile.capacity_note = " + ".join(parts) if parts else "—"
    if force_cpu_actor and cpu:
        profile.capacity_note += f" ({force_cpu_actor} sempre su CPU)"
    if overflow:
        profile.detection_warnings.append(
            f"capacità: {len(overflow)} modello/i non entrano in memoria — "
            "usa modelli più piccoli o aumenta keep_alive a 0")
    return profile


def _select_strategy(gpu_type: str, ram_gb: float, vram_gb: float,
                     unified: bool, model_gb: float = None,
                     vram_overhead_gb: Optional[float] = None) -> str:
    """Seleziona la strategia ottimale in base all'hardware + modello configurato.

    Args:
        gpu_type: tipo GPU ("apple_metal"|"nvidia_cuda"|"amd_rocm"|"intel_gpu"|"none")
        ram_gb: RAM totale sistema in GB
        vram_gb: VRAM GPU in GB (per unified, = ram_gb)
        unified: True per memoria unificata Apple Silicon
        model_gb: dimensione del modello più grande configurato in GB.
                  Se None, legge da CONFIG/actors.json (fallback 2.0GB).
        vram_overhead_gb: margine VRAM dal profilo; None → costante storica.
    """
    if model_gb is None:
        model_gb = _largest_configured_model_gb()

    # VRAM utile = VRAM totale - overhead (KV cache, compute buffers)
    overhead = (_VRAM_OVERHEAD_GB if vram_overhead_gb is None
                else max(0.0, float(vram_overhead_gb)))
    vram_available = vram_gb - overhead

    if gpu_type == "apple_metal":
        # Apple Silicon: memoria unificata, decide in base alla RAM totale
        if ram_gb >= 32:
            return "unified_parallel"
        elif ram_gb >= 16:
            return "unified_light"
        else:
            return "cpu_only"  # Mac con poca RAM (8GB), resta conservativo
    elif gpu_type == "nvidia_cuda":
        # Gerarchia: dual (≥20GB) → cpu_split (8-20GB) → light (4-8GB + modello piccolo)
        if vram_gb >= 20:
            return "nvidia_dual"
        elif vram_gb >= 8:
            return "nvidia_cpu_split"
        elif vram_gb >= 4 and model_gb <= vram_available:
            # GPU piccola (4-8GB) MA il modello configurato entra in VRAM
            # → usa GPU per inference (es. GTX 1050 4GB + qwen2.5:1.5b 1GB)
            return "nvidia_light"
        else:
            return "cpu_only"  # modello troppo grande per la VRAM disponibile
    elif gpu_type == "amd_rocm":
        if vram_gb >= 16:
            return "amd_dual"
        elif vram_gb >= 4 and model_gb <= vram_available:
            return "amd_light"
        elif vram_gb >= 8:
            return "nvidia_cpu_split"  # riusa la strategia split
        else:
            return "cpu_only"
    else:
        return "cpu_only"


# ═══════════════════════════════════════════════════════════════
# Funzione principale: detect()
# ═══════════════════════════════════════════════════════════════

def detect() -> HardwareProfile:
    """Rileva l'hardware e ritorna un HardwareProfile con suggerimenti.

    Questa funzione viene chiamata al boot di byte-swarmy. Non fallisce
    mai: se qualcosa va storto, ritorna un profile cpu_only conservativo.
    """
    profile = HardwareProfile()
    profile.platform = platform.system().lower()

    try:
        # Rileva RAM e CPU (sempre disponibili). Oltre ai core logici
        # storici (cpu_cores) salviamo arch/vendor/modello e core fisici:
        # servono per num_thread (ARM/Intel/AMD, senza SMT).
        profile.ram_total_gb = _detect_ram_gb()
        cpu_info = _detect_cpu_info()
        profile.cpu_cores = int(cpu_info.get("logical_cores")
                                or _detect_cpu_cores())
        profile.cpu_physical_cores = int(cpu_info.get("physical_cores") or 0)
        profile.cpu_threads_per_core = int(
            cpu_info.get("threads_per_core") or 1)
        profile.cpu_arch = str(cpu_info.get("arch") or "")
        profile.cpu_vendor = str(cpu_info.get("vendor") or "")
        profile.cpu_model = str(cpu_info.get("model") or "")
        profile.raw_data["ram_gb"] = profile.ram_total_gb
        profile.raw_data["cpu_cores"] = profile.cpu_cores
        profile.raw_data["cpu"] = cpu_info

        # Prova Apple Silicon primo (priorità su Mac)
        apple = _detect_apple()
        secondary_gpus: list[dict] = []
        if apple:
            profile.gpu_type = "apple_metal"
            profile.gpu_name = apple["chip"]
            profile.gpu_vendor = "apple"
            profile.gpu_source = "system_profiler"
            profile.memory_unified = True
            profile.vram_total_gb = apple["ram_gb"]  # unificata
            profile.bandwidth_gbps = apple["bandwidth_gbps"]
            profile.raw_data["apple"] = apple
            # Su macOS non c'è /proc/cpuinfo: vendor/modello CPU vengono
            # dal chip Apple rilevato da system_profiler.
            profile.cpu_vendor = "apple"
            if not profile.cpu_model:
                profile.cpu_model = str(apple.get("chip") or "Apple Silicon")
            profile.raw_data.setdefault("cpu", {})["vendor"] = profile.cpu_vendor
            profile.raw_data["cpu"]["model"] = profile.cpu_model
        else:
            # Prova NVIDIA (nvidia-smi, fallback sysfs DRM Linux)
            nvidia = _detect_nvidia()
            amd = _detect_amd() if not nvidia else None
            intel = _detect_intel_gpu()
            if nvidia:
                profile.gpu_type = "nvidia_cuda"
                profile.gpu_name = nvidia["name"]
                profile.gpu_vendor = "nvidia"
                profile.gpu_source = str(nvidia.get("source") or "nvidia-smi")
                profile.memory_unified = False
                profile.vram_total_gb = float(nvidia.get("vram_gb") or 0.0)
                profile.bandwidth_gbps = 20.0  # PCIe ~16GB/s, stima conservativa
                profile.raw_data["nvidia"] = nvidia
                secondary_gpus.extend(g for g in (amd, intel) if g)
            elif amd:
                profile.gpu_type = "amd_rocm"
                profile.gpu_name = amd["name"]
                profile.gpu_vendor = "amd"
                profile.gpu_source = str(amd.get("source") or "rocm-smi")
                profile.memory_unified = False
                profile.vram_total_gb = float(amd.get("vram_gb") or 0.0)
                profile.bandwidth_gbps = 20.0
                profile.raw_data["amd"] = amd
                secondary_gpus.extend(g for g in (intel,) if g)
            elif intel:
                # Intel iGPU/Arc: visibile nel profilo, ma strategia
                # conservativa CPU (nessun offload GPU garantito).
                profile.gpu_type = "intel_gpu"
                profile.gpu_name = intel["name"]
                profile.gpu_vendor = "intel"
                profile.gpu_source = str(intel.get("source") or "sysfs")
                profile.memory_unified = False
                profile.vram_total_gb = float(intel.get("vram_gb") or 0.0)
                profile.bandwidth_gbps = 0.0
                profile.raw_data["intel_gpu"] = intel
            else:
                # Solo CPU
                profile.gpu_type = "none"
                profile.gpu_name = f"CPU ({profile.cpu_cores} cores)"
                profile.gpu_vendor = "none"
                profile.gpu_source = ""
                profile.memory_unified = False
                profile.vram_total_gb = 0.0
                profile.bandwidth_gbps = 0.0
            if secondary_gpus:
                # Es. Intel iGPU secondaria su Linux con NVIDIA primaria:
                # la registriamo senza sovrascrivere la GPU principale.
                profile.raw_data["secondary_gpus"] = secondary_gpus
                for gpu in secondary_gpus:
                    vendor = str(gpu.get("vendor") or "")
                    if vendor == "intel":
                        profile.raw_data["intel_gpu"] = gpu
                    elif vendor == "amd":
                        profile.raw_data["amd"] = gpu
                    elif vendor == "nvidia":
                        profile.raw_data["nvidia"] = gpu

        if (profile.gpu_type in ("nvidia_cuda", "amd_rocm")
                and profile.vram_total_gb <= 0):
            profile.detection_warnings.append(
                "VRAM GPU non rilevata (sysfs senza memoria dedicata): "
                "strategia conservativa CPU")

        # NPU (UX pending): rilevata best-effort, fail-open verso "none".
        profile.npu_type, profile.npu_name = detect_npu()
        profile.raw_data["npu"] = {"type": profile.npu_type, "name": profile.npu_name}

        # Margini memoria derivati dal profilo (piattaforma/unified).
        margins = derive_memory_margins(profile)
        profile.ram_margin_gb = margins["ram_margin_gb"]
        profile.ram_runtime_factor = margins["ram_runtime_factor"]
        profile.vram_margin_gb = margins["vram_margin_gb"]
        profile.vram_headroom_factor = margins["vram_headroom_factor"]

        # Seleziona strategia (usa il margine VRAM del profilo)
        profile.strategy = _select_strategy(
            profile.gpu_type, profile.ram_total_gb,
            profile.vram_total_gb, profile.memory_unified,
            vram_overhead_gb=profile.vram_margin_gb,
        )
        strat = STRATEGIES.get(profile.strategy, STRATEGIES["cpu_only"])
        profile.worker_count = strat["worker_count"]
        profile.keep_alive_sec = strat["keep_alive_sec"]
        profile.models_in_ram = strat["models_in_ram"]
        profile.description = strat["description"]

        # Parametri LLM derivati dal profilo hardware concreto.
        profile.num_thread = recommended_num_threads(profile)
        profile.placement = placement_for_strategy(profile.strategy)
        profile.num_gpu = num_gpu_for_strategy(profile.strategy)

        # Popola info sul modello configurato (per GUI e debug)
        profile.model_size_gb = _largest_configured_model_gb()
        vram_available = max(0.0, profile.vram_total_gb - profile.vram_margin_gb)
        profile.model_fits_vram = (
            profile.vram_total_gb > 0 and profile.model_size_gb <= vram_available
        )

        # Tier hardware (H1) e budget (H3): calcolati SEMPRE, anche se la
        # strategia è conservativa. La RAM da sola non alza il live.
        profile.apply_tier()

        # Capacità REALE: quanti attori stanno residenti e dove (GPU/CPU),
        # calcolata dai modelli in actors.json — non dalla tabella fissa.
        compute_capacity(profile)

    except Exception as e:
        # Fail-safe: cpu_only conservativo
        profile.detection_ok = False
        profile.detection_warnings.append(f"Rilevamento fallito: {e}")
        profile.strategy = "cpu_only"
        strat = STRATEGIES["cpu_only"]
        profile.worker_count = strat["worker_count"]
        profile.keep_alive_sec = strat["keep_alive_sec"]
        profile.models_in_ram = strat["models_in_ram"]
        profile.description = strat["description"]
        profile.capacity_gpu_models = 0
        profile.capacity_cpu_models = 1
        profile.capacity_note = "1 su CPU (rilevamento fallito, piano conservativo)"
        profile.num_thread = recommended_num_threads(profile)
        profile.placement = "cpu"
        profile.num_gpu = 0
        margins = derive_memory_margins(profile)
        profile.ram_margin_gb = margins["ram_margin_gb"]
        profile.ram_runtime_factor = margins["ram_runtime_factor"]
        profile.vram_margin_gb = margins["vram_margin_gb"]
        profile.vram_headroom_factor = margins["vram_headroom_factor"]
        profile.apply_tier()

    return profile


# ═══════════════════════════════════════════════════════════════
# API pubblica: get_profile() con cache
# ═══════════════════════════════════════════════════════════════

_cached_profile: Optional[HardwareProfile] = None


def get_profile(force_refresh: bool = False) -> HardwareProfile:
    """Ritorna il profilo hardware cached (lo rileva al primo uso).

    Args:
        force_refresh: se True, rilancia il rilevamento anche se già cached
    """
    global _cached_profile
    if _cached_profile is None or force_refresh:
        _cached_profile = detect()
    return _cached_profile


def get_keep_alive_override(config: dict = None) -> int:
    """Ritorna keep_alive ottimale dall'hardware profile o dal config.

    L'utente può forzare un valore in CONFIG/config.toml [hardware].keep_alive_sec.
    Se non specificato (o "auto"), usa il suggerimento dell'hardware detector.
    """
    if config is None:
        return get_profile().keep_alive_sec
    hw_cfg = config.get("hardware", {})
    if hw_cfg.get("keep_alive_sec", "auto") == "auto":
        return get_profile().keep_alive_sec
    try:
        return int(hw_cfg.get("keep_alive_sec", 0))
    except (TypeError, ValueError):
        return get_profile().keep_alive_sec


def get_worker_count_override(config: dict = None) -> int:
    """Ritorna worker_count ottimale dall'hardware profile o dal config."""
    if config is None:
        return get_profile().worker_count
    hw_cfg = config.get("hardware", {})
    if hw_cfg.get("worker_count", "auto") == "auto":
        return get_profile().worker_count
    try:
        return max(1, int(hw_cfg.get("worker_count", 1)))
    except (TypeError, ValueError):
        return get_profile().worker_count


# ═══════════════════════════════════════════════════════════════
# CLI per test rapido
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    logging.basicConfig(stream=_OUT, format="%(message)s", level=logging.INFO)
    import argparse
    parser = argparse.ArgumentParser(description="Hardware detector per BYTE-SWARMY")
    parser.add_argument("--json", action="store_true", help="Output JSON")
    parser.add_argument("--verbose", action="store_true", help="Mostra dati grezzi")
    args = parser.parse_args()

    profile = detect()
    if args.json:
        log.info(json.dumps(profile.to_dict(), indent=2, default=str))
    else:
        log.info("=" * 60)
        log.info("  HARDWARE DETECTION — BYTE-SWARMY")
        log.info("=" * 60)
        log.info("")
        log.info(f"  Platform:         {profile.platform}")
        log.info(f"  GPU type:         {profile.gpu_type}")
        log.info(f"  GPU name:         {profile.gpu_name}")
        log.info(f"  Memory unified:   {profile.memory_unified}")
        log.info(f"  RAM total:        {profile.ram_total_gb:.1f} GB")
        log.info(f"  VRAM total:       {profile.vram_total_gb:.1f} GB")
        log.info(f"  Bandwidth:        {profile.bandwidth_gbps:.0f} GB/s")
        log.info(f"  CPU cores:        {profile.cpu_cores} logici / "
                 f"{profile.cpu_physical_cores} fisici "
                 f"(SMT {profile.cpu_threads_per_core}x)")
        log.info(f"  CPU model:        {profile.cpu_vendor} "
                 f"{profile.cpu_arch} — {profile.cpu_model or 'n/d'}")
        log.info("")
        log.info("  ─── Strategia suggerita ───")
        log.info(f"  Strategy:         {profile.strategy}")
        log.info(f"  Worker count:     {profile.worker_count}")
        log.info(f"  Keep alive:       {profile.keep_alive_sec}s")
        log.info(f"  Models in RAM:    {profile.models_in_ram}")
        log.info(f"  num_thread:       {profile.num_thread}")
        log.info(f"  placement/num_gpu:{profile.placement} / {profile.num_gpu}")
        log.info(f"  Margini:          RAM -{profile.ram_margin_gb:.1f}GB x"
                 f"{profile.ram_runtime_factor:.1f}, VRAM -"
                 f"{profile.vram_margin_gb:.1f}GB x"
                 f"{profile.vram_headroom_factor:.2f}")
        log.info(f"  Model size:       {profile.model_size_gb:.1f} GB")
        log.error(f"  Model fits VRAM:  {'✓ sì' if profile.model_fits_vram else '✗ no'}")
        log.info(f"  Description:      {profile.description}")
        log.info("")
        if not profile.detection_ok:
            log.warning("  ⚠️ Detection warnings:")
            for w in profile.detection_warnings:
                log.info(f"    - {w}")
            log.info("")
        if args.verbose:
            log.info("  ─── Raw data ───")
            log.info(json.dumps(profile.raw_data, indent=2, default=str))
        log.info(f"  Summary: {profile.summary}")
        log.info("")
