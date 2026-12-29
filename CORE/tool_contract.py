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


_ARG_ORDER = {
    "write_file": ("path", "content"),
    "patch_code": ("path", "old_text", "new_text"),
    "add_docstring": ("path", "function_name", "docstring"),
    "show_symbol": ("path", "name"),
    "verify_file_contains": ("path", "marker"),
    "read_file": ("path",),
    "read_file_slice": ("path", "start", "end"),
    "delete_file": ("path",),
    "move_file": ("path", "new_path"),
    "list_files": ("path", "pattern"),
    "search": ("pattern", "glob"),
    "edit_multi": ("edits", "dry_run"),
    "edit_range": ("path", "start", "end", "new_text", "dry_run"),
}

# Alias frequenti nei modelli piccoli: stesso valore, nomi diversi.
_ARG_ALIASES = {
    "path": ("file_path", "filepath", "filename", "file", "target"),
    "content": ("code", "new_code", "text", "body"),
    "old_text": ("old", "search", "find", "old_string", "old_content"),
    "new_text": ("new", "replace", "replacement", "new_string", "new_content"),
    "function_name": ("function", "func", "name"),
    "docstring": ("doc", "description"),
    "name": ("symbol", "function", "func"),
    "marker": ("contains", "needle"),
}

_ACTION_ALIASES = {
    "write": "write_file", "patch": "patch_code", "read": "read_file",
    "read_slice": "read_file_slice", "delete": "delete_file",
    "move": "move_file", "list": "list_files", "analyze": "analyze_project",
    "refs": "find_references", "api": "api_lookup", "test": "run_test_suite",
    "lint": "lint_code", "bash": "run_bash", "doc": "add_docstring",
    "show": "show_symbol", "verify": "verify_file_contains",
    "multi_edit": "edit_multi", "edit_multi": "edit_multi",
    "edit_range": "edit_range",
}


def _balanced_objects(raw: str):
    """Genera gli oggetti ``{...}`` bilanciati, ignorando le graffe nelle stringhe.

    Il vecchio regex ``\\{.*\\}`` era greedy: con due oggetti consecutivi
    (thought + tool call) prendeva tutto e ``json.loads`` falliva.
    """
    start = raw.find("{")
    while start != -1:
        depth = 0
        in_string = False
        escaped = False
        for i in range(start, len(raw)):
            ch = raw[i]
            if in_string:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == '"':
                    in_string = False
                continue
            if ch == '"':
                in_string = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    yield raw[start:i + 1]
                    break
        start = raw.find("{", start + 1)


def _escape_control_chars_in_strings(text: str) -> str:
    """Trasforma newline/tab letterali dentro le stringhe JSON in escape.

    I modelli 1.5B scrivono spesso ``"code": "def f():\\n    pass"`` con un
    newline VERO. JSON lo rifiuta; qui lo rendiamo ``\\\\n`` senza toccare
    i newline strutturali tra i campi.
    """
    out: list[str] = []
    in_string = False
    escaped = False
    for ch in text:
        if in_string:
            if escaped:
                out.append(ch)
                escaped = False
                continue
            if ch == "\\":
                out.append(ch)
                escaped = True
                continue
            if ch == '"':
                out.append(ch)
                in_string = False
                continue
            if ch == "\n":
                out.append("\\n")
                continue
            if ch == "\r":
                out.append("\\r")
                continue
            if ch == "\t":
                out.append("\\t")
                continue
            if ord(ch) < 32:
                out.append("\\u%04x" % ord(ch))
                continue
            out.append(ch)
        else:
            out.append(ch)
            if ch == '"':
                in_string = True
    return "".join(out)


def _remove_trailing_commas(text: str) -> str:
    return re.sub(r",\s*([}\]])", r"\1", text)


def _parse_call_args(args_str: str):
    """Parsa args di una call-form rispettando stringhe/parantesi/virgole."""
    try:
        node = ast.parse(f"__f__({args_str})", mode="eval")
        call = node.body
        if not isinstance(call, ast.Call):
            return None
        out = []
        for arg in call.args:
            try:
                out.append(ast.literal_eval(arg))
            except Exception:
                seg = ast.get_source_segment(f"__f__({args_str})", arg)
                if seg is None:
                    return None
                out.append(seg.strip().strip("\'\""))
        return out
    except Exception:
        return None


