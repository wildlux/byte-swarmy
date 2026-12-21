# -*- coding: utf-8 -*-
"""Costanti/helper puri per CORE.tools (divide et impera)."""

from __future__ import annotations

import inspect
import os
import re
import uuid

# I modelli 1.5B a volte scrivono il *nome* dell'azione o un segnaposto
# al posto del contenuto ("delete", "docstring_added", "code...").
# Su un file esistente questo lo distrugge: meglio rifiutare e chiedere
# il contenuto vero. Solo token corti, mai codice reale multi-riga.
_PLACEHOLDER_CONTENT = frozenset({
    "delete", "write", "patch", "none", "docstring",
    "docstring_added", "new_content", "code...", "a docstring",
})
_PLACEHOLDER_RE = re.compile(
    r"^(?:[A-Za-z_][\w.-]*\.[A-Za-z0-9]{1,8}|[A-Za-z_]\w*_added|"
    r"new_content|code\.\.\.)$",
    re.IGNORECASE,
)
# Un singolo identificatore (senza operatori/spazi/newline) al posto del
# contenuto è quasi sempre il nome dell'azione, non codice.
_SINGLE_IDENT_RE = re.compile(r"^[A-Za-z_]\w*$")

# Frasi segnaposto copiate dai template/prompt: possono stare in un file
# .py lungo (quindi sfuggire al check "token corto") e far passare per
# buono uno stub GUI. Mai codice reale.
_PLACEHOLDER_PHRASES = (
    "template completo",
    "contenuto completo del template",
    "sostituisci solo",
    "placeholder sostituiti",
    "your code here",
)


