"""context_budget.py — Orchestrazione del contesto rispetto all'hardware.

Risponde in modo deterministico a: "questo LLM riesce a gestire
``num_ctx = X`` sulla macchina attuale?".

Stima:
  - peso del modello (metadati Ollama, override o nome);
  - KV cache dai parametri architetturali (layer, KV heads, head_dim);
  - memoria richiesta su RAM/VRAM contro il profilo hardware rilevato.

L'orchestratore usa :func:`apply_context_fit` all'avvio per ridurre solo i
``num_ctx`` configurati che non entrano nella macchina (fail-open, mai
alzare il contesto in automatico). Nessun LLM viene chiamato da questo
modulo; le query a Ollama sono best-effort e con timeout breve.
"""
from __future__ import annotations

import argparse
import json
import re
import urllib.request
from pathlib import Path
from typing import Any, Optional

from CORE.constants import OLLAMA_HOST

GIB = 1024 ** 3
MIB = 1024 ** 2

# Stessi margini conservativi di hardware_detector.
OS_RAM_OVERHEAD_GB = 2.5
CPU_RUNTIME_FACTOR = 1.2
VRAM_OVERHEAD_GB = 1.0
VRAM_HEADROOM_FACTOR = 0.85

MIN_ADAPT_CTX = 512
CTX_ROUND = 1024
DEFAULT_WEIGHTS_GB = 2.0

_PARAM_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(bn|b|m)(?![a-z0-9_])")


def _profile_value(profile: Any, key: str, default=None):
    if isinstance(profile, dict):
        return profile.get(key, default)
    return getattr(profile, key, default)


def _profile_margin(profile: Any, key: str, default: float) -> float:
    """Legge un margine memoria dal profilo; fallback al default storico."""
    value = _profile_value(profile, key, None)
    if value is None:
        return float(default)
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def _as_number(value) -> Optional[float]:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, (list, tuple)) and value:
        nums = [_as_number(v) for v in value]
        nums = [n for n in nums if n is not None]
        if nums:
            # Conservativo: il layer con più KV heads pesa di più.
            return max(nums)
    return None


def _normalize_arch(arch: Optional[dict]) -> Optional[dict]:
    """Normalizza un dict architettura in {layers, kv_heads, key, value}."""
    if not isinstance(arch, dict):
        return None
    layers = _as_number(arch.get("layers", arch.get("block_count")))
    kv_heads = _as_number(
        arch.get("kv_heads", arch.get("head_count_kv",
                                     arch.get("attention_kv_heads"))))
    key_len = _as_number(arch.get("key_length", arch.get("head_dim")))
    val_len = _as_number(arch.get("value_length", key_len))
    if key_len is None and val_len is not None:
        key_len = val_len
    if val_len is None:
        val_len = key_len
    if not (layers and kv_heads and key_len):
        return None
    return {
        "layers": int(layers),
        "kv_heads": int(kv_heads),
        "key_length": int(key_len),
        "value_length": int(val_len),
        "head_dim": int(key_len),
    }


def parse_model_info(model_info: dict) -> dict:
    """Estrae architettura e contesto nativo da Ollama ``model_info``."""
    if not isinstance(model_info, dict):
        return {}

    def find(suffixes) -> Optional[float]:
        for suffix in suffixes:
            for key, value in model_info.items():
                if str(key).endswith(suffix):
                    num = _as_number(value)
                    if num is not None:
                        return num
        return None

    layers = find((".block_count",))
    kv_heads = find((".attention.head_count_kv",))
    key_len = find((".attention.key_length",))
    val_len = find((".attention.value_length",))
    head_count = find((".attention.head_count",))
    emb_len = find((".embedding_length",))
    if key_len is None and head_count and emb_len and head_count > 0:
        key_len = emb_len / head_count
    if val_len is None:
        val_len = key_len
    if key_len is None and val_len is not None:
        key_len = val_len

    arch = _normalize_arch({
        "layers": layers,
        "kv_heads": kv_heads,
        "key_length": key_len,
        "value_length": val_len,
    })
    out: dict = {}
    if arch:
        out["arch"] = arch
    ctx_len = find((".context_length",))
    if ctx_len and ctx_len > 0:
        out["model_max_ctx"] = int(ctx_len)
    return out


