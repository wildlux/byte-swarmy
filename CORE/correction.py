"""
correction.py — Post-execution feedback loop (work order T2).

build_correction_prompt(original_task, previous_code, stderr) costruisce
il prompt direttivo per il prossimo tentativo:
- i path assoluti dell'utente vengono anonimizzati ([PATH]);
- l'errore e' limitato ai primi MAX_ERROR_FRAMES frame o 500 caratteri;
- ogni sezione e' troncata a MAX_PROMPT_CHARS (vincolo globale 500).

Il dispatcher usa il prompt ritornato per SOVRASCRIVERE la description
del task fino a RETRY_LIMIT tentativi; al 4° fallimento lo stato diventa
"failed_definitively" (nessun loop infinito).
"""
from __future__ import annotations

import re
from typing import Optional

from CORE.context_governor import fit_text

# Constraint globale: nessuna stringa iniettata nel prompt > 500 caratteri
MAX_PROMPT_CHARS = 500
MAX_ERROR_FRAMES = 5

# /home/wildlux/... -> [PATH]  (leva via l'identita' e accorcia)
_PATH_RE = re.compile(r"/home/[^/\s]+(?=/|\s|:|$)")

_DIRECTIVE_HEAD = (
    "Fix the following error and return only the code. "
    "Do not explain, do not repeat unchanged code."
)
_DIRECTIVE_TAIL = (
    "Next step (JSON only, "
    'format: {"action": "write_file", "args": ["<path>", "<fixed code>"]}):'
)

# Variante per la modalita' DIRETTA (skill_executor): il modello senza
# tool deve ritornare CODICE, non un passo JSON ReAct.
_DIRECTIVE_TAIL_DIRECT = (
    "Return the COMPLETE corrected file as ONE ```python code block. "
    "No explanations, no JSON."
)


def sanitize_paths(text: str) -> str:
    """Anonimizza i path assoluti /home/<utente>/... -> [PATH]/..."""
    return _PATH_RE.sub("[PATH]", str(text or ""))


def limit_error(stderr: str,
                max_frames: int = MAX_ERROR_FRAMES,
                max_chars: int = MAX_PROMPT_CHARS) -> str:
    """Limita lo stderr ai primi `max_frames` righe/frame e 500 caratteri.

    Le righe tipo 'File "..." line N' sono un frame; blockquote di traceback
    python e gcc hanno comunque righe: manteniamo la testata di ogni frame.
    """
    raw = sanitize_paths(str(stderr or ""))
    lines = [ln for ln in raw.splitlines() if ln.strip()]
    kept = lines[:max_frames]
    out = "\n".join(kept)
    if len(out) > max_chars:
        out = out[:max_chars]
    return out


def clamp(text: str, max_chars: int = MAX_PROMPT_CHARS) -> str:
    s = sanitize_paths(text)
    return s[:max_chars]



def _skill_block_for_task(original_task: str) -> str:
    """Re-inietta la skill del task: al retry il modello deve correggere
    RISPETTANDO la ricetta (passi+template), non improvvisando."""
    try:
        from CORE.skills import find_skill, format_skill_block
        _sk = find_skill(original_task)
        if _sk is not None:
            return format_skill_block(_sk)
    except Exception:
        pass  # fail-open: senza skill il correction prompt resta invariato
    return ""
def build_correction_prompt(original_task: str,
                            previous_code: str,
                            stderr: str,
                            previous_prompt: Optional[str] = None,
                            direct: bool = False,
                            max_chars: Optional[int] = None) -> str:
    """Prompt direttivo di correzione (ogni sezione <= 500 caratteri).

    Args:
        original_task: titolo/descrizione originale del task.
        previous_code: codice scritto nell'ultimo tentativo (puo' essere "").
        stderr: errore catturato (proviene da run_result, eccezione worker
            o verifica runtime di skill_executor).
        previous_prompt: prompt precedente, se gia' sovrascritto.
        direct: True = modalita' diretta (il modello ritorna un blocco
            ```python completo, non un passo JSON ReAct).
        previous_prompt: prompt precedente, se gia' sovrascritto.

    Returns:
        prompt pronto per la description del task al prossimo tentativo.
    """
    parts = [
        _DIRECTIVE_HEAD,
        "",
        f"## ORIGINAL TASK\n{clamp(original_task)}",
        "",
        f"## ERROR\n{limit_error(stderr)}",
    ]

    skill_block = _skill_block_for_task(original_task)
    if skill_block:
        parts += ["", skill_block]

    code = sanitize_paths(previous_code or "")
    if code:
        prev = "\n".join(code.splitlines()[:MAX_PROMPT_CHARS // 40])
        parts += ["", f"## PREVIOUS CODE\n{clamp(prev)}"]

    if previous_prompt:
        parts += ["", f"## PREVIOUS CORRECTION\n{clamp(previous_prompt)}"]

    prompt = "\n".join(parts)

    # Cap totale: description non esplode. Con la skill presente il cap
    # cresce della sua lunghezza — la ricetta NON deve venire troncata
    # (e il directive tail deve restare in coda). fail_with_correction
    # sopporta description fino a 4000 caratteri.
    cap = 2000 + len(skill_block)
    if len(prompt) > cap:
        prompt = prompt[:cap]

    tail = _DIRECTIVE_TAIL_DIRECT if direct else _DIRECTIVE_TAIL
    full = f"{prompt}\n\n{tail}"
    if max_chars is not None:
        full = fit_text(full, max_chars)
    return full
