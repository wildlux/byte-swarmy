"""Router esplicito: procedura nota -> diretto, ambiguo -> LLM piccolo, hard -> LLM grande."""
from __future__ import annotations

import logging
from typing import Any

log = logging.getLogger("byte-swarmy")

# Segnali semplici/deterministici (no LLM)
_DIRECT_HINTS = ("list_files", "read_file", "git_status", "git_diff", "ls", "pwd", "whoami")
_HARD_HINTS = (
    "refactor", "migrazione", "migration", "architettura", "race condition",
    "deadlock", "performance", "ottimizza", "debug complesso", "multi-file",
    "sicurezza", "security audit", "benchmark", "d4", "eval",
)
_AMBIGUOUS_HINTS = ("non chiaro", "ambigua", "ambiguo", "forse", "come faccio", "quale", "scegli")


def decide_route(task: str, *, known_procedure: bool = False, has_tool_hint: bool = False,
                 complexity: str | None = None) -> dict[str, Any]:
    """Decide percorso deterministico.

    route:
      - direct: eseguire tool/procedura nota senza LLM
      - llm_small: classificazione/pianificazione/ambiguità
      - llm_large: caso hard (solo con evidenza/gate esterni)
    """
    t = (task or "").strip().lower()
    evidence: list[str] = []
    route = "llm_small"
    reason = "default: richiesta da interpretare"

    if known_procedure or has_tool_hint:
        route = "direct"
        reason = "procedura/tool noto"
        evidence.append("known_procedure_or_tool_hint")
    if any(h in t for h in _DIRECT_HINTS):
        if route != "direct":
            route = "direct"
            reason = "comando/tool diretto riconosciuto"
        evidence.append("direct_hint")

    if route == "direct":
        # Se è diretto ma contiene segnali hard espliciti, scala.
        hard_hits = [h for h in _HARD_HINTS if h in t]
        if hard_hits and not known_procedure:
            route = "llm_large"
            reason = "task hard/alto rischio"
            evidence.append("hard:" + ",".join(hard_hits[:3]))
    else:
        amb_hits = [h for h in _AMBIGUOUS_HINTS if h in t]
        hard_hits = [h for h in _HARD_HINTS if h in t]
        if hard_hits or (complexity or "").lower() in {"high", "hard", "complessa", "complesso"}:
            route = "llm_large"
            reason = "task hard/alto rischio"
            if hard_hits:
                evidence.append("hard:" + ",".join(hard_hits[:3]))
            if complexity:
                evidence.append(f"complexity:{complexity}")
        elif amb_hits:
            route = "llm_small"
            reason = "richiesta ambigua: serve chiarimento/piano"
            evidence.append("ambiguous:" + ",".join(amb_hits[:3]))
        else:
            route = "llm_small"
            reason = "nessuna procedura nota: serve interpretazione"
            evidence.append("no_known_procedure")

    result = {"route": route, "reason": reason, "evidence": evidence}
    log.info("escalation_router: route=%s reason=%s evidence=%s", route, reason, evidence)
    return result
