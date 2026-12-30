"""
persistent_memory.py — Memoria persistente tra task del worker.

Mantiene:
- user_profile: preferenze utente (linguaggio, stile, convenzioni)
- project_context: file esistenti, struttura, dipendenze
- common_errors: errori ricorrenti da evitare
- recent_files: ultimi file modificati

Salva su state/persistent_memory.json (caricato ad ogni avvio del worker).
"""
from __future__ import annotations

import json
import time
from pathlib import Path


MEMORY_FILE = Path("state/persistent_memory.json")


def load_memory() -> dict:
    """Carica la memoria persistente da disco."""
    if not MEMORY_FILE.exists():
        return _default_memory()
    try:
        data = json.loads(MEMORY_FILE.read_text(encoding="utf-8"))
        # Merge con default per gestire nuovi campi
        default = _default_memory()
        default.update(data)
        return default
    except Exception:
        return _default_memory()


def save_memory(memory: dict) -> None:
    """Salva la memoria persistente su disco."""
    try:
        MEMORY_FILE.parent.mkdir(parents=True, exist_ok=True)
        memory["last_updated"] = time.time()
        MEMORY_FILE.write_text(
            json.dumps(memory, indent=2, ensure_ascii=False),
            encoding="utf-8"
        )
    except Exception as e:
        log.warning(f"WARNING: cannot save persistent memory: {e}")


def _default_memory() -> dict:
    """Struttura default della memoria."""
    return {
        "user_profile": {
            "preferred_language": "python",
            "style_preferences": [],
            "naming_conventions": [],
            "framework_preferences": [],
        },
        "project_context": {
            "existing_files": [],
            "main_modules": [],
            "dependencies": [],
            "entry_point": None,
        },
        "common_errors": [],
        "recent_files": [],  # ultimi 10 file modificati
        "task_history": [],  # ultimi 20 task completati
        "last_updated": 0,
    }


def record_file_created(filepath: str, description: str = "") -> None:
    """Registra che un file è stato creato/modificato."""
    mem = load_memory()

    # Aggiungi ai file esistenti (se non già presente)
    existing = mem["project_context"]["existing_files"]
    if filepath not in existing:
        existing.append(filepath)
        # Mantieni solo gli ultimi 50
        if len(existing) > 50:
            mem["project_context"]["existing_files"] = existing[-50:]

    # Aggiungi ai recent files
    recent = mem["recent_files"]
    # Rimuovi se già presente
    recent = [r for r in recent if r.get("path") != filepath]
    recent.insert(0, {
        "path": filepath,
        "description": description,
        "timestamp": time.time(),
    })
    mem["recent_files"] = recent[:10]

    save_memory(mem)


def record_error(error_type: str, error_message: str, context: str = "",
                 case_id: str = "") -> None:
    """Registra un errore comune per evitare di ripeterlo.

    M8-F1: compaction intelligente — errori simili (stesso tipo e
    messaggio condiviso) vengono compressi in un'unica entry con
    contatore, invece di occupare slot separati. Se la lista supera
    MAX_ERRORS, le entry con lo stesso tipo vengono fuse (somma dei
    count, messaggio più recente).
    """
    mem = load_memory()
    errors = mem["common_errors"]
    MAX_ERRORS = 20
    case_id = str(case_id or "")

    # 1. Cerca match esatto (tipo + prefisso messaggio), mai tra casi diversi
    for e in errors:
        if (e.get("type") == error_type
                and str(e.get("case_id") or "") == case_id
                and error_message[:50] in e.get("message", "")):
            e["count"] = e.get("count", 0) + 1
            e["last_seen"] = time.time()
            save_memory(mem)
            return

    # 2. Cerca match fuzzy: stesso tipo, messaggi che condividono
    #    almeno 3 parole significative (>3 char), nello stesso caso
    msg_words = {w for w in error_message.lower().split() if len(w) > 3}
    for e in errors:
        if (e.get("type") == error_type
                and str(e.get("case_id") or "") == case_id):
            e_words = {w for w in e.get("message", "").lower().split()
                       if len(w) > 3}
            if len(msg_words & e_words) >= 3:
                e["count"] = e.get("count", 0) + 1
                e["last_seen"] = time.time()
                # Aggiorna il messaggio se il nuovo è più recente
                e["message"] = error_message[:200]
                save_memory(mem)
                return

    # 3. Nuovo errore
    errors.append({
        "type": error_type,
        "message": error_message[:200],
        "context": context[:200],
        "case_id": case_id,
        "count": 1,
        "first_seen": time.time(),
        "last_seen": time.time(),
    })

    # 4. Compaction: se si supera MAX_ERRORS, fonde le entry con lo
    #    stesso (tipo, caso) — mai casi diversi insieme.
    if len(errors) > MAX_ERRORS:
        merged: dict[tuple, dict] = {}
        for e in errors:
            t = (e.get("type", "unknown"), str(e.get("case_id") or ""))
            if t in merged:
                merged[t]["count"] = merged[t].get("count", 0) + e.get("count", 1)
                merged[t]["last_seen"] = max(
                    merged[t].get("last_seen", 0),
                    e.get("last_seen", 0))
                # Messaggio più recente
                if e.get("last_seen", 0) > merged[t].get("last_seen", 0) - 1:
                    merged[t]["message"] = e.get("message", merged[t]["message"])
            else:
                merged[t] = dict(e)
        errors = list(merged.values())
        # Se ancora troppi, tieni i più recenti
        if len(errors) > MAX_ERRORS:
            errors = sorted(errors, key=lambda e: e.get("last_seen", 0),
                            reverse=True)[:MAX_ERRORS]

    mem["common_errors"] = errors
    save_memory(mem)


