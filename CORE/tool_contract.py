# -*- coding: utf-8 -*-
"""Contratto tool dei modelli piccoli (Fase C2/C3).

I modelli 1.5–3B non hanno tool-calling nativo: emettono JSON (a volte
Python-style) e il Worker deve essere tollerante ma rigoroso. Questo modulo
centralizza:

- ``parse_action``: estrazione dell'oggetto JSON anche da code fence,
  dizionari Python (`'`/`True`/`None`) e ``action="tool('x')"``.
- ``validate_action``: schema minimo (azione stringa, args lista).
- ``compact_observation``: osservazione compressa per non bruciare il
  contesto con output lunghi.
- ``classify_error`` / ``recovery_hint``: tassonomia sintassi/runtime/API/gate
  per il replan.

Zero LLM, zero rete: solo funzioni pure.
"""
from __future__ import annotations

import ast
import json
import re
from typing import Optional

from CORE.regex_controller import DEFAULT_PATTERNS, RegexController

_REGEX = RegexController(DEFAULT_PATTERNS)

ERROR_KINDS = ("syntax", "runtime", "api", "gate", "unknown")


def parse_action(raw: str) -> Optional[dict]:
    """Estrae un'azione JSON dalla risposta del modello, o None.

    Tolleranza voluta (modelli piccoli):
    - JSON dentro ```json ... ``` o prosa;
    - dict Python-style con apici singoli/True/False/None;
    - ``action="write_file('a.py','x')"`` con args inline;
    - chiavi corte ``t/a/d/r``.
    """
    m = _REGEX.search("json_object", raw)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError:
        # Modelli piccoli: spesso emettono un dict PYTHON-style (apici
        # singoli, False/null). json rifiuta; proviamo ast.literal_eval
        # normalizzando i booleani JSON (true/false/null).
        try:
            fixed = re.sub(
                r"\b(true|false|null)\b",
                lambda mm: {"true": "True", "false": "False",
                            "null": "None"}[mm.group(1)],
                m.group(0),
            )
            data = ast.literal_eval(fixed)
        except (ValueError, SyntaxError):
            return None
    if not isinstance(data, dict):
        return None

    # Se il modello ha messo args inlineati in "action", estrai nome + args.
    #   "patch_code('a','b','c')" → action="patch_code", args=[...]
    #   "tool(['analyze_project'])" → action="analyze_project", args=[]
    action = data.get("action", "")
    args = data.get("args", [])
    if isinstance(action, str) and "(" in action and not args:
        m2 = re.match(r"^(\w+)\s*\((.*)\)\s*$", action)
        if m2:
            func_name = m2.group(1)
            args_str = m2.group(2).strip()
            if args_str.startswith("[") and args_str.endswith("]"):
                try:
                    args = json.loads(args_str)
                except json.JSONDecodeError:
                    try:
                        args = ast.literal_eval(args_str)
                    except (ValueError, SyntaxError):
                        args = []
            elif args_str:
                parts = [p.strip().strip("'\"")
                         for p in args_str.split(",")]
                args = [p for p in parts if p]
            else:
                args = []
            if func_name == "tool" and args and isinstance(args[0], str):
                data["action"] = args[0]
                data["args"] = args[1:]
            else:
                data["action"] = func_name
                data["args"] = args

    # T18: normalizza chiavi corte (t/a/d/r) → chiavi standard.
    _keymap = {"t": "thought", "a": "action", "d": "done", "r": "result"}
    for short, long in _keymap.items():
        if short in data and long not in data:
            data[long] = data.pop(short)
    return data


def validate_action(action) -> tuple[bool, str]:
    """Schema minimo di un'azione. Ritorna (ok, errore).

    ``done=true`` è valido anche con action="none": il modello chiude il
    task senza eseguire tool. Per le altre azioni servono nome stringa e
    args lista (lista vuota ammessa).
    """
    if not isinstance(action, dict):
        return False, "azione non è un oggetto JSON"
    if action.get("done") is True:
        return True, ""
    name = action.get("action")
    if not isinstance(name, str) or not name.strip():
        return False, 'campo "action" mancante o vuoto'
    if "args" in action and not isinstance(action.get("args"), list):
        return False, 'campo "args" deve essere una lista'
    return True, ""


