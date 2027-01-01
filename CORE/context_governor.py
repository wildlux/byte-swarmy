# -*- coding: utf-8 -*-
"""Context Governor centralizzato (P0 stabilità prompt).

Unico punto che calcola il budget di input di un modello e verifica il
prompt finale (system + user) prima della chiamata LLM.

Stima conservativa: 3 caratteri ~ 1 token, con margine di sicurezza.
La riserva per l'output parte da ``num_predict`` del modello e dal
``max_tokens`` esplicito della chiamata. Se il prompt strutturale non
entra nel budget residuo, il Governor fallisce in modo esplicito: il
chiamante NON deve inviare la richiesta al modello.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from CORE.constants import DEFAULT_NUM_CTX

CHARS_PER_TOKEN = 3
DEFAULT_NUM_PREDICT = 1024
SAFETY_MARGIN_CHARS = 200
MIN_INPUT_CHARS = 256
MIN_TRIM_AVAIL_CHARS = 96
TRIM_MARKER = "\n...[prompt trimmed]...\n"


@dataclass(frozen=True)
class PromptBudget:
    model_key: str
    num_ctx: int
    reserved_output: int
    usable_tokens: int
    max_chars: int
    source: str = "config"


@dataclass(frozen=True)
class GovernedPrompt:
    ok: bool
    prompt: str
    system: str
    reason: str = ""
    truncated: bool = False
    budget: Optional[PromptBudget] = None


def _as_positive_int(value: Any, default: int) -> int:
    try:
        n = int(value)
        return n if n > 0 else default
    except (TypeError, ValueError):
        return default


def _model_config_entry(models: Any, model_key: str) -> dict:
    if models is None:
        return {}
    cfg_map = getattr(models, "models_cfg", None)
    if cfg_map is None and isinstance(models, dict):
        cfg_map = models.get("models", models)
    if not isinstance(cfg_map, dict):
        return {}
    entry = cfg_map.get(model_key)
    return entry if isinstance(entry, dict) else {}


def budget_for(models: Any = None, model_key: str = "",
               output_tokens: int = 0) -> PromptBudget:
    """Calcola il budget massimo di input (system + prompt) del modello."""
    entry = _model_config_entry(models, model_key)
    explicit_ctx = entry.get("num_ctx")
    num_ctx = _as_positive_int(explicit_ctx, DEFAULT_NUM_CTX)
    num_predict = _as_positive_int(entry.get("num_predict"),
                                   DEFAULT_NUM_PREDICT)
    requested = _as_positive_int(output_tokens, 0)
    reserve = max(64, num_predict, requested)
    if reserve >= num_ctx:
        reserve = max(64, num_ctx // 4)
    usable = max(128, num_ctx - reserve)
    max_chars = max(MIN_INPUT_CHARS,
                    usable * CHARS_PER_TOKEN - SAFETY_MARGIN_CHARS)
    return PromptBudget(
        model_key=str(model_key or ""),
        num_ctx=num_ctx,
        reserved_output=reserve,
        usable_tokens=usable,
        max_chars=max_chars,
        source="config" if explicit_ctx else "default",
    )


def _split_head_tail(text: str, keep: int, tail_ratio: float = 0.7) -> tuple[str, str]:
    if keep <= 0:
        return "", ""
    ratio = min(0.95, max(0.05, float(tail_ratio)))
    head = int(keep * (1.0 - ratio))
    if head < 1 and keep > 1:
        head = 1
    tail = max(0, keep - head)
    head_text = text[:head] if head else ""
    tail_text = text[-tail:] if tail else ""
    return head_text, tail_text


def fit_text(text: str, max_chars: int, *,
             marker: str = TRIM_MARKER,
             tail_ratio: float = 0.7) -> str:
    """Riduce un testo preservando testa e coda (coda più importante)."""
    raw = str(text or "")
    limit = max(0, int(max_chars))
    if len(raw) <= limit:
        return raw
    if limit == 0:
        return ""
    if limit <= len(marker) + 16:
        return raw[-limit:]
    keep = limit - len(marker)
    head, tail = _split_head_tail(raw, keep, tail_ratio)
    return head + marker + tail


def fit_prompt(prompt: str, system: str = "", *,
               models: Any = None,
               model_key: str = "",
               output_tokens: int = 0,
               marker: str = TRIM_MARKER,
               tail_ratio: float = 0.7,
               max_chars: Optional[int] = None) -> GovernedPrompt:
    """Governa un prompt finale (system + user) contro il budget modello.

    - Se entra nel budget: ``ok=True`` senza modifiche.
    - Se supera il budget: taglia la parte centrale del solo prompt utente,
      preservando inizio (task/istruzioni) e coda (regole/output).
    - Se il system prompt da solo supera il budget o non resta spazio utile
      per il prompt utente: ``ok=False`` (il chiamante deve bloccare l'invio).
    """
    budget = budget_for(models, model_key, output_tokens)
    limit = int(max_chars) if max_chars is not None else budget.max_chars
    sys_text = str(system or "")
    prompt_text = str(prompt or "")

    if len(sys_text) > limit:
        return GovernedPrompt(
            ok=False, prompt="", system=sys_text, budget=budget,
            reason=(f"system prompt {len(sys_text)} chars > budget {limit} "
                    f"(model={budget.model_key or '?'}, num_ctx={budget.num_ctx}, "
                    f"reserve={budget.reserved_output})"),
        )

    available = limit - len(sys_text)
    if len(prompt_text) <= available:
        return GovernedPrompt(ok=True, prompt=prompt_text, system=sys_text,
                              budget=budget)

    if available < len(marker) + MIN_TRIM_AVAIL_CHARS:
        return GovernedPrompt(
            ok=False, prompt="", system=sys_text, budget=budget,
            reason=(f"insufficient prompt budget after system "
                    f"({available} chars available, model={budget.model_key or '?'})"),
        )

    keep = available - len(marker)
    head, tail = _split_head_tail(prompt_text, keep, tail_ratio)
    governed_prompt = head + marker + tail
    return GovernedPrompt(
        ok=True, prompt=governed_prompt, system=sys_text,
        truncated=True, budget=budget,
    )
