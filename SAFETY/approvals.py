"""Modello uniforme di approvazioni per azioni rischiose (punto 7).

Nessun LLM: decisioni deterministiche. La matrice L0/L1/L2 e' allineata a
`RAG/DOCS/SYSADMIN_RISK_MATRIX.md`.

- L0 read-only: osservazione, nessuna modifica.
- L1 reversibile/controllata: modifica piccola dentro project/ con guardrail.
- L2 rischio/irreversibile: richiede conferma umana esplicita.

Il modulo classifica sia comandi bash sia azioni tool. Per le azioni L2 il
ToolSet registra una richiesta di approvazione in `state/pending_approvals.json`
e rifiuta l'esecuzione finche' non esiste un'approvazione esplicita con lo
stesso fingerprint.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any

L0 = "L0"
L1 = "L1"
L2 = "L2"
LEVELS = (L0, L1, L2)

# Path critici (allineati a SAFETY/risk_classifier.py).
CRITICAL_PATH_PREFIXES = ("SAFETY/", "CORE/sandbox.py", "CORE/tools.py", "CONFIG/")

# Comandi bash L2 (distruttivi/irreversibili o impatto ampio).
_BASH_L2_RULES: list[tuple[str, str]] = [
    (r"\brm\s+-[^\n]*[rRf]|\brm\s+--recursive\b", "rm ricorsivo/forzato"),
    (r"\b(mkfs\w*|wipefs|dd)\b", "filesystem/disk distruttivo"),
    (r"\b(shutdown|reboot|poweroff|halt|init\s+[06])\b", "power/reboot"),
    (r"\b(iptables\s+-F|nft\s+flush)\b", "flush firewall"),
    (r"\b(chmod|chown)\s+-R\s+/(\s|$)", "permessi ricorsivi su root path"),
    (r":\(\)\s*\{", "fork bomb"),
    (r"\b(git\s+push\b)", "push remoto (richiede azione umana)"),
    (r"\b(curl|wget|ssh|scp|nc|ncat|netcat)\b", "rete/remoto"),
]
_BASH_L2_RE = [(re.compile(p, re.IGNORECASE), label) for p, label in _BASH_L2_RULES]

# Tool considerati read-only (L0) quando usati normalmente.
_READ_ONLY_TOOLS = {
    "read_file", "read_file_slice", "read_document", "list_files", "search",
    "analyze_project", "find_references", "api_lookup", "list_refs",
    "analyze_complexity", "get_call_graph", "find_dead_code", "list_tools",
    "show_symbol", "verify_file_contains", "plan_read", "diagnose_file",
    "git_status", "git_diff", "git_log", "git_branch", "web_fetch", "web_search",
    "bash_status", "bash_logs",
    "list_subagents", "get_subagent_report", "retrieve_similar_task",
}

# Tool con effetto scrivente ma controllato dentro project/ (L1).
_WRITE_TOOLS = {
    "write_file", "patch_code", "edit_file", "edit_multi", "edit_range",
    "add_docstring", "extract_method", "rename_symbol", "mkdir", "run_bash",
    "run_bash_bg", "git_commit", "git_add", "git_merge", "plan_update",
}

# Tool distruttivi/irreversibili o ad alto impatto (L2 di default).
_DANGEROUS_TOOLS = {
    "delete_file", "move_file", "restore_snapshot", "bash_stop",
}


def _norm_path(value: Any) -> str:
    return str(value or "").replace("\\", "/").strip()


def is_critical_path(path: Any) -> bool:
    p = _norm_path(path)
    if not p:
        return False
    for pref in CRITICAL_PATH_PREFIXES:
        if pref.endswith("/"):
            if p == pref[:-1] or p.startswith(pref):
                return True
        elif p == pref:
            return True
    return False


def normalize_bash_for_policy(cmd: str) -> str:
    """Normalizza quoting/escape per il match policy (best-effort)."""
    text = str(cmd or "")
    # rimuove backslash-escaping semplice (es. rm\ -rf)
    text = re.sub(r"\\(.)", r"\1", text)
    # comprime whitespace
    return " ".join(text.split())


def classify_bash_command(cmd: str) -> dict:
    """Classifica un comando bash secondo L0/L1/L2."""
    raw = str(cmd or "")
    norm = normalize_bash_for_policy(raw)
    for rx, label in _BASH_L2_RE:
        if rx.search(norm) or rx.search(raw):
            return {
                "level": L2,
                "label": label,
                "reason": f"{label} (L2): richiede conferma umana esplicita",
                "normalized": norm,
            }
    # Euristica L0: comandi puramente osservativi.
    head = (norm.strip().split() or [""])[0]
    if head in {"ls", "cat", "head", "tail", "wc", "grep", "find", "diff",
                "pwd", "echo", "stat", "du", "df", "id", "whoami", "date",
                "uname", "ps", "env", "printenv"}:
        return {"level": L0, "label": "read_only", "reason": "comando read-only (L0)",
                "normalized": norm}
    if head == "git":
        sub = (norm.strip().split() + [""])[1]
        if sub in {"status", "diff", "log", "show", "branch", "rev-parse"}:
            return {"level": L0, "label": "git_read_only",
                    "reason": "git read-only (L0)", "normalized": norm}
    return {"level": L1, "label": "controlled", "reason": "comando controllato (L1)",
            "normalized": norm}


def _paths_from_action(name: str, args: list | tuple) -> list[str]:
    out: list[str] = []
    a = list(args or [])
    if name in {"write_file", "patch_code", "edit_file", "read_file", "read_document",
                "delete_file", "list_files", "analyze_complexity", "get_call_graph",
                "add_docstring", "show_symbol", "verify_file_contains", "diagnose_file",
                "read_file_slice", "extract_method"}:
        if a:
            out.append(_norm_path(a[0]))
    if name == "move_file" and len(a) >= 2:
        out.extend([_norm_path(a[0]), _norm_path(a[1])])
    if name == "edit_range" and a:
        out.append(_norm_path(a[0]))
    if name == "edit_multi" and a:
        raw = a[0]
        if isinstance(raw, dict):
            raw = raw.get("edits", [raw])
        if isinstance(raw, list):
            for item in raw:
                if isinstance(item, dict) and item.get("path"):
                    out.append(_norm_path(item["path"]))
    return [p for p in out if p]


def classify_tool_action(name: str, args: list | tuple = ()) -> dict:
    """Classifica un'azione tool secondo L0/L1/L2 (uniforme)."""
    tool = str(name or "")
    paths = _paths_from_action(tool, args)
    crit = [p for p in paths if is_critical_path(p)]

    if tool in _READ_ONLY_TOOLS:
        level = L0
        reason = "tool read-only (L0)"
    elif tool in _DANGEROUS_TOOLS:
        if crit:
            level = L2
            reason = f"azione distruttiva su path critico ({crit[0]}) (L2)"
        elif tool == "delete_file":
            level = L1
            reason = "delete_file su file di progetto (L1, reversibile via git/snapshot)"
        elif tool == "move_file":
            level = L1
            reason = "move_file dentro project/ (L1)"
        elif tool == "restore_snapshot":
            level = L1
            reason = "restore_snapshot su file tracciati (L1, reversibile)"
        else:
            level = L1
            reason = f"{tool} controllato (L1)"
    elif tool in _WRITE_TOOLS:
        if crit:
            # Modifica su path critico: rischio alto, ma il gate task-level
            # (risk_classifier/orchestrator) gestisce l'approvazione del task.
            # Qui lo classifichiamo L1 "controllato+sensibile" per non bloccare
            # task già approvati; il task gate resta la fonte per l'escalation.
            level = L1
            reason = f"modifica controllata su path critico ({crit[0]}) (L1, gate task-level)"
        else:
            level = L1
            reason = "modifica controllata dentro project/ (L1)"
    else:
        # default conservativo ma non bloccante per tool ignoti interni
        level = L1
        reason = f"tool non classificato esplicitamente ({tool}) -> L1"

    # run_bash / run_bash_bg: eredita la classificazione del comando.
    if tool in {"run_bash", "run_bash_bg"} and args:
        bash = classify_bash_command(str(args[0]))
        level = bash["level"]
        reason = bash["reason"]
        return {
            "level": level,
            "tool": tool,
            "reason": reason,
            "requires_human": requires_human(level),
            "paths": paths,
            "critical_paths": crit,
            "bash": bash,
        }

    return {
        "level": level,
        "tool": tool,
        "reason": reason,
        "requires_human": requires_human(level),
        "paths": paths,
        "critical_paths": crit,
    }