def _as_bool(value) -> bool:
    """Flag dei tool passati anche come stringa ('true'/'false')."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {
            "1", "true", "yes", "y", "si", "sì", "on",
        }
    return bool(value)



def _api_signature_line(obj, sym: str, strict: bool) -> str:
    """Firma via inspect; costante reale come valore; strict blocca i callabili.

    Solleva ValueError con il messaggio di blocco se la firma di un callabile
    non è introspettabile (nessun simbolo inventato passa il gate strict).
    """
    try:
        return f"  signature: {sym}{inspect.signature(obj)}"
    except (TypeError, ValueError):
        if strict and callable(obj):
            raise ValueError(f"signature of '{sym}' cannot be introspected") from None
        if strict:
            return f"  constant: {sym} = {str(obj)[:120]}"
        return "  signature: (not available)"

def _looks_like_placeholder_content(content: str,
                                     existing: str = "") -> bool:
    text = str(content or "").strip()
    if not text or "\n" in text or len(text) > 80:
        return False
    if text.lower() in _PLACEHOLDER_CONTENT or _PLACEHOLDER_RE.match(text):
        return True
    # Un singolo identificatore è sospetto solo se cancella codice vero:
    # un file nuovo/banale può legittimamente contenere `y` o `x`.
    if _SINGLE_IDENT_RE.match(text):
        old = str(existing or "")
        return any(tok in old for tok in ("def ", "class ", "import "))
    return False


def _tmp_name(base: str, suffix: str = "") -> str:
    """Nome temp file unguibile: pid + UUID per evitare collisioni fra
    worker concorrenti nello stesso processo (stesso pid → stesso nome)."""
    return f".{base}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp{suffix}"


# 🆕 Cycle 79: file di infrastruttura critica. Il worker NON può
# sovrascriverli/cancellarli con write_file/delete_file/move_file:
# il danno a requirements.txt (203 righe → 9 byte) è avvenuto perché
# la gate precedente non li copriva. patch_code resta permesso (edit
# mirati: es. aggiungere una dipendenza). La lista è di basename:
# vale per qualunque percorso dentro project/.
PROTECTED_FILES = frozenset({
    "requirements.txt", "requirements-dev.txt", "requirements-test.txt",
    "requirements_gui.txt", "requirements_re.txt",
    "pyproject.toml", "setup.py", "setup.cfg", "tox.ini", "pipfile",
    "pipfile.lock", "poetry.lock",
    ".gitignore", ".gitattributes",
    "makefile", "cmakelists.txt",
    "package.json", "package-lock.json", "yarn.lock", "pnpm-lock.yaml",
    "cargo.toml", "go.mod", "go.sum",
    "dockerfile", "docker-compose.yml", "docker-compose.yaml",
    "config.toml", "config.yaml", "config.yml",
    "readme.md", "license", "license.md",
})

# 🆕 Cycle 80: cartelle di riferimento curate — il worker NON può
# sovrascriverle (sono "salva culo" per ridurre le allucinazioni).
PROTECTED_PATH_PREFIXES = ("gui/refs/", "skills/", ".opencode/skill/")


# File che non devono mai finire nell'output di grep/search.
GREP_EXCLUDES = (
    "--exclude=.env",
    "--exclude=.env.*",
    "--exclude=*.pem",
    "--exclude=*.key",
    "--exclude=*.p12",
    "--exclude=id_rsa",
    "--exclude=id_rsa.*",
    "--exclude=id_ed25519",
    "--exclude=id_ed25519.*",
    "--exclude=.git-credentials",
    "--exclude=.netrc",
    "--exclude-dir=.git",
    "--exclude-dir=.ssh",
    "--exclude-dir=.gnupg",
)

TRUNCATED = "\n...[output truncated]...\n"

# Branch che i worker non possono cancellare.
PROTECTED_BRANCHES = frozenset({"main", "master", "develop", "trunk"})


TOOL_SIGNATURES = {
    "read_file": "read_file(path) -> str: reads a file inside project/",
    "read_document": "read_document(path) -> str: reads a document (.txt/.md/.py/.pdf via pdftotext) and returns the extracted text (truncated)",
    "list_refs": "list_refs() -> str: lists available cheat sheets in GUI/refs/ (PyQt6, ToolSet API, debt ledger). Read them with read_file to reduce hallucinations.",
    "api_lookup": "api_lookup(module, symbol='', strict=False) -> str: real signature via introspection; strict=True blocks when it cannot be verified.",
    "read_file_slice": "read_file_slice(path, start_line, end_line) -> str: reads max 200 lines of a large file (1-based lines)",
    "write_file": "write_file(path, content) -> str: atomically writes inside project/",
    "patch_code": "patch_code(path, old_text, new_text) -> str: replaces a text portion in a file",
    "edit_file": "edit_file(path, old, new, replace_all=False, dry_run=False) -> str: atomic text edit; dry_run returns the diff preview",
    "edit_multi": "edit_multi(edits, dry_run=False) -> str: atomic multi-file/multi-hunk edit with snapshot+rollback; each edit is {path, old, new} or {path, start, end, new} (1-based lines)",
    "edit_range": "edit_range(path, start, end, new_text, dry_run=False) -> str: replaces a 1-based inclusive line range with new_text",
    "apply_patch": "apply_patch(edits, dry_run=False) -> str: atomic multi-file edit (alias of edit_multi)",
    "show_symbol": "show_symbol(path, name) -> str: shows only the requested function/class block",
    "add_docstring": "add_docstring(path, function_name, docstring) -> str: inserts a docstring into a function (deterministic)",
    "verify_file_contains": "verify_file_contains(path, marker) -> bool/str: checks whether the file contains the marker",
    "delete_file": "delete_file(path) -> str: deletes a single file inside project/",
    "move_file": "move_file(path, new_path) -> str: renames or moves a file inside project/ (no overwrite)",
    "list_files": "list_files(path='.', pattern='*') -> str: lists files and folders (glob, e.g. '*.py')",
    "find_files": "find_files(pattern='*', path='.', max_results=200) -> str: finds files by name/glob recursively",
    "analyze_project": "analyze_project() -> str: returns the project map of classes and functions",
    "find_references": "find_references(symbol) -> str: finds all occurrences of a function/variable",
    "list_symbols": "list_symbols(path='', query='', limit=50) -> str: lists symbols/defs in a file or project",
    "open_symbol": "open_symbol(name, path='') -> str: opens a symbol definition by name",
    "run_tests": "run_tests(target='') -> str: runs targeted tests (file/test name) or suite subset",
    "diagnose_file": "diagnose_file(path) -> str: quick diagnostics for a file (syntax/import/lint hints)",
    "lint_code": "lint_code(path) -> str: checks syntax and style errors in a file",
    "rename_symbol": "rename_symbol(old, new, apply=False) -> str: diff preview; apply=True writes with a snapshot",
    "restore_snapshot": "restore_snapshot(id) -> str: restores the files of a previous rename (rollback)",
    "spawn_subagent": "spawn_subagent(model_key, task) -> str: creates a child (max depth 1, max 4); does NOT run an LLM",
    "retrieve_similar_task": "retrieve_similar_task(query, k=3) -> str: retrieves similar closed tasks from corpus/queue (TF-IDF, zero LLM); not called automatically",
    "get_subagent_report": "get_subagent_report(agent_id) -> str: runs (if pending) and returns the child report",
    "list_subagents": "list_subagents() -> str: lists subagents with status and model",
    "analyze_complexity": "analyze_complexity(path) -> str: estimates the complexity of a file",
    "get_call_graph": "get_call_graph(symbol) -> str: maps who calls the function/class",
    "find_dead_code": "find_dead_code(path='.') -> str: READ-ONLY report of unreferenced functions/classes/imports (deletes nothing)",
    "extract_method": "extract_method(path, old_block, name, body) -> str: extracts a block into a new function",
    "run_bash": "run_bash(cmd) -> str: ONE simple command, no pipes/redirects",
    "run_bash_bg": "run_bash_bg(cmd, cwd='.') -> str: starts a bash command in background and returns process id",
    "bash_status": "bash_status(process_id) -> str: shows background process status",
    "bash_stop": "bash_stop(process_id) -> str: stops a background process",
    "bash_list": "bash_list() -> str: lists background processes",
    "bash_log": "bash_log(process_id, max_bytes=2000, offset=0) -> str: reads background process log",
    "git_commit": "git_commit(message) -> str: local git snapshot",
    "git_diff": "git_diff(rev='HEAD~1') -> str: local diff",
    "search": "search(pattern, file_glob='*') -> str: recursive grep in the project",
    "git_status": "git_status() -> str: repo status (modified/untracked)",
    "git_log": "git_log(n=10) -> str: last N commits",
    "git_branch": "git_branch(action='list|create|switch|delete', name='') -> str",
    "git_merge": "git_merge(branch) -> str: merge --no-ff local branch",
    "git_pull": "DISABLED for workers (use ./sync.sh as the real user)",
    "git_push": "DISABLED for workers (use ./sync.sh as the real user)",
    "git_remote": "git_remote(action='list') -> str (add/remove disabled)",
    "run_test_suite": "run_test_suite() -> str: runs the project tests",
    "list_tools": "list_tools() -> str: lists available tools with their signatures",
    "run_macro": "run_macro(steps_json) -> str: runs a skill/tool/mcp pipeline in sequence. steps_json: list of dicts {type, ...}.",
    "diary_llm": "diary_llm(task_id, content) -> str: appends an LLM diary entry for a task",
    "plan_read": "plan_read() -> str: reads the current agent plan/todo",
    "plan_update": "plan_update(items) -> str: updates agent plan/todo (list of strings or {text,status})",
    "plan_clear": "plan_clear() -> str: clears agent plan/todo",
    "web_fetch": "web_fetch(url, max_bytes=20000) -> str: fetches an http/https URL (disabled by default)",
    "web_search": "web_search(query, max_results=5) -> str: web search (disabled by default)",
    "web_ingest": "web_ingest(url, query='', title='', max_bytes=20000) -> str: fetch+save web source into local RAG DB",
    "web_sources": "web_sources(limit=20) -> str: lists saved web sources",
    "web_rag_search": "web_rag_search(query, limit=5) -> str: searches saved web sources locally",
    "action_template": "action_template(action,args,thought,done,result) -> str: returns a valid JSON action template",
}