_BROKEN_CONCAT_RE = re.compile(
    r'"\s*\+\s*([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*|\([^()]*\))*)\s*\+\s*"'
)


def _repair_broken_string_concat(text: str) -> str:
    """Ripara concatenazioni Python spezzate dentro JSON string.

    Modelli piccoli emettono: "prefix"+var+"suffix" che rompe il JSON.
    Sostituiamo i confini quote con quote escaped cosi il payload resta
    un'unica stringa JSON (parseabile); il contenuto poi viene validato
    dal normale flusso (AST/gate).
    """
    if not isinstance(text, str) or '+' not in text:
        return text
    return _BROKEN_CONCAT_RE.sub(lambda m: '\\" + ' + m.group(1) + ' + \\"', text)


def _load_json_candidate(text: str) -> Optional[dict]:
    """Prova JSON, poi Python-style, con riparazioni progressive."""
    variants = [text]
    escaped = _escape_control_chars_in_strings(text)
    if escaped != text:
        variants.append(escaped)
    for base in list(variants):
        no_commas = _remove_trailing_commas(base)
        if no_commas not in variants:
            variants.append(no_commas)
        repaired = _repair_broken_string_concat(base)
        if repaired not in variants:
            variants.append(repaired)
    for candidate in variants:
        try:
            data = json.loads(candidate)
            if isinstance(data, dict):
                return data
        except (json.JSONDecodeError, ValueError):
            pass
        try:
            fixed = re.sub(
                r"\b(true|false|null)\b",
                lambda mm: {"true": "True", "false": "False",
                            "null": "None"}[mm.group(1)],
                candidate,
            )
            data = ast.literal_eval(fixed)
            if isinstance(data, dict):
                return data
        except (ValueError, SyntaxError):
            pass
    return None


def _clean_path(value):
    if not isinstance(value, str):
        return value
    text = value.strip()
    if text.startswith("./"):
        text = text[2:]
    for prefix in ("project/", "./project/"):
        if text.startswith(prefix):
            text = text[len(prefix):]
            break
    return text or value


def _args_from_mapping(mapping: dict, action: str) -> list:
    order = _ARG_ORDER.get(action, ())
    out: list = []
    used: set = set()
    for canonical in order:
        found_key = None
        found_val = None
        for alias in (canonical, *_ARG_ALIASES.get(canonical, ())):
            if alias in mapping:
                if found_key is None:
                    found_key = alias
                    found_val = mapping[alias]
                elif mapping[alias] != found_val:
                    raise ValueError(f"conflicting aliases for {canonical}: {found_key} vs {alias}")
        if found_key is not None:
            out.append(found_val)
            used.add(found_key)
            # mark all aliases as used so they don't leak into extras
            for alias in (canonical, *_ARG_ALIASES.get(canonical, ())):
                if alias in mapping:
                    used.add(alias)
    for key, value in mapping.items():
        if key not in used:
            out.append(value)
    if order and order[0] == "path" and out:
        out[0] = _clean_path(out[0])
    return out


def _normalize_edit_multi_args(args: list) -> list:
    """Preserva la lista di specifiche edit_multi (non fonde i dict)."""
    if not args:
        return []
    if len(args) == 1:
        return [args[0]]
    if len(args) == 2 and isinstance(args[1], bool):
        return [args[0], args[1]]
    if all(isinstance(item, dict) for item in args):
        return [list(args)]
    if (len(args) >= 2 and isinstance(args[-1], bool)
            and all(isinstance(item, dict) for item in args[:-1])):
        return [list(args[:-1]), args[-1]]
    return [list(args)]


def _normalize_args(action: str, args) -> list:
    """Normalizza args dict/lista-di-dict/lista-annidata in una lista piatta."""
    try:
        return _normalize_args_inner(action, args)
    except ValueError:
        return []


