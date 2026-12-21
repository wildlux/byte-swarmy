# -*- coding: utf-8 -*-
"""Helper puri per CORE.worker (verifica, loop detection, util).

Estratti da CORE/worker.py (divide et impera) per ridurre il monolite.
Nessun I/O, nessun LLM.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Optional

# Tool core esposti dal Worker (codici prompt). La allow-list del plugin
# filtra questi per permesso, così il prompt e i blocchi reali coincidono.
_CORE_TOOL_CODES = frozenset({
    "read", "read_slice", "write", "patch", "delete", "move",
    "list", "search", "bash", "lint", "test", "list_tools",
    # Tool deterministici per patch mirate (P0): visibili in OGNI prompt,
    # altrimenti il modello non sa che esistono e usa write_file a vuoto.
    "doc", "show", "verify",
    # Edit avanzato (multi-hunk/range/preview/rollback).
    "multi_edit", "edit_range",
})

# --- A1 (2026-11-22): verità della verifica ---------------------------------
# Stato esplicito di un `done`: "non testato" NON vale "verificato".
VERIFICATION_VERIFIED = "verified"
VERIFICATION_FAILED = "failed"
VERIFICATION_NOT_TESTED = "not_tested"
VERIFICATION_STATUSES = frozenset({
    VERIFICATION_VERIFIED, VERIFICATION_FAILED, VERIFICATION_NOT_TESTED})


def _tests_passed(content: str) -> bool:
    """Riconosce output test REALI verdi, senza trasformare errori in successo.

    Oltre ai formati storici (`TUTTO OK`, `all tests passed`, `FAIL:0`,
    `ERR:0`) accetta il formato emesso dal runner progetto:
    `PYTEST REPORT`, `exit_code=0`, `<N> passed`, nessun `failed`/`error`.
    """
    c = str(content or "")
    low = c.lower()
    if (
        "TUTTO OK" in c
        or "all tests passed" in low
        or ("FAIL: 0" in c and "ERR: 0" in c)
    ):
        return True

    passed = re.search(r"\b[1-9]\d*\s+passed\b", low)
    if not passed:
        return False
    failed = re.search(
        r"\b[1-9]\d*\s+(?:failed|failures?)\b", low
    ) or re.search(r"\b(?:failed|failures?)\s*[=:]\s*[1-9]\d*\b", low)
    errors = re.search(
        r"\b[1-9]\d*\s+errors?\b", low
    ) or re.search(r"\berrors?\s*[=:]\s*[1-9]\d*\b", low)
    if failed or errors:
        return False
    # `_run()` annota `exit_code`. Se presente, serve un output zero.
    if re.search(r"\bexit_code\s*[=:]\s*-?\d+\b", low):
        return bool(re.search(r"\bexit_code\s*[=:]\s*0\b", low))
    return True


_TEST_TOOL_RESULT_PREFIXES = ("test(", "run_test_suite(")


def _is_test_tool_result(event) -> bool:
    """True se l'evento è il risultato del runner test (alias `test` incluso).

    La history del worker registra il nome usato dal modello:
    `test([]) -> ...` oppure `run_test_suite([]) -> ...`. Cercare solo il
    nome canonico faceva ignorare test verdi reali e chiudere il done come
    `UNVERIFIED` (eval-memory-01, attempts=3).
    """
    return (
        isinstance(event, dict)
        and event.get("type") == "tool_result"
        and str(event.get("content") or "").lstrip().startswith(
            _TEST_TOOL_RESULT_PREFIXES)
    )


def _test_run_unavailable(content: str) -> bool:
    """True se run_test_suite ha detto che non ci sono test (non un FAIL)."""
    return "info: no tests/ directory in project" in str(content or "").lower()


def classify_verification(pending_import_issues, test_passed) -> str:
    """Classifica lo stato di verifica di un done. Zero LLM, zero I/O.

    `pending_import_issues`: dict con file → nomi indefiniti (vuoto/None = ok).
    `test_passed`: True/False/None (None = suite mai eseguita).
    """
    if pending_import_issues:
        return VERIFICATION_FAILED
    if test_passed is False:
        return VERIFICATION_FAILED
    if test_passed is None:
        return VERIFICATION_NOT_TESTED
    return VERIFICATION_VERIFIED


def verification_override(task) -> bool:
    """Override esplicito e tracciato per accettare un done non verificato."""
    if not isinstance(task, dict):
        return False
    if task.get("allow_unverified_done") is True:
        return True
    ctx = task.get("context")
    return isinstance(ctx, dict) and ctx.get("verification_override") is True


def verification_gate(status: str, override: bool, retries: int = 0,
                      max_retries: int = 2, *,
                      tests_possible: bool = True) -> tuple[bool, str]:
    """(stop, mode). Fail-closed: non verified senza override -> correzione.

    - `verified` / override -> stop, si accetta il done.
    - `not_tested` -> al massimo `max_retries` richieste di run_test_suite
      se `tests_possible` è True; se non esiste alcuna suite eseguibile
      (es. eval con test generation disattivata) si accetta subito come
      `unverified` senza rigenerare token in loop.
    - `failed` (import/test già ritentati) -> stop, ma resta `failed` nel report.
    Allo stop senza verifica il result viene marcato `UNVERIFIED` (A1).
    """
    if status == VERIFICATION_VERIFIED:
        return True, "verified"
    if override:
        return True, "override"
    if (status == VERIFICATION_NOT_TESTED and retries < max_retries
            and tests_possible):
        return False, "retry"
    return True, "unverified"


def verification_report_line(status: str, mode: str) -> str:
    """Riga tracciata nel report quando il done non è verificato."""
    if mode == "verified":
        return ""
    tag = "override" if mode == "override" else "UNVERIFIED"
    return f"[{tag} verification_status={status}]"

# 🆕 Cycle 62: loop detector fuso in worker.py (rimosso CORE/loop_detector.py).
# Rilevamento ripetizioni nell'output dei modelli LLM: evita che il worker
# rimanga intrappolato in loop di ripetizione (stesse frasi/n-grammi che si
# ripetono, o output con bassissima entropia).
def _ngrams(text: str, n: int) -> list[str]:
    text = text or ""
    if n <= 0 or len(text) < n:
        return []
    return [text[i : i + n] for i in range(len(text) - n + 1)]

def _compression_ratio(text: str) -> float:
    text = text or ""
    if not text:
        return 0.0
    tokens = re.findall(r"\S+", text)
    if not tokens:
        return 0.0
    unique = len(set(tokens))
    if unique == 0:
        return 0.0
    return len(tokens) / unique

def _repeated_ngram_ratio(text: str, n: int = 5, threshold: int = 3) -> float:
    grams = _ngrams(text, n)
    if not grams:
        return 0.0
    counts = Counter(grams)
    repeated = sum(1 for c in counts.values() if c > threshold)
    return repeated / len(grams)

def detect_loop(
    text: str,
    *,
    ngram_n: int = 5,
    ngram_threshold: int = 3,
    ngram_ratio_limit: float = 0.25,
    compression_limit: float = 4.0,
    min_len: int = 40,
) -> Optional[str]:
    text = text or ""
    if len(text) < min_len:
        return None
    ratio = _repeated_ngram_ratio(text, n=ngram_n, threshold=ngram_threshold)
    if ratio >= ngram_ratio_limit:
        return f"repeated {ngram_n}-grams (ratio={ratio:.2f})"
    comp = _compression_ratio(text)
    if comp >= compression_limit:
        return f"high compression ratio ({comp:.1f}x)"
    return None

_PATH_EXT_RE = re.compile(r"\.[A-Za-z0-9]{1,5}$")


def _looks_like_file_path(s: str) -> bool:
    """True se la stringa sembra un path di file (per l'unwrap
    tool(path, content) dei modelli piccoli)."""
    return (isinstance(s, str)
            and 1 <= len(s) <= 200
            and "\n" not in s
            and " " not in s.strip()
            and bool(_PATH_EXT_RE.search(s)))


_WEIGHT_ORDER = ("light", "medium", "heavy")


def suggest_escalation(llm_weight: str) -> str:
    """Consiglio di escalation quando un task fallisce in modo definitivo:
    'alzare la posta in gioco' passando a un LLM più potente."""
    from CORE.constants import weight_default_model
    w = (llm_weight or "medium").lower()
    if w in _WEIGHT_ORDER:
        idx = _WEIGHT_ORDER.index(w)
        if idx < len(_WEIGHT_ORDER) - 1:
            nxt = _WEIGHT_ORDER[idx + 1]
            return (f"💡 Raise the stakes: set the LLM actor weight to '{nxt}' "
                    f"(suggested model: {weight_default_model('llm', nxt)}) "
                    "in the Models → Actors panel, then restart the task.")
    return ("💡 The LLM is already at the maximum weight ('heavy'): try a "
            "larger installed model (e.g. qwen2.5:7b or llama3:8b) in the "
            "Models → Actors panel, or simplify the task.")