def _arch_from_table(model_name: str) -> tuple[dict, str]:
    """Architettura dal registro condiviso INTENT.metrics.

    Ritorna (arch, source) dove source è ``table`` o ``default``.
    """
    try:
        from INTENT.metrics import get_model_arch, MODEL_ARCHITECTURES
        name_lower = str(model_name or "").lower()
        known = str(model_name or "") in MODEL_ARCHITECTURES or any(
            k in name_lower or name_lower.startswith(k)
            for k in MODEL_ARCHITECTURES)
        raw = get_model_arch(model_name)
        arch = _normalize_arch(raw)
        if arch:
            return arch, ("table" if known else "heuristic")
    except Exception:
        pass
    return ({"layers": 32, "kv_heads": 8, "key_length": 128,
             "value_length": 128, "head_dim": 128}, "default")


def _weights_from_name(model_name: str) -> tuple[float, str]:
    """Stima conservativa del peso del modello dal nome (Q4)."""
    try:
        from CORE.hardware_detector import _MODEL_SIZE_GB
        table = _MODEL_SIZE_GB
    except Exception:
        table = {}
    match = _PARAM_RE.search(str(model_name or "").lower())
    if not match:
        return DEFAULT_WEIGHTS_GB, "default"
    value = float(match.group(1))
    unit = "b" if match.group(2) == "bn" else match.group(2)
    key = f"{match.group(1)}{unit}"
    if key in table:
        return float(table[key]), f"name:{key}"
    if unit == "b":
        return round(value * 0.65, 2), f"name:{key}"
    return round(value * 0.001, 3), f"name:{key}"


def weights_gb_for_model(model_name: str,
                         metadata: Optional[dict] = None,
                         override_gb: Optional[float] = None
                         ) -> tuple[float, str]:
    """(peso GB, sorgente) da override, metadati Ollama o nome."""
    if override_gb is not None and float(override_gb) > 0:
        return float(override_gb), "override"
    meta = metadata if isinstance(metadata, dict) else {}
    for key in ("weights_gb", "model_size_gb"):
        try:
            value = meta.get(key)
            if value is not None and float(value) > 0:
                return float(value), "metadata"
        except (TypeError, ValueError):
            pass
    for key in ("size_bytes", "size"):
        try:
            value = meta.get(key)
            if value is not None and float(value) > 0:
                return float(value) / GIB, "ollama:size"
        except (TypeError, ValueError):
            pass
    details = meta.get("details")
    if isinstance(details, dict) and details.get("parameter_size"):
        gb, src = _weights_from_name(str(details["parameter_size"]))
        if src != "default":
            return gb, f"parameter_size:{details['parameter_size']}"
    return _weights_from_name(model_name)


def _resolve_arch(model_name: str, metadata: Optional[dict] = None,
                  override: Optional[dict] = None) -> tuple[dict, str]:
    arch = _normalize_arch(override)
    if arch:
        return arch, "override"
    meta = metadata if isinstance(metadata, dict) else {}
    arch = _normalize_arch(meta.get("arch"))
    if arch:
        return arch, "metadata"
    parsed = parse_model_info(meta.get("model_info") or meta)
    if parsed.get("arch"):
        return parsed["arch"], "ollama:model_info"
    return _arch_from_table(model_name)


def _kv_bytes_per_token(arch: dict) -> int:
    return int(arch["layers"]) * int(arch["kv_heads"]) * (
        int(arch["key_length"]) + int(arch["value_length"])) * 2


def kv_cache_mb(num_ctx: int, arch: Optional[dict],
                model_name: str = "") -> float:
    """KV cache stimata in MiB (fp16) per ``num_ctx`` token."""
    if int(num_ctx or 0) <= 0:
        return 0.0
    resolved = _normalize_arch(arch)
    if not resolved:
        resolved, _ = _arch_from_table(model_name)
    return round(_kv_bytes_per_token(resolved) * int(num_ctx) / MIB, 1)