def _normalize_args_inner(action: str, args) -> list:
    """Implementazione interna (può sollevare ValueError su conflitti)."""
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except (json.JSONDecodeError, ValueError):
            try:
                args = ast.literal_eval(args)
            except (ValueError, SyntaxError):
                return []
    if isinstance(args, tuple):
        args = list(args)
    if action == "edit_multi":
        if isinstance(args, dict):
            if "dry_run" in args and ("path" in args or "edits" in args):
                dry = bool(args.get("dry_run"))
                payload = {k: v for k, v in args.items() if k != "dry_run"}
                return [payload, dry]
            return [args]
        if isinstance(args, list):
            return _normalize_edit_multi_args(args)
        return [args]
    if isinstance(args, dict):
        return _args_from_mapping(args, action)
    if not isinstance(args, list):
        return []
    if len(args) == 1 and isinstance(args[0], list):
        args = args[0]
    if len(args) == 1 and isinstance(args[0], dict):
        # plan_update: {"items":[...]} o singolo item {"text":..}
        if action == "plan_update":
            d = args[0]
            if "items" in d and isinstance(d["items"], list):
                return [d["items"]]
            if "text" in d or "status" in d:
                return [[d]]
        return _args_from_mapping(args[0], action)
    if args and all(isinstance(item, dict) for item in args):
        # plan_update: lista di item ({text,status}) non va fusa in un unico dict.
        if action == "plan_update":
            # se sembra una lista di item piano, preservala come singolo arg
            if all(("text" in item or "status" in item) for item in args):
                return [list(args)]
            # altrimenti dict wrapper {"items":[...]}
            if len(args) == 1 and "items" in args[0]:
                return [args[0]["items"]]
        merged: dict = {}
        for item in args:
            merged.update(item)
        return _args_from_mapping(merged, action)
    result = list(args)
    if _ARG_ORDER.get(action, (None,))[0] == "path" and result:
        result[0] = _clean_path(result[0])
    return result


def parse_action(raw: str) -> Optional[dict]:
    """Estrae un'azione JSON dalla risposta del modello, o None.

    Tolleranza voluta (modelli piccoli):
    - JSON dentro ```json ... ``` o prosa;
    - dict Python-style con apici singoli/True/False/None;
    - ``action="write_file('a.py','x')"`` con args inline;
    - chiavi corte ``t/a/d/r``;
    - newline letterali dentro le stringhe, args dict/lista-di-dict,
      virgole finali e due oggetti consecutivi.
    """
    if not isinstance(raw, str) or not raw.strip():
        return None

    candidates: list[str] = []
    m = _REGEX.search("json_object", raw)
    if m:
        candidates.append(m.group(0))
    for candidate in _balanced_objects(raw):
        if candidate not in candidates:
            candidates.append(candidate)

    data = None
    for candidate in candidates:
        data = _load_json_candidate(candidate)
        if isinstance(data, dict):
            break
    if not isinstance(data, dict):
        repaired_raw = _repair_broken_string_concat(raw)
        if repaired_raw != raw:
            for candidate in _balanced_objects(repaired_raw):
                data = _load_json_candidate(candidate)
                if isinstance(data, dict):
                    break
            if not isinstance(data, dict):
                mrep = _REGEX.search("json_object", repaired_raw)
                if mrep:
                    data = _load_json_candidate(mrep.group(0))
    if not isinstance(data, dict):
        return None

    # Se il modello ha messo una firma o args inlineati in "action":
    #   "patch_code('a','b','c')"   → action="patch_code", args=[...]
    #   "patch_code(path,old,new)"  → action="patch_code", args separati
    #   "tool(['analyze_project'])" → action="analyze_project", args=[]
    # La firma con identificatori NON è una lista di argomenti: i modelli
    # piccoli copiano "patch_code(path,old,new)" dal prompt e, senza questa
    # normalizzazione, la allow-list rifiuta il tool perché il nome include
    # la parentesi (visto in eval-gui-03).
    action = data.get("action", "")
    args = data.get("args", [])
    if isinstance(action, str) and "(" in action:
        m2 = re.match(r"^(\w+)\s*\((.*)\)\s*$", action)
        if m2:
            func_name = m2.group(1)
            args_str = m2.group(2).strip()
            is_signature = bool(args_str) and re.fullmatch(
                r"[A-Za-z_]\w*(?:\s*,\s*[A-Za-z_]\w*)*\s*,?",
                args_str) is not None
            if is_signature:
                # Firma del tool, non valori: conserva gli args separati.
                data["action"] = func_name
                data["args"] = args
            elif args_str.startswith("[") and args_str.endswith("]"):
                try:
                    parsed = json.loads(args_str)
                except json.JSONDecodeError:
                    try:
                        parsed = ast.literal_eval(args_str)
                    except (ValueError, SyntaxError):
                        parsed = []
                if func_name == "tool" and parsed and isinstance(parsed[0], str):
                    data["action"] = parsed[0]
                    data["args"] = parsed[1:]
                else:
                    data["action"] = func_name
                    data["args"] = parsed
            elif not args:
                if args_str:
                    parsed_args = _parse_call_args(args_str)
                    args = parsed_args if parsed_args is not None else []
                else:
                    args = []
                data["action"] = func_name
                data["args"] = args
            else:
                # Args già separati e contenuto non-signature: il nome è
                # comunque il tool prima della parentesi.
                data["action"] = func_name
                data["args"] = args

    # T18: normalizza chiavi corte (t/a/d/r) → chiavi standard.
    _keymap = {"t": "thought", "a": "action", "d": "done", "r": "result"}
    for short, long in _keymap.items():
        if short in data and long not in data:
            data[long] = data.pop(short)

    action_name = str(data.get("action", "") or "")
    action_key = _ACTION_ALIASES.get(action_name, action_name)
    data["args"] = _normalize_args(action_key, data.get("args", []))
    return data


