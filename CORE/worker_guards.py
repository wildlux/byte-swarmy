# -*- coding: utf-8 -*-
"""Guard/helper puri per CORE.worker (marker, write-first, pivot).

Estratti da CORE/worker.py (Blocco 1, divide et impera).
Funzioni pure a livello modulo: niente self, niente I/O oltre letture esplicite.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

_TASK_PATH_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./-]*\.py")


def task_file_hint(task) -> str:
    """Path .py citato nel task, altrimenti main.py (solo per l'esempio)."""
    text = (str((task or {}).get("title", "")) + " "
            + str((task or {}).get("description", "")))
    match = _TASK_PATH_RE.search(text)
    return match.group(0) if match else "main.py"


def task_write_action(task) -> str:
    """Tool di scrittura appropriato per l'intento del task."""
    text = (str((task or {}).get("title", "")) + " "
            + str((task or {}).get("description", ""))).lower()
    if "docstring" in text:
        return "add_docstring"
    if any(k in text for k in (
            "refactor", "modify", "modifica", "implement",
            "update", "replace", "rewrite", "estrai", "estrarre",
            "@@slot", "riempi")):
        return "patch_code"
    return "write_file"


def source_excerpt(raw_output: str, max_chars: int = 1200) -> str:
    """Snippet reale per match esatto; nessuna invenzione di old_text."""
    if not raw_output or str(raw_output).startswith("ERROR"):
        return ""
    lines = str(raw_output).splitlines()
    cleaned = [re.sub(r"^\d+\t", "", line) for line in lines]
    text = "\n".join(cleaned).strip()
    return text[:max_chars]


def project_file_excerpt(rel_path: str, project_root, max_chars: int = 1200) -> str:
    """Legge un estratto dal file reale in project/, se disponibile."""
    try:
        from SAFETY.security import safe_project_path
        full = safe_project_path(str(rel_path or ""), str(project_root))
        if not full.is_file():
            return ""
        return full.read_text(encoding="utf-8", errors="replace")[:max_chars].strip()
    except Exception:
        return ""


def task_verify_marker(task) -> str:
    """Marker verificabile se il task lo fornisce o lo suggerisce."""
    task = task or {}
    for key in ("expected_marker", "marker", "verify_marker"):
        value = str(task.get(key) or "").strip()
        if value:
            return value
    text = (str(task.get("title", "")) + " "
            + str(task.get("description", ""))).lower()
    if "validate_input" in text:
        return "def validate_input"
    if "greet" in text:
        return "def greet"
    if "segnal" in text or "signal" in text:
        return "Signal" if "pyside" in text else "pyqtSignal"
    if "class" in text:
        return "class "
    return "<marker-or-text-introduced-by-the-change>"


def required_marker_line(task) -> str:
    """Riga prompt col marker derivabile dal task (mai placeholder).

    Senza questo, i modelli piccoli scrivono file plausibili ma privi
    del contenuto richiesto (es. finestra PyQt senza pyqtSignal) e
    chiudono done=true convinti. Il marker viene SOLO dal testo del
    task o da campi espliciti del task: mai dal punteggio eval.
    """
    try:
        marker = task_verify_marker(task)
    except Exception:
        return ""
    # Solo marker-segnale: per i marker "def ..." l'enforcement nel
    # prompt/gate ha causato regressioni misurate (A/B Fase2 su
    # refactor-01: PASS senza pack, FAIL riproducibile con pack).
    if marker not in ("pyqtSignal", "Signal"):
        return ""
    return (f"REQUIRED MARKER: the result must literally contain "
            f"`{marker}`. Verify with verify_file_contains(path,"
            f"\"{marker}\") before done=true.\n")


def missing_required_marker(task, written_paths, project_root) -> str:
    """Marker concreto derivabile ma assente dai file scritti nel task.

    Controlla SOLO i path scritti in questo execute(): le fixture del
    workspace possono contenere lo stesso marker e darebbero falsi ok.
    Ritorna il marker mancante, o "" se presente/non derivabile.
    """
    if not written_paths:
        return ""
    try:
        marker = task_verify_marker(task)
    except Exception:
        return ""
    # Solo marker-segnale (vedi required_marker_line): niente gate
    # sui marker "def ..." — regressione misurata su refactor-01.
    if marker not in ("pyqtSignal", "Signal"):
        return ""
    try:
        root = Path(project_root)
    except Exception:
        return ""
    for rel in written_paths:
        try:
            path = root / str(rel)
            if path.is_file() and marker in path.read_text(
                    encoding="utf-8", errors="replace"):
                return ""
        except Exception:
            continue
    return marker


def write_first_hint(task, reason: str, *, project_root, read_output: str = "", read_path: str = "") -> str:
    """Istruzione deterministica: scrivi/patch il file, non leggere."""
    action = task_write_action(task)
    if action in {"patch_code", "edit_file"}:
        path = read_path or task_file_hint(task)
        source = (source_excerpt(read_output)
                  or project_file_excerpt(path, project_root)
                  or project_file_excerpt(task_file_hint(task), project_root))
        patch_example = json.dumps({
            "thought": "patch the file",
            "action": "patch_code",
            "args": [path, "<exact old text copied from excerpt>",
                     "<new text>"],
            "done": False,
        }, ensure_ascii=False, separators=(",", ":"))
        write_example = json.dumps({
            "thought": "rewrite the file",
            "action": "write_file",
            "args": [path, "<complete corrected file content>"],
            "done": False,
        }, ensure_ascii=False, separators=(",", ":"))
        verify_marker = task_verify_marker(task)
        verify_example = json.dumps({
            "thought": "verify",
            "action": "verify_file_contains",
            "args": [path, verify_marker],
            "done": False,
        }, ensure_ascii=False, separators=(",", ":"))
        source_block = (
            "\nREAL SOURCE EXCERPT (copy exact old text):\n"
            f"```text\n{source}\n```" if source else
            "\nNo source excerpt read yet; read_file first, then copy "
            "exact old text."
        )
        return (
            "WRITE FIRST — no file has been written yet "
            f"({reason}). Stop reading and apply the change to the "
            "existing file with patch_code.\n"
            f"JSON example: {patch_example}\n"
            f"{source_block}\n"
            "If patch_code reports original text not found after one "
            "exact-match attempt, fallback patch_code → write_file: "
            f"{write_example}\n"
            f"Then verify a real marker: {verify_example}"
        )
    if action == "add_docstring":
        return (
            "WRITE FIRST — no file has been written yet "
            f"({reason}). Stop reading and add the docstring with "
            "add_docstring.\n"
            'JSON example: {"thought":"add docstring","action":"add_docstring",'
            '"args":["<path>","<function_name>","<docstring>"],"done":false}'
        )
    path = task_file_hint(task)
    verify_marker = task_verify_marker(task)
    verify_example = json.dumps({
        "thought": "verify",
        "action": "verify_file_contains",
        "args": [path, verify_marker],
        "done": False,
    }, ensure_ascii=False, separators=(",", ":"))
    return (
        "WRITE FIRST — no file has been written yet "
        f"({reason}). Stop reading and create the complete file with "
        "write_file.\n"
        'JSON example: {"thought":"write the file","action":"write_file",'
        f'"args":["{path}","<complete file content>"],"done":false}}\n'
        f"Then verify a real marker: {verify_example}"
    )


def pivot_hint(task, canonical_tool: str, allowed_tools=None, *, wrote_file: bool = True) -> str:
    """Hint concreto per cambiare tool dopo un pivot/breaker.

    Per i task docstring punta ad `add_docstring` con un esempio JSON:
    i modelli piccoli altrimenti continuano a provare patch_code con
    `old_text` inventati (fallimenti diversi, stesso tool). Se non è
    stato scritto nulla, il primo consiglio è creare il file completo
    con write_file invece di insistere con una patch impossibile.
    """
    task_text = (str((task or {}).get("title", "")) + " "
                 + str((task or {}).get("description", ""))).lower()
    names = list(allowed_tools) if allowed_tools is not None else []
    if "docstring" in task_text and "add_docstring" in set(names):
        return ('Use add_docstring (NOT patch_code). '
                'JSON example: {"thought":"add docstring",'
                '"action":"add_docstring",'
                '"args":["path/file.py","function_name","One-line docstring."],'
                '"done":false}')
    if not wrote_file and "write_file" in set(names):
        path = task_file_hint(task)
        return ('No file has been written yet: create the complete file '
                'with write_file (do not patch a file that does not '
                'exist). JSON example: {"thought":"write the file",'
                '"action":"write_file",'
                f'"args":["{path}","<complete file content>"],"done":false}}')
    alts = [t for t in sorted(names) if t != canonical_tool][:8]
    return (f"Use a different tool (examples: {', '.join(alts)}) "
            "or change strategy.")


def paths_from_write_args(tool_name: str, args: list) -> list[str]:
    """Path toccati da una scrittura (gestisce edit_multi/edit_range)."""
    if not args:
        return []
    if tool_name == "edit_multi":
        raw = args[0]
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except Exception:
                return []
        if isinstance(raw, dict):
            raw = raw.get("edits", [raw])
        if isinstance(raw, dict):
            raw = [raw]
        paths: list[str] = []
        if isinstance(raw, list):
            for ed in raw:
                if isinstance(ed, dict) and ed.get("path"):
                    p = str(ed["path"])
                    if p not in paths:
                        paths.append(p)
        return paths
    if isinstance(args[0], str):
        return [args[0]]
    return []