def record_preference(key: str, value: str) -> None:
    """Q4 — Registra una preferenza utente emersa dal chiarimento.

    Le preferenze vengono accumulate in user_profile.style_preferences
    (o in un campo dedicato) e iniettate nel prompt del worker per
    task successivi. Fail-open.
    """
    try:
        mem = load_memory()
        profile = mem.setdefault("user_profile", {})
        prefs = profile.setdefault("clarification_preferences", {})
        prefs[key] = value
        # Mantieni solo le ultime 30 preferenze
        if len(prefs) > 30:
            # Rimuovi le più vecchie (prima chiave inserita)
            oldest = list(prefs.keys())[0]
            del prefs[oldest]
        save_memory(mem)
    except Exception as e:
        log.debug("persistent_memory: save_clarification_preference fallito: %s", e)


def get_preferences() -> dict:
    """Q4 — Recupera le preferenze utente dal chiarimento."""
    try:
        mem = load_memory()
        return mem.get("user_profile", {}).get("clarification_preferences", {})
    except Exception as e:
        log.debug("persistent_memory: get_preferences fallito: %s", e)
        return {}


def record_task_completed(task_id: str, title: str, result: str,
                          case_id: str = "") -> None:
    """Registra un task completato nella history (isolata per case_id)."""
    mem = load_memory()
    history = mem["task_history"]
    history.append({
        "task_id": task_id,
        "case_id": str(case_id or task_id),
        "title": title[:80],
        "result": result[:200],
        "timestamp": time.time(),
    })
    # Mantieni solo gli ultimi 20
    mem["task_history"] = history[-20:]
    save_memory(mem)


def build_context_for_prompt(task_title: str = "", task_description: str = "",
                             case_id: str = "") -> str:
    """Costruisce una stringa di contesto da inserire nel prompt del worker.

    Include:
    - File esistenti nel progetto (filtrati per rilevanza al task se possibile)
    - Errori comuni da evitare
    - Ultimi task completati
    """
    mem = load_memory()
    lines = []

    # File esistenti (retrieval-based: priorita' ai file rilevanti al task)
    existing = mem["project_context"]["existing_files"]
    if existing:
        lines.append("## EXISTING PROJECT FILES")
        lines.append("(Do NOT recreate these files; use patch_code to modify them)")
        task_text = (task_title + " " + task_description).lower()
        task_tokens = set(task_text.split())
        if task_tokens:
            # Score per file: numero di token del task presenti nel path
            scored = []
            for f in existing:
                f_low = f.lower()
                score = sum(1 for t in task_tokens if t and t in f_low)
                scored.append((score, f))
            scored.sort(key=lambda x: (-x[0], x[1]))
            # Prima i rilevanti (score>0), poi i recenti
            relevant = [f for s, f in scored if s > 0]
            others = [f for s, f in scored if s == 0]
            chosen = (relevant + others)[:8]
        else:
            chosen = existing[-8:]
        for f in chosen:
            lines.append(f"  - {f}")
        lines.append("")

    # Errori comuni (isolati per caso quando case_id è presente)
    errors = mem["common_errors"]
    if case_id:
        errors = [e for e in errors
                  if str(e.get("case_id") or "") == case_id]
    if errors:
        # Solo errori visti più di una volta
        recurring = [e for e in errors if e.get("count", 0) >= 2]
        if recurring:
            lines.append("## COMMON ERRORS TO AVOID")
            for e in recurring[-3:]:
                lines.append(f"  - [{e['type']}] {e['message'][:80]}")
            lines.append("")

    # Ultimi task (isolati per caso quando case_id è presente)
    history = mem["task_history"]
    if case_id:
        history = [t for t in history
                   if str(t.get("case_id") or t.get("task_id") or "") == case_id]
    if history:
        lines.append("## RECENT COMPLETED TASKS")
        for t in history[-3:]:
            lines.append(f"  - {t['title']}")
        lines.append("")

    return "\n".join(lines) if lines else "(no persistent context)"