def validate_action(action) -> tuple[bool, str]:
    """Schema minimo di un'azione. Ritorna (ok, errore).

    ``done=true`` è valido anche con action="none": il modello chiude il
    task senza eseguire tool. Per le altre azioni servono nome stringa e
    args lista (lista vuota ammessa).
    """
    if not isinstance(action, dict):
        return False, "action is not a JSON object"
    if action.get("done") is True:
        return True, ""
    name = action.get("action")
    if not isinstance(name, str) or not name.strip():
        return False, 'missing or empty "action" field'
    if "args" in action and not isinstance(action.get("args"), list):
        return False, '"args" field must be a list'
    return True, ""



def _compact_read_file(result: str) -> str:
    lines = result.splitlines()
    if len(lines) <= 15:
        return result[:300]
    key = [ln for ln in lines
           if any(k in ln for k in ("def ", "class ", "import ", "from "))]
    return "\n".join(lines[:10] + key[:5])[:300]
def compact_observation(tool_name: str, result: str) -> str:
    """Riduce l'output di un tool alle righe utili (max ~300-400 char)."""
    if not result:
        return result
    name = str(tool_name or "")
    # read_file: prime righe + definizioni/import.
    if name in ("read_file", "read"):
        return _compact_read_file(result)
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
            "cannot import", "api not found", "tool unknown")):
        return "api"
    if any(k in low for k in (
            "blocked", "denied", "not permitted", "security",
            "gate", "sandbox", "forbidden", "permission")):
        return "gate"
    if any(k in low for k in (
            "traceback", "runtimeerror", "exception", "failed",
            "error", "failed")):
        return "runtime"
    return "unknown"


def recovery_hint(kind: str) -> str:
    """Suggerimento di recovery specifico per classe d'errore."""
    hints = {
        "syntax": ("Check the file syntax and fix it with patch_code; "
                   "do not rewrite everything if a patch is enough."),
        "runtime": ("Read the traceback, locate the line and apply a "
                    "targeted fix; then run the tests."),
        "api": ("The API/tool does not exist or has a wrong name. Use only "
                "the names in the TOOLS list or the signatures in the refs."),
        "gate": ("The security gate blocked the action. Do not retry the "
                 "same thing: change approach or path."),
        "unknown": ("Analyze the error and try a different approach; do not "
                    "repeat the same action."),
    }
    return hints.get(str(kind), hints["unknown"])


__all__ = [
    "ERROR_KINDS", "parse_action", "validate_action", "compact_observation",
    "classify_error", "recovery_hint",
]