def compact_observation(tool_name: str, result: str) -> str:
    """Riduce l'output di un tool alle righe utili (max ~300-400 char)."""
    if not result:
        return result
    name = str(tool_name or "")
    # read_file: prime righe + definizioni/import.
    if name in ("read_file", "read"):
        lines = result.splitlines()
        if len(lines) <= 15:
            return result[:300]
        key = [ln for ln in lines
               if any(k in ln for k in ("def ", "class ", "import ", "from "))]
        return "\n".join(lines[:10] + key[:5])[:300]
    if name in ("list_refs",):
        return result[:300]
    # read_document: prime righe + titoli/capitoli.
    if name in ("read_document",):
        lines = result.splitlines()
        if len(lines) <= 20:
            return result[:400]
        key = [ln for ln in lines
               if ln.strip().startswith(("#", "==", "--"))
               or any(k in ln.lower()
                      for k in ("chapter", "section", "capitolo", "sezione"))]
        out = lines[:5] + key[:8]
        return "\n".join(out)[:400] if out else result[:400]
    # run_test_suite: summary + primi errori.
    if name in ("run_test_suite", "test", "run_tests"):
        lines = result.splitlines()
        summary = [ln for ln in lines
                   if any(k in ln.lower()
                          for k in ("passed", "failed", "error", "ok", "fail"))]
        errors = [ln for ln in lines
                  if "error" in ln.lower() or "fail" in ln.lower()][:3]
        out = (summary[:3] + errors)[:8]
        return "\n".join(out)[:300] if out else result[:300]
    # run_bash: ultime righe (di solito l'errore è in coda).
    if name in ("run_bash", "bash"):
        lines = result.splitlines()
        return "\n".join(lines[-5:])[:300]
    # git_diff: nomi file + righe +/-.
    if name in ("git_diff", "diff"):
        lines = result.splitlines()
        files = [ln for ln in lines
                 if ln.startswith("diff --git") or ln.startswith("---")
                 or ln.startswith("+++")]
        changes = [ln for ln in lines
                   if ln.startswith("+") or ln.startswith("-")][:10]
        out = (files[:5] + changes)[:15]
        return "\n".join(out)[:300] if out else result[:300]
    return result[:300]


def classify_error(result: str) -> str:
    """Tassonomia dell'errore per il replan: syntax/runtime/api/gate/unknown."""
    low = str(result or "").lower()
    if any(k in low for k in (
            "syntaxerror", "indentationerror", "parse error",
            "invalid syntax", "jsondecodeerror")):
        return "syntax"
    if any(k in low for k in (
            "unknown tool", "modulenotfounderror", "importerror",
            "attributeerror", "nameerror", "has no attribute",
            "cannot import", "api inesistente", "tool sconosciuto")):
        return "api"
    if any(k in low for k in (
            "blocked", "denied", "non consentito", "security",
            "gate", "sandbox", "forbidden", "permission")):
        return "gate"
    if any(k in low for k in (
            "traceback", "runtimeerror", "exception", "failed",
            "error", "errore")):
        return "runtime"
    return "unknown"


def recovery_hint(kind: str) -> str:
    """Suggerimento di recovery specifico per classe d'errore."""
    hints = {
        "syntax": ("Controlla la sintassi del file e correggi con patch_code; "
                   "non riscrivere tutto se basta una patch."),
        "runtime": ("Leggi il traceback, individua la riga e applica una "
                    "correzione mirata; poi esegui i test."),
        "api": ("L'API/tool non esiste o ha un nome sbagliato. Usa solo i "
                "nomi nella lista TOOLS o le firme nelle refs."),
        "gate": ("Il gate di sicurezza ha bloccato l'azione. Non riprovare "
                 "la stessa cosa: cambia approccio o percorso."),
        "unknown": ("Analizza l'errore e prova un approccio diverso; non "
                    "ripetere la stessa azione."),
    }
    return hints.get(str(kind), hints["unknown"])


__all__ = [
    "ERROR_KINDS", "parse_action", "validate_action", "compact_observation",
    "classify_error", "recovery_hint",
]