def update_project_context() -> None:
    """Scansiona la cartella project/ e aggiorna i file esistenti."""
    project_root = Path("project")
    if not project_root.exists():
        return

    mem = load_memory()
    existing = []

    # Scan ricorsivo (max 30 file)
    for f in sorted(project_root.rglob("*")):
        if f.is_file() and ".git" not in f.parts:
            existing.append(str(f.relative_to(project_root)))
            if len(existing) >= 30:
                break

    mem["project_context"]["existing_files"] = existing
    save_memory(mem)


# ====================================================================
# 9.9: Estrazione preferenze utente (pattern matching, no LLM)
# ====================================================================

import re as _re
import logging
import sys
_OUT = sys.stdout

log = logging.getLogger("byte-swarmy.persistent_memory")


_PATTERNS = {
    "type_hints": [
        _re.compile(r'def\s+\w+\s*\([^)]*:\s*\w+', _re.IGNORECASE),
        _re.compile(r'->\s*\w+\s*:', _re.IGNORECASE),
    ],
    "languages": {
        "python": _re.compile(r'(python|\.py|pip|django|flask|fastapi)', _re.IGNORECASE),
        "c": _re.compile(r'(gcc|\.c|\.h|makefile|cmake)', _re.IGNORECASE),
        "javascript": _re.compile(r'(javascript|\.js|node|npm)', _re.IGNORECASE),
        "rust": _re.compile(r'(rust|\.rs|cargo)', _re.IGNORECASE),
    },
    "frameworks": {
        "flask": _re.compile(r'flask', _re.IGNORECASE),
        "django": _re.compile(r'django', _re.IGNORECASE),
        "fastapi": _re.compile(r'fastapi', _re.IGNORECASE),
        "pytest": _re.compile(r'pytest', _re.IGNORECASE),
        "unittest": _re.compile(r'unittest', _re.IGNORECASE),
    },
    "styles": {
        "docstrings": _re.compile(r'""".*?"""', _re.DOTALL),
        "comments": _re.compile(r'#\s+\w+', _re.IGNORECASE),
        "dataclass": _re.compile(r'@dataclass', _re.IGNORECASE),
    },
}


def extract_preferences(task_history: list) -> dict:
    """Estrae preferenze utente dalla cronologia dei task (pattern matching).

    Args:
        task_history: lista di dict con title, result, ecc.

    Returns:
        dict con: preferred_language, uses_type_hints, frameworks, styles
    """
    if not task_history:
        return {}

    all_text = " ".join([
        t.get("title", "") + " " + t.get("result", "")
        for t in task_history
    ])

    # Lingua preferita
    lang_scores = {}
    for lang, pattern in _PATTERNS["languages"].items():
        matches = len(pattern.findall(all_text))
        if matches > 0:
            lang_scores[lang] = matches

    preferred_lang = max(lang_scores, key=lang_scores.get) if lang_scores else "python"

    # Type hints
    type_hint_count = sum(len(p.findall(all_text)) for p in _PATTERNS["type_hints"])
    uses_type_hints = type_hint_count > 0

    # Frameworks
    frameworks = []
    for fw, pattern in _PATTERNS["frameworks"].items():
        if pattern.search(all_text):
            frameworks.append(fw)

    # Styles
    styles = []
    for style, pattern in _PATTERNS["styles"].items():
        if pattern.search(all_text):
            styles.append(style)

    return {
        "preferred_language": preferred_lang,
        "uses_type_hints": uses_type_hints,
        "frameworks": frameworks,
        "styles": styles,
        "language_scores": lang_scores,
    }


def update_user_profile():
    """Aggiorna il profilo utente nella memoria persistente."""
    mem = load_memory()
    history = mem.get("task_history", [])

    prefs = extract_preferences(history)
    if prefs:
        mem["user_profile"].update({
            "preferred_language": prefs.get("preferred_language", "python"),
            "style_preferences": prefs.get("styles", []),
            "framework_preferences": prefs.get("frameworks", []),
            "uses_type_hints": prefs.get("uses_type_hints", False),
        })
        save_memory(mem)

    return prefs