def requires_human(level: str) -> bool:
    return str(level) == L2


def action_fingerprint(name: str, args: list | tuple = (), project_root: str | Path | None = None) -> str:
    """Fingerprint univoco per l'autorizzazione.

    Include project_root per rendere il fingerprint dipendente dal progetto,
    impedendo il riutilizzo di approvazioni tra istanze diverse.
    """
    payload = json.dumps(
        {"tool": str(name), "args": list(args or []), "project_root": str(project_root or "")},
        ensure_ascii=False, sort_keys=True, default=str
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


# ---- approval store (file JSON, best-effort/atomico) -----------------------

def _store_path(project_root: str | Path) -> Path:
    # Registry approvals spostato fuori project/ per isolamento sicuro.
    # Nuova posizione privata nella home dell'utente, con permessi restrittivi.
    return Path.home() / ".local" / "share" / "byte-swarmy" / "approvals" / "tool_approvals.json"


def _load_store(path: Path) -> dict:
    if not path.exists():
        return {"pending": {}, "approved": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("pending", {})
            data.setdefault("approved", {})
            return data
    except Exception:
        pass
    return {"pending": {}, "approved": {}}


def _save_store(path: Path, data: dict, chmod: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
    if chmod is not None:
        os.chmod(str(path), chmod)


def request_approval(project_root: str | Path, *, tool: str, args: list | tuple,
                     decision: dict) -> dict:
    path = _store_path(project_root)
    data = _load_store(path)
    fp = action_fingerprint(tool, args, project_root=project_root)
    now = time.time()
    # Scadenza: 24 ore dalla creazione per default
    expire_at = now + 24 * 3600
    rec = data["pending"].get(fp) or {}
    rec.update({
        "id": fp,
        "tool": str(tool),
        "args": list(args or []),
        "level": decision.get("level", L2),
        "reason": decision.get("reason", ""),
        "status": "pending",
        "created_at": rec.get("created_at", now),
        "updated_at": now,
        "project_root": str(project_root),
        "expire_at": expire_at,
        "consumed": False,
    })
    data["pending"][fp] = rec
    # se già approvato, non sporcare pending
    if fp in data.get("approved", {}):
        rec["status"] = "approved"
    _save_store(path, data, chmod=0o600)
    return rec


def is_approved(project_root: str | Path, *, tool: str, args: list | tuple) -> bool:
    path = _store_path(project_root)
    data = _load_store(path)
    fp = action_fingerprint(tool, args, project_root=project_root)
    rec = data.get("approved", {}).get(fp)
    if not isinstance(rec, dict):
        return False
    # Controllo scadenza
    if rec.get("expire_at") is not None and float(rec.get("expire_at", 0)) < time.time():
        return False
    # Controllo consumo monouso
    if rec.get("consumed", False):
        return False
    return rec.get("status") == "approved"


def approve(project_root: str | Path, request_id: str, *, actor: str = "human") -> dict:
    path = _store_path(project_root)
    data = _load_store(path)
    rid = str(request_id)
    rec = data.get("pending", {}).get(rid)
    if not rec:
        return {"ok": False, "error": f"approval request not found: {rid}"}
    rec = dict(rec)
    rec["status"] = "approved"
    rec["approved_at"] = time.time()
    rec["approved_by"] = actor
    rec["consumed"] = True  # Monouso: contrassegna come usato
    data.setdefault("approved", {})[rid] = rec
    pending = data.get("pending", {})
    if rid in pending:
        pending[rid]["status"] = "approved"
    _save_store(path, data)
    return {"ok": True, "request": rec}


def list_pending(project_root: str | Path) -> list[dict]:
    path = _store_path(project_root)
    data = _load_store(path)
    out = []
    for rec in data.get("pending", {}).values():
        if isinstance(rec, dict) and rec.get("status") == "pending":
            out.append(rec)
    out.sort(key=lambda r: float(r.get("created_at", 0)))
    return out


def format_approval_required(decision: dict, request: dict) -> str:
    rid = request.get("id", "?")
    level = decision.get("level", L2)
    reason = decision.get("reason", "azione rischiosa")
    tool = request.get("tool", "?")
    return (
        f"ERROR: APPROVAL_REQUIRED[{level}] {tool}: {reason}. "
        f"Request id={rid} (pending human approval). "
        f"An operator must approve it before retrying."
    )
