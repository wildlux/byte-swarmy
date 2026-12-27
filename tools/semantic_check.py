#!/usr/bin/env python3
"""Semantic check per output codice vs task.

Controlli deterministici (no LLM): nome funzione richiesto, return presente,
uso del parametro nel return (interpolazione), marker richiesti.
Uso:
  python3 tools/semantic_check.py --file main.py --task "..." [--marker daemon-reload]
"""
from __future__ import annotations

import argparse
import ast
import json
import re
from pathlib import Path


def _task_wants_return(task_low: str) -> bool:
    return any(x in task_low for x in ("ritorna", "return ", "restituisc"))


def _task_wants_string(task_low: str) -> bool:
    return any(x in task_low for x in ("stringa", "comand", "command"))


def _wanted_name(task_text: str) -> str:
    m = re.search(r"\b(?:funzione|function|def)\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(", task_text)
    return m.group(1) if m else ""


def _uses_name(node: ast.AST, name: str) -> bool:
    for n in ast.walk(node):
        if isinstance(n, ast.Name) and n.id == name:
            return True
        if isinstance(n, ast.FormattedValue) and isinstance(getattr(n, "value", None), ast.Name) and n.value.id == name:
            return True
    return False


_QUOTES = ("'", '"')


def _stub_statements(fn: ast.AST) -> list[str]:
    """Statement stub nel corpo della funzione: pass / ... / return None."""
    issues = []
    for n in ast.walk(fn):
        if isinstance(n, ast.Pass):
            issues.append("stub statement: pass")
        elif isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant) and n.value.value is Ellipsis:
            issues.append("stub statement: ...")
        elif isinstance(n, ast.Return) and isinstance(n.value, ast.Constant) and n.value.value is None:
            issues.append("stub statement: return None")
    return issues


def _quoted_command_lines(node: ast.AST) -> list[str]:
    """Righe di stringa interamente racchiuse tra apici (comando non eseguibile)."""
    issues = []
    for n in ast.walk(node):
        if not (isinstance(n, ast.Constant) and isinstance(n.value, str)):
            continue
        for line in n.value.splitlines():
            s = line.strip()
            if len(s) >= 2 and s[0] in _QUOTES and s[-1] == s[0]:
                issues.append(f"fully quoted command line: {s}")
    return issues


def check_source(text: str, task: str, markers: list[str],
                 name: str = "<source>") -> dict:
    out = {"ok": True, "issues": [], "file": name}
    if not text.strip():
        return {"ok": False, "issues": ["file missing or empty"], "file": name}

    task_low = task.lower()
    wanted = _wanted_name(task)
    wants_return = _task_wants_return(task_low)
    wants_string = _task_wants_string(task_low)

    try:
        tree = ast.parse(text)
    except Exception as e:
        return {"ok": False, "issues": [f"syntax error: {e}"], "file": name}

    funcs = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    if wanted:
        target = [n for n in funcs if n.name == wanted]
        if not target:
            names = [n.name for n in funcs]
            out["issues"].append(f"missing function {wanted} (found: {names})")
        else:
            fn = target[0]
            arg_names = [a.arg for a in fn.args.args + fn.args.kwonlyargs]
            returns = [n for n in ast.walk(fn) if isinstance(n, ast.Return) and n.value is not None]
            out["issues"].extend(_stub_statements(fn))
            if wants_return and not returns:
                out["issues"].append(f"function {wanted} has no return value")
            if wants_return and returns:
                # if function has params and task implies command/string composition, param should be used in return
                if arg_names:
                    used_any = any(_uses_name(r.value, arg_names[0]) for r in returns if r.value is not None)
                    # also accept direct use of any arg
                    if not used_any:
                        used_any = any(_uses_name(r.value, a) for r in returns if r.value is not None for a in arg_names)
                    if not used_any and wants_string:
                        out["issues"].append(
                            f"return does not use parameter(s) {arg_names}; possible missing interpolation"
                        )
                if wants_string:
                    for r in returns:
                        out["issues"].extend(_quoted_command_lines(r.value))
    elif wants_return:
        has_return = any(isinstance(n, ast.Return) and n.value is not None for n in ast.walk(tree))
        if funcs and not has_return:
            out["issues"].append("function has no return value")

    for m in markers:
        if m and m not in text:
            out["issues"].append(f"missing marker: {m}")

    out["ok"] = len(out["issues"]) == 0
    return out


def check_file(path: Path, task: str, markers: list[str]) -> dict:
    text = path.read_text(encoding="utf-8", errors="ignore") if path.exists() else ""
    return check_source(text, task, markers, name=str(path))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--task", required=True)
    ap.add_argument("--marker", action="append", default=[])
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    res = check_file(Path(args.file), args.task, args.marker)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        status = "OK" if res["ok"] else "FAIL"
        print(status)
        for i in res["issues"]:
            print(f"- {i}")
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
