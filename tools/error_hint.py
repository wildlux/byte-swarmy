#!/usr/bin/env python3
"""Mappa errori/casistiche a skill+tool suggeriti (deterministico)."""
from __future__ import annotations
import argparse, json, re

RULES = [
    {
        "id": "syntax",
        "pattern": r"SyntaxError|invalid syntax|Syntax error in code",
        "skill": "json-guard / semantic-check",
        "tool": "python3 -m py_compile <file>; python3 tools/semantic_check.py --file <file> --task \"...\" --json",
        "why": "Errore sintassi: valida prima il codice/JSON, poi ricontrolla la semantica.",
    },
    {
        "id": "missing_return_or_semantic",
        "pattern": r"return does not use parameter|has no return|missing function|niente print/pass|funzione diversa",
        "skill": "semantic-check",
        "tool": "python3 tools/semantic_check.py --file <file> --task \"...\" --marker <marker> --json",
        "why": "Contratto task non rispettato: nome funzione/return/interpolazione.",
    },
    {
        "id": "json_malformed",
        "pattern": r"JSONDecodeError|invalid json|trailing comma|Expecting property name|Unterminated string",
        "skill": "json-guard",
        "tool": "python3 -c \"import json,sys; json.load(open(sys.argv[1])); print('OK')\" <file.json>",
        "why": "JSON malformato: riscrivi un solo oggetto JSON valido.",
    },
    {
        "id": "import_undefined",
        "pattern": r"undefined name|ImportError|ModuleNotFoundError|unresolved identifier|import-check",
        "skill": "static-analyzer",
        "tool": "python3 -m pyflakes <file>",
        "why": "Nome/import mancante: controlla import e identificatori reali.",
    },
    {
        "id": "marker_missing",
        "pattern": r"marker .* missing|marker .* assente|required marker",
        "skill": "semantic-check",
        "tool": "python3 tools/semantic_check.py --file <file> --task \"...\" --marker <marker> --json",
        "why": "Marker richiesto assente: inserisci il marker richiesto nel file giusto.",
    },
]


def suggest(error_text: str) -> dict:
    text = error_text or ""
    matches = []
    for r in RULES:
        if re.search(r["pattern"], text, re.IGNORECASE):
            matches.append({"casistica": r["id"], "skill": r["skill"], "tool": r["tool"], "why": r["why"]})
    return {"error": text[:500], "matches": matches}


def list_rules() -> list[dict]:
    return [{"casistica": r["id"], "pattern": r["pattern"], "skill": r["skill"], "tool": r["tool"], "why": r["why"]} for r in RULES]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--error", help="Testo errore/log da classificare")
    ap.add_argument("--list", action="store_true", help="Elenca casistiche supportate")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    if args.list:
        res = {"rules": list_rules()}
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            for r in res["rules"]:
                print(f"- {r['casistica']}: {r['skill']} | {r['tool']}")
        return 0
    if not args.error:
        ap.error("--error è richiesto (o usa --list)")
    res = suggest(args.error)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        if not res["matches"]:
            print("NO_MATCH")
        for m in res["matches"]:
            print(f"- {m['casistica']}: skill={m['skill']} | tool={m['tool']} | {m['why']}")
    return 0


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