def _round_ctx(tokens: int) -> int:
    if tokens <= 0:
        return 0
    tokens = int(tokens)
    if tokens < CTX_ROUND:
        return tokens
    return (tokens // CTX_ROUND) * CTX_ROUND




def _plan_context_capacity(*, profile, resolved_arch, ctx, w_gb, native_max):
    ram_total = float(_profile_value(profile, "ram_total_gb", 0.0) or 0.0)
    vram_total = float(_profile_value(profile, "vram_total_gb", 0.0) or 0.0)
    unified = bool(_profile_value(profile, "memory_unified", False))
    ram_margin = max(0.0, _profile_margin(profile, "ram_margin_gb", OS_RAM_OVERHEAD_GB))
    ram_runtime_factor = max(1.0, _profile_margin(profile, "ram_runtime_factor", CPU_RUNTIME_FACTOR))
    vram_margin = max(0.0, _profile_margin(profile, "vram_margin_gb", VRAM_OVERHEAD_GB))
    vram_headroom_factor = min(1.0, max(0.1, _profile_margin(profile, "vram_headroom_factor", VRAM_HEADROOM_FACTOR)))
    ram_avail = max(0.0, ram_total - ram_margin)

    bytes_per_token = _kv_bytes_per_token(resolved_arch)
    per_token_gb = bytes_per_token / GIB if bytes_per_token > 0 else 0.0
    kv_gb = per_token_gb * ctx
    kv_mb = round(kv_gb * 1024, 1)

    ram_req = w_gb * ram_runtime_factor + kv_gb
    vram_req = w_gb + kv_gb

    if unified:
        vram_avail = 0.0
        unified_req = w_gb + kv_gb
        fits_mem = unified_req <= ram_avail
        placement = "unified" if fits_mem else "none"
        headroom = ram_avail - unified_req
        ram_room = ram_avail - w_gb
        max_tokens_mem = int(ram_room / per_token_gb) if (per_token_gb > 0 and ram_room > 0) else 0
        vram_headroom = None
    else:
        vram_avail = (
            max(0.0, (vram_total - vram_margin) * vram_headroom_factor)
            if vram_total > 0 else 0.0)
        gpu_ok = vram_avail > 0 and vram_req <= vram_avail
        cpu_ok = ram_req <= ram_avail
        gpu_room = vram_avail - w_gb
        cpu_room = ram_avail - w_gb * ram_runtime_factor
        gpu_tokens = int(gpu_room / per_token_gb) if (per_token_gb > 0 and gpu_room > 0) else 0
        cpu_tokens = int(cpu_room / per_token_gb) if (per_token_gb > 0 and cpu_room > 0) else 0
        max_tokens_mem = max(gpu_tokens, cpu_tokens)
        if gpu_ok:
            placement = "gpu"
            fits_mem = True
            headroom = vram_avail - vram_req
        elif cpu_ok:
            placement = "cpu"
            fits_mem = True
            headroom = ram_avail - ram_req
        else:
            placement = "none"
            fits_mem = False
            headroom = max(vram_avail - vram_req, ram_avail - ram_req)
        vram_headroom = vram_avail - vram_req

    if native_max and native_max > 0:
        max_tokens_mem = min(max_tokens_mem, native_max)
    max_feasible = _round_ctx(max_tokens_mem)
    native_ok = not (native_max and native_max > 0 and ctx > native_max)
    fits = bool(fits_mem and native_ok)
    return {
        "ram_avail": ram_avail,
        "vram_avail": vram_avail,
        "kv_gb": kv_gb,
        "kv_mb": kv_mb,
        "ram_req": ram_req,
        "vram_req": vram_req,
        "placement": placement,
        "fits_mem": fits_mem,
        "headroom": headroom,
        "vram_headroom": vram_headroom,
        "max_feasible": max_feasible,
        "native_ok": native_ok,
        "fits": fits,
        "unified": unified,
        "max_tokens_mem": max_tokens_mem,
        "per_token_gb": per_token_gb,
    }
def _recommend_context(*, fits, placement, ctx, vram_req, vram_avail, ram_req, ram_avail,
                       w_gb, kv_gb, unified, fits_mem, native_ok, native_max, max_tokens_mem):
    if fits:
        recommended = ctx
        if placement == "gpu":
            reason = f"entra in VRAM ({vram_req:.2f}/{vram_avail:.2f} GB)"
        elif placement == "cpu":
            reason = f"GPU insufficiente; entra in RAM ({ram_req:.2f}/{ram_avail:.2f} GB)"
        else:
            reason = f"entra in memoria unificata ({w_gb + kv_gb:.2f}/{ram_avail:.2f} GB)"
        return recommended, reason

    reasons = []
    if not fits_mem:
        reasons.append(
            f"memoria insufficiente: pesi {w_gb:.2f} GB + KV "
            f"{kv_gb:.2f} GB = RAM {ram_req:.2f}/{ram_avail:.2f} GB"
            + (f", VRAM {vram_req:.2f}/{vram_avail:.2f} GB" if not unified else ""))
    if not native_ok:
        reasons.append(f"num_ctx {ctx} supera il contesto nativo ({native_max})")
    reason = "; ".join(reasons)
    cap = max_tokens_mem
    if native_max and native_max > 0:
        cap = min(cap, native_max)
    if cap >= MIN_ADAPT_CTX:
        recommended = min(ctx, _round_ctx(cap))
        if recommended < MIN_ADAPT_CTX:
            recommended = MIN_ADAPT_CTX
    else:
        # Nemmeno il contesto minimo entra (pesi troppo grandi):
        # ridurre num_ctx non risolve, si lascia il valore configurato.
        recommended = ctx
    return recommended, reason
def evaluate_context_fit(model_name: str, num_ctx: int, *,
                         profile: Any = None,
                         metadata: Optional[dict] = None,
                         weights_gb: Optional[float] = None,
                         arch: Optional[dict] = None,
                         model_max_ctx: Optional[int] = None) -> dict:
    """Valuta se ``model_name`` gestisce ``num_ctx`` sull'hardware dato.

    ``profile`` può essere un HardwareProfile, un dict o None (rilevamento
    reale cached). ``metadata`` può contenere ``weights_gb``/``size_bytes``/
    ``arch``/``model_max_ctx``/``model_info`` (forma /api/show).
    """
    ctx = max(1, int(num_ctx or 1))
    if profile is None:
        try:
            from CORE.hardware_detector import get_profile
            profile = get_profile()
        except Exception:
            profile = {"ram_total_gb": 8.0, "vram_total_gb": 0.0,
                       "memory_unified": False, "gpu_type": "none"}

    meta = metadata if isinstance(metadata, dict) else {}
    parsed = parse_model_info(meta.get("model_info") or {})
    resolved_arch, arch_src = _resolve_arch(model_name, meta, arch)
    w_gb, w_src = weights_gb_for_model(model_name, meta, weights_gb)
    native_max = model_max_ctx or meta.get("model_max_ctx") or parsed.get(
        "model_max_ctx")
    try:
        native_max = int(native_max) if native_max else None
    except (TypeError, ValueError):
        native_max = None

    plan = _plan_context_capacity(
        profile=profile,
        resolved_arch=resolved_arch,
        ctx=ctx,
        w_gb=w_gb,
        native_max=native_max,
    )
    ram_avail = plan["ram_avail"]
    vram_avail = plan["vram_avail"]
    kv_gb = plan["kv_gb"]
    kv_mb = plan["kv_mb"]
    ram_req = plan["ram_req"]
    vram_req = plan["vram_req"]
    placement = plan["placement"]
    fits_mem = plan["fits_mem"]
    headroom = plan["headroom"]
    vram_headroom = plan["vram_headroom"]
    max_feasible = plan["max_feasible"]
    native_ok = plan["native_ok"]
    fits = plan["fits"]
    unified = plan["unified"]
    max_tokens_mem = plan["max_tokens_mem"]
    per_token_gb = plan["per_token_gb"]

    recommended, reason = _recommend_context(
        fits=fits,
        placement=placement,
        ctx=ctx,
        vram_req=vram_req,
        vram_avail=vram_avail,
        ram_req=ram_req,
        ram_avail=ram_avail,
        w_gb=w_gb,
        kv_gb=kv_gb,
        unified=unified,
        fits_mem=fits_mem,
        native_ok=native_ok,
        native_max=native_max,
        max_tokens_mem=max_tokens_mem,
    )

    trusted = not (w_src in ("default",) or w_src.startswith("name:")) or arch_src in (
        "override", "metadata", "ollama:model_info", "table")
    # Stima "sicura per clamp": abbiamo architettura reale o pesi reali.
    clamp_safe = arch_src in ("override", "metadata", "ollama:model_info", "table") or w_src in (
        "override", "metadata", "ollama:size") or w_src.startswith("parameter_size:")
    return {
        "model": model_name,
        "requested_ctx": ctx,
        "fits": fits,
        "fits_memory": bool(fits_mem),
        "placement": placement,
        "weights_gb": round(w_gb, 3),
        "weights_source": w_src,
        "arch_source": arch_src,
        "trusted_estimate": bool(trusted),
        "clamp_safe": bool(clamp_safe),
        "architecture": resolved_arch,
        "kv_cache_mb": kv_mb,
        "kv_per_1k_mb": round(per_token_gb * CTX_ROUND * 1024, 2),
        "ram_available_gb": round(ram_avail, 2),
        "ram_required_gb": round(ram_req, 2),
        "vram_available_gb": round(vram_avail, 2),
        "vram_required_gb": round(vram_req, 2),
        "headroom_gb": round(headroom, 2),
        "vram_headroom_gb": (round(vram_headroom, 2)
                             if vram_headroom is not None else None),
        "model_max_ctx": native_max,
        "max_feasible_ctx": max_feasible,
        "recommended_ctx": recommended,
        "reason": reason,
    }


# ═══════════════════════════════════════════════════════════════════
# Metadati Ollama (best-effort, timeout breve, fail-open)
# ═══════════════════════════════════════════════════════════════════

def _fetch_json(url: str, payload: Optional[dict] = None,
                timeout: float = 0.75) -> Optional[dict]:
    try:
        data = None
        headers = {}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            obj = json.loads(resp.read().decode("utf-8"))
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def fetch_ollama_tags(host: Optional[str] = None,
                      timeout: float = 0.75) -> Optional[dict]:
    """Mappa nome→entry da /api/tags, o None se Ollama non risponde."""
    base = (host or OLLAMA_HOST).rstrip("/")
    data = _fetch_json(f"{base}/api/tags", timeout=timeout)
    if data is None:
        return None
    out = {}
    for entry in data.get("models", []) or []:
        if isinstance(entry, dict) and entry.get("name"):
            out[str(entry["name"])] = entry
    return out


def _find_tag(tags_map: dict, model_name: str) -> Optional[dict]:
    if not isinstance(tags_map, dict) or not model_name:
        return None
    if model_name in tags_map:
        return tags_map[model_name]
    with_latest = f"{model_name}:latest"
    if with_latest in tags_map:
        return tags_map[with_latest]
    base = model_name.split(":", 1)[0]
    for name, entry in tags_map.items():
        if name.split(":", 1)[0] == base:
            return entry
    return None


def parse_show_response(show: dict, size_bytes: Optional[int] = None) -> dict:
    """Normalizza la risposta /api/show in metadati per il budget."""
    if not isinstance(show, dict):
        return {}
    out: dict = {}
    details = show.get("details") if isinstance(show.get("details"), dict) else {}
    parsed = parse_model_info(show.get("model_info") or {})
    out.update(parsed)
    if "model_max_ctx" not in out and details.get("context_length"):
        try:
            out["model_max_ctx"] = int(details["context_length"])
        except (TypeError, ValueError):
            pass
    if size_bytes is not None and float(size_bytes) > 0:
        out["weights_gb"] = float(size_bytes) / GIB
        out["weights_source"] = "ollama:size"
    elif details.get("parameter_size"):
        info = {"details": details}
        gb, src = weights_gb_for_model(str(show.get("model") or ""), info)
        if src != "default":
            out["weights_gb"] = gb
            out["weights_source"] = src
    return out


def fetch_ollama_metadata(model_name: str, host: Optional[str] = None,
                          timeout: float = 0.75,
                          tags_map: Optional[dict] = None) -> dict:
    """Metadati reali di un modello installato (size + model_info)."""
    base = (host or OLLAMA_HOST).rstrip("/")
    if tags_map is None:
        tags_map = fetch_ollama_tags(host=base, timeout=timeout)
    if not tags_map:
        return {}
    tag = _find_tag(tags_map, model_name)
    if tag is None:
        return {}
    size_bytes = tag.get("size")
    show = _fetch_json(f"{base}/api/show", {"model": model_name},
                       timeout=timeout)
    if not show:
        return {}
    return parse_show_response(show, size_bytes=size_bytes)


def _metadata_for(metadata: Optional[dict], key: str, name: str) -> dict:
    if not isinstance(metadata, dict):
        return {}
    for candidate in (key, name):
        meta = metadata.get(candidate)
        if isinstance(meta, dict):
            return meta
    return {}


def evaluate_config(config: dict, *, profile: Any = None,
                    metadata: Optional[dict] = None,
                    live_metadata: bool = False,
                    host: Optional[str] = None) -> dict:
    """Valuta tutti i modelli configurati; non muta ``config``."""
    reports: dict = {}
    if not isinstance(config, dict):
        return reports
    models = config.get("models")
    if not isinstance(models, dict):
        return reports

    if profile is None:
        try:
            from CORE.hardware_detector import get_profile
            profile = get_profile()
        except Exception:
            profile = None
    tags_map = None
    if live_metadata:
        host = host or (config.get("ollama") or {}).get("host")
        tags_map = fetch_ollama_tags(host=host)
    fetched: dict = {}
    for key, mcfg in models.items():
        if not isinstance(mcfg, dict):
            continue
        name = str(mcfg.get("name") or "").strip()
        if not name:
            continue
        raw_ctx = mcfg.get("num_ctx")
        if raw_ctx is None:
            continue
        try:
            ctx = int(raw_ctx)
        except (TypeError, ValueError):
            continue
        if ctx <= 0:
            continue
        meta = _metadata_for(metadata, key, name)
        if live_metadata and not meta and tags_map:
            if name not in fetched:
                fetched[name] = fetch_ollama_metadata(
                    name, host=host, tags_map=tags_map)
            meta = fetched.get(name) or {}
        rep = evaluate_context_fit(name, ctx, profile=profile,
                                   metadata=meta)
        rep["model_key"] = key
        rep["applied_ctx"] = ctx
        rep["clamped"] = False
        reports[key] = rep
    return reports



def _apply_single_context_fit(key, rep, *, models, logger, clamp, allow_estimated_clamp):
    requested = int(rep.get("requested_ctx") or 0)
    recommended = int(rep.get("recommended_ctx") or 0)
    if rep["fits"]:
        return
    can_reduce = (
        recommended > 0 and recommended < requested
        and recommended >= MIN_ADAPT_CTX)
    trusted = bool(rep.get("clamp_safe")) or allow_estimated_clamp
    if clamp and can_reduce and trusted and isinstance(models, dict) and isinstance(
            models.get(key), dict):
        models[key]["num_ctx"] = recommended
        rep["applied_ctx"] = recommended
        rep["clamped"] = True
        if logger is not None:
            logger.warning(
                "[context_budget] %s (%s): num_ctx %d→%d — %s",
                key, rep["model"], requested, recommended, rep["reason"])
    elif can_reduce and not trusted:
        rep["applied_ctx"] = requested
        rep["clamped"] = False
        if logger is not None:
            logger.warning(
                "[context_budget] %s (%s) @ num_ctx=%d sospetto NO-FIT "
                "(stima non confermata, nessun clamp): suggerito %d — %s",
                key, rep["model"], requested, recommended, rep["reason"])
    elif logger is not None:
        logger.warning(
            "[context_budget] %s (%s) @ num_ctx=%d NON entra: %s",
            key, rep["model"], requested, rep["reason"])
def apply_context_fit(config: dict, *, profile: Any = None,
                      metadata: Optional[dict] = None,
                      live_metadata: bool = False,
                      host: Optional[str] = None,
                      logger: Any = None,
                      clamp: bool = True,
                      allow_estimated_clamp: bool = False) -> dict:
    """Adatta in-place SOLO i ``num_ctx`` che non entrano nell'hardware.

    Non alza mai il contesto. Per default applica il clamp solo quando la
    stima è affidabile (architettura/peso reali da Ollama o tabella nota),
    oppure quando ``allow_estimated_clamp=True``. Se il modello non entra
    nemmeno a contesto minimo, lascia il valore configurato e avvisa.
    Ritorna i report per chiave modello.
    """
    reports = evaluate_config(
        config, profile=profile, metadata=metadata,
        live_metadata=live_metadata, host=host)
    models = config.get("models") if isinstance(config, dict) else None
    for key, rep in reports.items():
        _apply_single_context_fit(
            key, rep, models=models, logger=logger,
            clamp=clamp, allow_estimated_clamp=allow_estimated_clamp,
        )
    return reports


# ═══════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════

def format_report(rep: dict) -> str:
    fit = "FIT" if rep.get("fits") else "NO-FIT"
    return (
        f"{rep.get('model')} @ num_ctx={rep.get('requested_ctx')} → {fit} "
        f"[{rep.get('placement')}] | pesi={rep.get('weights_gb')}GB "
        f"({rep.get('weights_source')}) KV={rep.get('kv_cache_mb')}MB | "
        f"RAM {rep.get('ram_required_gb')}/{rep.get('ram_available_gb')}GB "
        f"VRAM {rep.get('vram_required_gb')}/{rep.get('vram_available_gb')}GB | "
        f"max_feasible={rep.get('max_feasible_ctx')} "
        f"recommended={rep.get('recommended_ctx')} | {rep.get('reason')}"
    )


def _cmd_check(args) -> int:
    meta = {}
    if not args.no_live:
        meta = fetch_ollama_metadata(args.model, host=args.host)
    rep = evaluate_context_fit(
        args.model, args.ctx, metadata=meta or {},
        weights_gb=args.weights_gb)
    if args.json:
        print(json.dumps(rep, indent=2, ensure_ascii=False))
    else:
        print(format_report(rep))
    return 0


def _cmd_config(args) -> int:
    import tomllib
    path = Path(args.config)
    config = tomllib.loads(path.read_text(encoding="utf-8"))
    reports = evaluate_config(
        config, live_metadata=not args.no_live, host=args.host)
    if args.json:
        print(json.dumps(reports, indent=2, ensure_ascii=False))
    else:
        for key, rep in reports.items():
            print(f"[{key}] {format_report(rep)}")
    return 0


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m CORE.context_budget",
        description="Verifica se un LLM gestisce num_ctx sull'hardware attuale.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_check = sub.add_parser("check", help="Valuta un singolo modello.")
    p_check.add_argument("model")
    p_check.add_argument("--ctx", type=int, required=True)
    p_check.add_argument("--host", default=None)
    p_check.add_argument("--weights-gb", type=float, default=None)
    p_check.add_argument("--no-live", action="store_true",
                         help="Non interrogare Ollama (stima dal nome).")
    p_check.add_argument("--json", action="store_true")
    p_check.set_defaults(func=_cmd_check)

    p_config = sub.add_parser(
        "config", help="Valuta tutti i modelli di CONFIG/config.toml.")
    p_config.add_argument("--config", default="CONFIG/config.toml")
    p_config.add_argument("--host", default=None)
    p_config.add_argument("--no-live", action="store_true")
    p_config.add_argument("--json", action="store_true")
    p_config.set_defaults(func=_cmd_config)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
