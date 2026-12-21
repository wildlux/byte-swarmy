"""
tools.py — ToolSet class

Tool minimi per agenti autonomi. Stato = file su disco.

Sicurezza (vedi security.py e sandbox.py):
- `run_bash` NON usa una shell: il comando viene tokenizzato e validato
  contro un'allowlist, poi eseguito con `shell=False` nella project root.
- Ogni sottoprocesso (comandi, git, grep) gira dentro bubblewrap: filesystem
  minimo, niente rete, niente home reale, PID/user/IPC namespace separati.
- Se bubblewrap non è disponibile il comando NON viene eseguito (fail closed).
- Ogni path dei tool è confinato in `project/` (niente path assoluti, `..`, `~`).
- `HOME` dei sottoprocessi è una directory volatile: `~/.ssh` è irraggiungibile.
- `git push`/`git pull`/`git remote add|remove` sono disabilitati per i worker.
- Limiti per processo: CPU, dimensione file, core dump, memoria.
- Ogni blocco viene registrato in `logs/security.log`.
"""

from __future__ import annotations

import difflib
import inspect
import io
import os
import re
import json
import resource
import tokenize
import shlex
import shutil
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Optional, Sequence

# Root del repo (tests/run_tests.py ecc.); indipendente da cwd.
# Nota: il worker NON lavora qui — project_root (config) è il suo workspace.
BASE_DIR = Path(__file__).resolve().parent.parent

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

from CORE import advanced_edit
from CORE import sandbox

from SAFETY.security import (
    SecurityError,
    allowed_commands_text,
    is_sensitive_path,
    log_security_event,
    normalize_bash_argv,
    safe_project_path,
    validate_bash_command,
)
from SAFETY import approvals as approvals_policy
from CORE.ast_scanner import scanner as ast_scanner, detect_artifacts
from CORE.import_check import blocking, check_path, format_issues
from CORE.regex_controller import RegexController, DEFAULT_PATTERNS, validate_chars
from CORE.runtime_verifier import RuntimeVerifier
from CORE.tool_registry import TOOL_REGISTRY, register_tool, get_tool, list_tools

# Firme dei tool per i system prompt (worker e pannello Chat).
# Estratte a livello modulo così anche la GUI può elencarle senza
# istanziare un ToolSet (che richiede config e project_root).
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
    "show_symbol": "show_symbol(path, name) -> str: shows only the requested function/class block",
    "add_docstring": "add_docstring(path, function_name, docstring) -> str: inserts a docstring into a function (deterministic)",
    "verify_file_contains": "verify_file_contains(path, marker) -> bool/str: checks whether the file contains the marker",
    "delete_file": "delete_file(path) -> str: deletes a single file inside project/",
    "move_file": "move_file(path, new_path) -> str: renames or moves a file inside project/ (no overwrite)",
    "list_files": "list_files(path='.', pattern='*') -> str: lists files and folders (glob, e.g. '*.py')",
    "analyze_project": "analyze_project() -> str: returns the project map of classes and functions",
    "find_references": "find_references(symbol) -> str: finds all occurrences of a function/variable",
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
}

# Re-export storici: tests/test_reuse.py importa questi nomi da CORE.tools.
__all__ = [
    "ToolSet", "PROTECTED_FILES", "PROTECTED_BRANCHES", "TOOL_SIGNATURES",
    "TOOL_REGISTRY", "register_tool", "get_tool", "list_tools",
]

# Controllore regex riusabile: py_class / py_def sono già nei default
_REGEX = RegexController(DEFAULT_PATTERNS)


# Branch che i worker non possono cancellare.
PROTECTED_BRANCHES = frozenset({"main", "master", "develop", "trunk"})

# Directory escluse dal rename simbolico (generate/dati/ambienti).
_RENAME_SKIP_DIRS = frozenset({
    ".git", ".venv", "venv", "__pycache__", "data", "state",
    "node_modules", "build", "dist", ".pytest_cache", ".mypy_cache",
})


def _as_bool(value) -> bool:
    """Flag dei tool passati anche come stringa ('true'/'false')."""
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "si", "sì"}
    return bool(value)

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


class ToolSet:
    """Set di tool minimi per agenti autonomi. Stato = file su disco."""

    def __init__(self, config, logger):
        self.cfg = config
        self.log = logger
        self.project_root = Path(config["paths"]["project_root"]).resolve()
        self.worker = "worker"
        self.subagents = None  # registry iniettata dal Worker (CORE/subagent.py)
        self.skill_executor = None  # iniettato dal Worker (CORE/skill_executor.py)

        sec = config.get("security", {})
        self.max_output = int(sec.get("max_output_chars", 10_000))
        self.max_write_bytes = int(sec.get("max_file_size_write", 2_000_000))
        self.max_file_limit = int(sec.get("max_file_size_bytes", 50_000_000))
        self.max_memory_mb = int(sec.get("max_memory_mb", 1536))
        # M7: limita il disco consumato da project/ (saturazione in pochi
        # secondi con dd/yes non e visibile dal check periodico ogni 30s).
        self.max_project_mb = int(sec.get("project_disk_limit_mb", 2048))

        # 🆕 Cycle 56: runtime verification harness (smoke test sui file scritti).
        self.runtime = RuntimeVerifier(
            self.project_root, self.log,
            timeout_py=int(sec.get("timeout_py", 60)),
            timeout_test=int(sec.get("timeout_test", 180)),
            timeout_boot=int(sec.get("timeout_boot", 15)),
        )

        # P1-2: file .py toccati nel task corrente → gate import-check
        # (nomi indefiniti) eseguito a ogni scrittura e al `done`.
        self.touched_python: dict[str, str] = {}
        # Eval/opt-out: il worker sincronizza questo flag da
        # enable_test_generation. False = niente nudge a creare tests/.
        self.test_generation_enabled = True

        # Robustezza #2: snapshot pre-write (backup deterministico).
        self._backup_session_ts = int(time.time())
        self._backup_retention = int(
            (self.cfg.get("backup") or {}).get("retention_sessions", 5))

        # REGOLA 0 — la difesa è sempre attiva.
        # `security.enabled` esiste solo per retrocompatibilità: qualunque
        # tentativo di disattivarlo (config, test, task injection) viene
        # ignorato e registrato. La policy non è delegata al LLM.
        flag = sec.get("enabled", True)
        if flag is False or str(flag).strip().lower() in {"0", "false", "no", "off"}:
            log_security_event(
                "security_disable_attempt",
                'config="[security] enabled=false" action="ignored"',
                "CRITICAL",
            )

    # ------------------------------------------------------------------
    # API pubblica
    # ------------------------------------------------------------------

    def set_worker(self, worker: str) -> None:
        """Imposta l'id usato nei log di sicurezza (single-thread)."""
        self.worker = worker or "worker"

    def set_subagents(self, registry) -> None:
        """Collega il registry dei subagent (senza chiamare l'LLM)."""
        self.subagents = registry

    # ------------------------------------------------------------------
    # P1-2 — gate import-check (nomi indefiniti = API allucinate)
    # ------------------------------------------------------------------
    def reset_touched(self) -> None:
        """Azzera i file tracciati: chiamato a inizio task dal worker."""
        self.touched_python.clear()

    def _track_python(self, path: str) -> str:
        """Registra un .py scritto e ritorna l'eventuale warning.

        Non blocca la scrittura: a metà task un file può citare un modulo
        che verrà creato dopo. Il blocco vero è sul `done` del worker
        (come il test-gate C78); qui il feedback è immediato per poter
        correggere subito.
        """
        if not str(path).endswith(".py"):
            return ""
        try:
            full = safe_project_path(path, self.project_root)
        except Exception:
            return ""
        self.touched_python[str(path)] = str(full)
        issues = blocking(check_path(full))
        if not issues:
            return ""
        # Log neutro: evita le stringhe contate dal pattern D4 nei log;
        # il warning resta nel valore di ritorno (visto dal modello) e il
        # gate reale e' pending_import_issues() su done.
        self.log.warning(
            f"import-check {path}: {len(issues)} unresolved identifier(s)")
        return ("IMPORT-CHECK WARNING: unresolved identifiers (the `done` will be "
                "rejected while they remain):\n"
                + format_issues(issues, limit=5))

    def pending_import_issues(self) -> dict[str, list]:
        """Ricalcola i nomi indefiniti sui .py toccati (solo esistenti).

        Ritorna {path_relativo: [Issue, ...]} solo per i file che ancora
        hanno errori bloccanti — quindi una patch successiva che li
        corregge fa sparire il blocco.
        """
        pending: dict[str, list] = {}
        for rel, full in self.touched_python.items():
            if not Path(full).exists():
                continue
            issues = blocking(check_path(full))
            if issues:
                pending[rel] = issues
        return pending

    # ------------------------------------------------------------------
    # Robustezza #2 — snapshot pre-write (backup deterministico)
    # ------------------------------------------------------------------
    def _snapshot_path(self, rel_path: str):
        """Path del backup per questo file/sessione, o None se non applicabile."""
        try:
            full = safe_project_path(rel_path, self.project_root)
        except Exception:
            return None
        if not full.exists() or not full.is_file():
            return None
        backups_root = Path(self.cfg["paths"].get("backups_dir", "./backups"))
        session_dir = backups_root / f"prewrite-{self._backup_session_ts}"
        dest = session_dir / rel_path
        try:
            dest.resolve().relative_to(session_dir.resolve())
        except ValueError:
            return None
        return dest

    def snapshot_before_write(self, path: str) -> str:
        """Copia il file corrente in backups/prewrite-<ts>/<relpath>.

        Chiamato prima di ogni scrittura sovrascrivente. Fail-open: se il
        backup fallisce, la scrittura procede (il backup è una rete, non
        un gate). Ritorna il path del backup o '' se non applicabile.
        """
        dest = self._snapshot_path(path)
        if dest is None:
            return ""
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(safe_project_path(path, self.project_root), dest)
            self._prune_prewrite_backups()
            return str(dest)
        except Exception as e:
            self.log.warning(f"snapshot pre-write fallito per {path}: {e}")
            return ""

    def restore_from_backup(self, path: str, session_ts: int | None = None) -> str:
        """Ripristina un file dal backup pre-write.

        session_ts: timestamp della sessione (default: quella corrente).
        Ritorna 'OK: ...' o 'ERROR: ...'.
        """
        ts = session_ts if session_ts is not None else self._backup_session_ts
        try:
            full = safe_project_path(path, self.project_root)
        except Exception as e:
            return f"ERROR: {e}"
        backups_root = Path(self.cfg["paths"].get("backups_dir", "./backups"))
        src = backups_root / f"prewrite-{ts}" / path
        if not src.exists() or not src.is_file():
            return f"ERROR: backup not found for {path} (session {ts})"
        try:
            full.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, full)
            return f"OK: restored {path} from prewrite-{ts} backup"
        except Exception as e:
            return f"ERROR: restore failed: {e}"

    def _prune_prewrite_backups(self) -> None:
        backups_root = Path(self.cfg["paths"].get("backups_dir", "./backups"))
        if not backups_root.exists():
            return
        sessions = sorted(backups_root.glob("prewrite-*"),
                          key=lambda p: p.name)
        keep = max(1, self._backup_retention)
        for old in sessions[:-keep]:
            try:
                shutil.rmtree(old)
            except Exception:
                pass

    def retrieve_similar_task(self, query: str, k: int = 3) -> str:
        """Fase F: retrieval TF-IDF di task gia' chiusi con soluzione.

        Costruisce l'indice dal corpus di feedback (output completi) e,
        in fallback, da queue.db (result troncati). Ritorna i top-k
        simili formattati per l'iniezione nel prompt. Zero LLM.
        """
        try:
            from CORE import retrieval as _ret
            state_dir = self.cfg["paths"].get("state_dir", "./state")
            tasks_dir = self.cfg["paths"].get("tasks_dir", "./tasks")
            r = _ret.build_from_corpus(state_dir)
            if not r.tasks:
                r = _ret.build_from_queue_db(tasks_dir=tasks_dir,
                                            state_dir=state_dir)
            results = r.retrieve(query, k=max(1, int(k)))
            return r.format_results(results)
        except Exception as e:
            self.log.warning(f"retrieve_similar_task fallito: {e}")
            return f"ERROR: retrieval failed: {e}"

    # ----- subagent: creazione/rendicontazione figli (no LLM in spawn) -----
    def spawn_subagent(self, model_key: str, task: str) -> str:
        """Crea un subagent con ruolo modello esistente. Non lo esegue."""
        if self.subagents is None:
            return "ERROR: subagent registry not initialized."
        return self.subagents.spawn(
            self.worker, model_key, task,
            depth=getattr(self, "subagent_depth", 0))

    def get_subagent_report(self, agent_id: str) -> str:
        """Report del figlio; se pending applica i gate e lo esegue."""
        if self.subagents is None:
            return "ERROR: subagent registry not initialized."
        return self.subagents.get_report(agent_id)

    def list_subagents(self) -> str:
        """Elenco dei figli creati in questa sessione."""
        if self.subagents is None:
            return "ERROR: subagent registry not initialized."
        return self.subagents.list_agents()

    # ----- plan/todo (persistente, per agent) -----
    def _plan_path(self) -> Path:
        state = Path(self.cfg.get("paths", {}).get("state_dir", "state"))
        return state / "agent_plan.json"

    def plan_read(self) -> str:
        """Legge il piano/todo corrente dell'agente."""
        p = self._plan_path()
        if not p.exists():
            return "PLAN: empty"
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            items = data.get("items", []) if isinstance(data, dict) else []
            if not items:
                return "PLAN: empty"
            lines = ["PLAN:"]
            for i, it in enumerate(items, 1):
                if isinstance(it, dict):
                    status = it.get("status", "todo")
                    text = it.get("text", "")
                else:
                    status, text = "todo", str(it)
                lines.append(f"{i}. [{status}] {text}")
            return "\n".join(lines)
        except Exception as e:
            return f"ERROR reading plan: {e}"

    def plan_update(self, items: list) -> str:
        """Aggiorna il piano/todo. items: lista di stringhe o {text,status}."""
        p = self._plan_path()
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            norm = []
            for it in (items or []):
                if isinstance(it, dict):
                    norm.append({
                        "text": str(it.get("text", ""))[:500],
                        "status": str(it.get("status", "todo"))[:30],
                    })
                else:
                    norm.append({"text": str(it)[:500], "status": "todo"})
            payload = {"updated_at": time.time(), "items": norm}
            p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            return self.plan_read()
        except Exception as e:
            return f"ERROR updating plan: {e}"

    def plan_clear(self) -> str:
        """Svuota il piano/todo agente."""
        p = self._plan_path()
        try:
            if p.exists():
                p.unlink()
            return "PLAN: cleared"
        except Exception as e:
            return f"ERROR clearing plan: {e}"

    def allowed_tools(self) -> set[str]:
        """Tool che il worker può realmente chiamare."""
        tools = {
            "read_file", "read_file_slice", "read_document", "write_file", "patch_code", "edit_file",
            "edit_multi", "edit_range", "apply_patch",
            "show_symbol", "add_docstring", "verify_file_contains",
            "delete_file", "move_file", "list_files", "find_files",
            "run_bash", "search",
            "analyze_project", "find_references", "lint_code", "list_symbols", "open_symbol",
            "rename_symbol", "restore_snapshot", "analyze_complexity",
            "get_call_graph", "find_dead_code", "extract_method",
            "git_commit", "git_diff", "git_status", "git_log",
            "git_branch", "git_merge", "git_pull", "git_push", "git_remote",
            "run_test_suite", "run_tests", "list_refs", "list_tools", "action_template", "diary_llm", "retrieve_similar_task",
            "api_lookup", "spawn_subagent", "get_subagent_report",
            "list_subagents",
            "run_macro", "plan_read", "plan_update", "plan_clear", "web_fetch", "web_search", "web_ingest", "web_sources", "web_rag_search", "diagnose_file",
            "run_bash_bg", "bash_status", "bash_stop", "bash_list", "bash_log",
        }
        try:
            from GUI.settings_store import get_usb_tools_enabled
            if get_usb_tools_enabled():
                tools.add("inspect_usb_devices")
                tools.add("capture_usb_traffic")
        except Exception:
            pass
        return tools

    # ----- 1. read_file -----
    def read_file(self, path: str) -> str:
        """Legge un file dal progetto. Rifiuta path fuori/sensibili e file grandi."""
        try:
            full = safe_project_path(path, self.project_root)
        except SecurityError as exc:
            self._audit("blocked_path", f'op=read path="{self._q(path)}" reason="{exc}"',
                        "WARNING")
            return f"ERROR: {exc}. You can only read files inside project/."

        if not full.exists():
            return f"ERROR: file not found: {path}"
        if full.is_dir():
            return f"ERROR: '{path}' is a directory. Use run_bash('ls {path}')."
        size = full.stat().st_size
        if size > self.cfg["routing"]["max_file_size_readable"]:
            return f"ERROR: file too large ({size} bytes). Read it in chunks with read_file_slice."
        try:
            return full.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            return f"ERROR reading {path}: {e}"

    # ----- 1b. read_document (testo/PDF/markdown -> estrazione + summary) -----
    def read_document(self, path: str) -> str:
        """Legge un documento di testo dal progetto.

        Supporta: .txt, .md, .py, .json, .csv, .log (testo diretto) e
        .pdf (via pdftotext se installato). Per i PDF restituisce il testo
        estratto (troncato a max_file_size_readable).
        """
        try:
            full = safe_project_path(path, self.project_root)
        except SecurityError as exc:
            self._audit("blocked_path",
                        'op=read_document path="%s" reason="%s"' % (self._q(path), exc),
                        "WARNING")
            return "ERROR: %s. You can only read files inside project/." % exc

        if not full.exists():
            return "ERROR: file not found: %s" % path
        if full.is_dir():
            return "ERROR: '%s' is a directory." % path

        suffix = full.suffix.lower()
        text_exts = {".txt", ".md", ".markdown", ".py", ".json", ".csv",
                     ".log", ".rst", ".yaml", ".yml", ".toml", ".ini",
                     ".cfg", ".html", ".xml"}
        try:
            if suffix == ".pdf":
                import shutil, subprocess
                if not shutil.which("pdftotext"):
                    return ("ERROR: pdftotext not installed. "
                            "Install poppler-utils (apt install poppler-utils).")
                proc = subprocess.run(
                    ["pdftotext", "-layout", str(full), "-"],
                    capture_output=True, text=True, timeout=60,
                )
                if proc.returncode != 0:
                    return "ERROR pdftotext: %s" % proc.stderr[:300]
                text = proc.stdout
            elif suffix in text_exts:
                text = full.read_text(encoding="utf-8", errors="replace")
            else:
                return ("ERROR: unsupported format '%s'. "
                        "Supported: %s, .pdf" % (suffix, ", ".join(sorted(text_exts))))
        except Exception as e:
            return "ERROR reading document %s: %s" % (path, e)

        size = len(text)
        if size > self.cfg["routing"]["max_file_size_readable"]:
            text = text[:self.cfg["routing"]["max_file_size_readable"]]
            text += "\n\n[... truncated to %d bytes]" % self.cfg["routing"]["max_file_size_readable"]
        return text

    # ----- 1c. list_refs — elenco dei cheat sheet in GUI/refs/ -----
    def list_refs(self) -> str:
        """Elenca i file di riferimento (cheat sheet) disponibili in
        GUI/refs/. Il worker puo' leggerli con read_file/read_document
        per ridurre le allucinazioni su API comuni."""
        try:
            refs_dir = safe_project_path("GUI/refs", self.project_root)
        except SecurityError as exc:
            return "ERROR: %s" % exc
        if not refs_dir.exists() or not refs_dir.is_dir():
            return "No refs available (GUI/refs/ folder missing)."
        files = sorted(p.name for p in refs_dir.iterdir()
                       if p.is_file() and p.suffix in (".md", ".txt", ".py"))
        if not files:
            return "No refs available."
        return "AVAILABLE REFS (read with read_file):\n" + "\n".join(
            "  - GUI/refs/%s" % f for f in files)

    # ----- api_lookup: introspezione runtime di un pacchetto installato -----
    def api_lookup(self, module: str, symbol: str = "",
                   strict: bool = False) -> str:
        """Introspezione runtime di un pacchetto installato (anti-allucinazione).

        Restituisce la firma + docstring di `symbol` in `module`, oppure
        l'elenco dei simbodo pubblici se `symbol` è vuoto. Funziona per
        qualsiasi pacchetto installato, incluse API nuove. Con `strict=True`
        import falliti, simboli assenti e firme non introspettabili di
        callabili bloccano la generazione; le costanti reali sono verificate
        come valori via getattr (nessun simbolo inventato passa).
        """
        import importlib
        strict = _as_bool(strict)

        def blocked(msg: str) -> str:
            if strict:
                return (f"ERROR: {msg} — API NOT VERIFIED (strict): "
                        "generation blocked.")
            return f"ERROR: {msg}"

        if not isinstance(module, str) or not module.strip():
            return blocked("module required (e.g. 'json', 'pathlib').")
        try:
            mod = importlib.import_module(module.strip())
        except Exception as e:
            return blocked(f"cannot import '{module}': {e}")

        if not symbol or not str(symbol).strip():
            if strict:
                return blocked(
                    "a public listing does not verify a signature: specify a symbol.")
            names = [n for n in dir(mod) if not n.startswith("_")]
            return ("PUBLIC SYMBOLS of %s (%d):\n" % (module, len(names)) +
                    ", ".join(names[:80]) +
                    ("\n... (truncated)" if len(names) > 80 else ""))

        sym = str(symbol).strip()
        # Supporta "module.sub" o "Class.method"
        obj = mod
        for part in sym.split("."):
            if not hasattr(obj, part):
                return blocked(
                    f"symbol '{sym}' not found in '{module}'. "
                    f"Use api_lookup('{module}') to list symbols.")
            obj = getattr(obj, part)

        lines = [f"{module}.{sym}"]
        try:
            lines.append(_api_signature_line(obj, sym, strict))
        except ValueError as e:
            return blocked(str(e))
        doc = inspect.getdoc(obj)
        if doc:
            lines.append("  doc: " + doc.splitlines()[0][:200])
        if strict:
            lines.append(f"  status: VERIFIED via inspect on {module}")
        return "\n".join(lines)

    # ----- 2. write_file (transazionale: tmp nella stessa dir, poi rename) -----
    def write_file(self, path: str, content: str, _allow_protected_edit: bool = False) -> str:
        """Scrive in modo atomico dentro project/. Rifiuta path non sicuri.
        Inoltre, l'AST Scanner blocca l'esecuzione di codice pericoloso.
        """
        if not isinstance(content, str):
            content = str(content)
        gate = self._approval_gate("write_file", [path, content])
        if gate:
            return gate

        # Placeholder noti ("delete", "docstring_added", "code..."): rifiuta
        # prima dell'AST, perché "code..." non è nemmeno sintassi Python.
        if (str(content).strip().lower() in _PLACEHOLDER_CONTENT):
            self._audit("blocked_placeholder_content",
                        f'path="{self._q(path)}"', "CRITICAL")
            return ("ERROR: write_file blocked: the content looks like a "
                    "placeholder, not code. Read the file with read_file and "
                    "write the complete content, or use patch_code / "
                    "add_docstring for a targeted change.")

        # Frasi segnaposto copiate da template/prompt dentro file .py lunghi.
        # Non sono codice: se passano, il marker GUI risulta presente senza
        # che l'app funzioni (successo falso nell'eval).
        if str(path).endswith(".py"):
            _low = str(content).lower()
            _phrase = next((p for p in _PLACEHOLDER_PHRASES
                            if p in _low), "")
            if _phrase:
                self._audit("blocked_placeholder_phrase",
                            f'path="{self._q(path)}" phrase="{self._q(_phrase)}"',
                            "CRITICAL")
                return ("ERROR: write_file blocked: the content contains the "
                        f"placeholder phrase '{_phrase}', not real code. "
                        "Write the complete .py file (no template to "
                        "fill in) or use patch_code / add_docstring.")

        # DETERMINISTIC SECURITY CHECK (AST)
        # Prima di scrivere, analizziamo se il contenuto è codice Python
        # e se contiene chiamate vietate.
        if path.endswith(".py"):
            safe, reason = ast_scanner.scan(content)
            if not safe:
                self._audit("blocked_ast", f'path="{self._q(path)}" reason="{self._q(reason)}"',
                            "CRITICAL")
                return f"ERROR: Security Violation. The code contains forbidden elements: {reason}."

        # Gate anti-corruzione (todo 9c/M1): artefatti di escape su QUALSIASI
        # file di testo (il bug più costoso del progetto colpiva anche .py/.md).
        if detect_artifacts(content):
            self._audit("blocked_escape_artifact",
                        f'path="{self._q(path)}"', "CRITICAL")
            return ("ERROR: write_file rejected: the content contains escape "
                "artifacts (e.g. \\\" at line start). Do NOT use patch_code "
                "to fix it: rewrite the whole clean file with write_file.")
        if len(content) > self.max_write_bytes:
            return (f"ERROR: content too large ({len(content)} bytes, "
                    f"max {self.max_write_bytes}). Write smaller files.")
        try:
            full = safe_project_path(path, self.project_root, for_write=True)
        except SecurityError as exc:
            self._audit("blocked_path", f'op=write path="{self._q(path)}" reason="{exc}"',
                        "WARNING")
            return (f"ERROR: {exc}. Write only inside project/ "
                    f"(e.g. 'project/main.py').")

        # 🆕 Cycle 80: cartelle di riferimento curate — mai sovrascrivibili.
        norm = path.replace("\\", "/").lower().lstrip("./")
        if any(norm.startswith(p) for p in PROTECTED_PATH_PREFIXES):
            self._audit("blocked_protected_ref",
                        f'path="{self._q(path)}"', "CRITICAL")
            return ("ERROR: write_file blocked: '%s' is inside a curated "
                    "reference folder (GUI/refs, SKILLS, .opencode/skill). "
                    "Refs are read-only." % path)

        # Anti-regressione (S6/B): blocca overwrite distruttivo di file .py.
        # Se il file esistente ha almeno una def/class con corpo reale e il nuovo
        # contenuto NON ha nessuna def/class con corpo reale (import/stub/pass),
        # rifiuta. Permette stub iniziale -> implementazione reale e reale -> reale.
        if str(path).endswith('.py') and str(content).strip().lower() not in _PLACEHOLDER_CONTENT:
            try:
                import ast as _ast

                def _real_defs(tree):
                    out = []
                    for n in tree.body:
                        if isinstance(n, _ast.ClassDef):
                            out.append(n.name); continue
                        if not isinstance(n, (_ast.FunctionDef, _ast.AsyncFunctionDef)):
                            continue
                        body = list(n.body)
                        if (body and isinstance(body[0], _ast.Expr) and isinstance(getattr(body[0], 'value', None), _ast.Constant) and isinstance(body[0].value.value, str)):
                            body = body[1:]
                        trivial = (len(body) == 0) or all(
                            isinstance(b, _ast.Pass) or
                            (isinstance(b, _ast.Expr) and isinstance(getattr(b, 'value', None), _ast.Constant) and b.value.value is Ellipsis)
                            for b in body
                        )
                        if not trivial:
                            out.append(n.name)
                    return out

                try:
                    new_tree = _ast.parse(content)
                    new_real = _real_defs(new_tree)
                except Exception:
                    new_tree = None
                    new_real = None  # syntax invalid: handled elsewhere

                if new_tree is not None and new_real is not None and len(new_real) == 0:
                    has_code_intent = any(isinstance(n, (_ast.Import, _ast.ImportFrom, _ast.FunctionDef, _ast.AsyncFunctionDef, _ast.ClassDef)) for n in new_tree.body)
                    if has_code_intent:
                        full_for_check = safe_project_path(path, self.project_root, for_write=False)
                        if full_for_check.exists():
                            try:
                                old_real = _real_defs(_ast.parse(full_for_check.read_text(encoding='utf-8', errors='ignore')))
                            except Exception:
                                old_real = []
                            if old_real:
                                self._audit("blocked_stub_overwrite",
                                            f'path="{self._q(path)}"', "CRITICAL")
                                return (
                                    "ERROR: write_file blocked: target file already contains real code; "
                                    "write_file cannot erase it with only imports/stub. "
                                    "Use patch_code for a targeted change, or write the complete file with the implementation. "
                                    "If the task is complete, answer done=true."
                                )
            except Exception:
                pass

        # 🆕 Cycle 79: file di infrastruttura critica — mai sovrascrivibili
        # con write_file (il danno a requirements.txt: 203 righe -> 9 byte).
        # patch_code resta permesso (edit mirati). delete_file/move_file
        # hanno la stessa guardia.
        if (not _allow_protected_edit
                and os.path.basename(path).lower() in PROTECTED_FILES
                and full.exists()):
            self._audit("blocked_protected_write",
                        f'path="{self._q(path)}"', "CRITICAL")
            return ("ERROR: write_file blocked: '%s' is a critical "
                    "infrastructure file (protected). Use edit_file/patch_code for "
                    "targeted changes, or edit the file manually." % path)

        # 🆕 Cycle 79: guardia anti-shrink sospetto. Se un file esistente
        # e' grande (>500 byte) e il nuovo contenuto e' <20% delle
        # dimensioni originali, blocca: e' il pattern esatto del danno
        # (requirements.txt 203 righe -> 9 byte, main.py 53 righe -> 1).
        try:
            if full.exists():
                old_size = full.stat().st_size
                if (old_size >= 500
                        and len(content) < max(50, old_size // 5)):
                    self._audit("blocked_suspicious_shrink",
                                f'path="{self._q(path)}" old={old_size} '
                                f'new={len(content)}', "CRITICAL")
                    return ("ERROR: write_file blocked: suspicious shrink "
                            "(%d bytes -> %d bytes, <20%% of the original). "
                            "If you really mean to reduce the file, use "
                            "patch_code or edit it manually." % (old_size, len(content)))
        except OSError:
            pass

        # Guardia anti-placeholder: se il file esiste e il "contenuto" è
        # solo il nome di un tool o un segnaposto, non sovrascrivere.
        _existing = ""
        if full.exists():
            try:
                _existing = full.read_text(
                    encoding="utf-8", errors="replace")[:2000]
            except OSError:
                _existing = ""
        if full.exists() and _looks_like_placeholder_content(
                content, _existing):
            self._audit("blocked_placeholder_content",
                        f'path="{self._q(path)}"', "CRITICAL")
            return ("ERROR: write_file blocked: the content looks like a "
                    "placeholder, not code. Read the file with read_file and "
                    "write the complete content, or use patch_code / "
                    "add_docstring for a targeted change.")

        # M7: quota disco — non permettere scritture con project/ già saturo.
        guard = self._disk_guard()
        if guard:
            return guard

        if full.exists() and full.is_dir():
            return f"ERROR: '{path}' is a directory."

        # Robustezza #2: snapshot pre-write (solo se il file esiste).
        self.snapshot_before_write(path)
        try:
            full.parent.mkdir(parents=True, exist_ok=True)
            tmp = full.parent / _tmp_name(full.name)
            tmp.write_text(content, encoding="utf-8")
            os.replace(tmp, full)
            # 🆕 Cycle 56: runtime verification smoke test sul file scritto.
            # Su fallimento: rollback (rimozione) + feedback specifico al worker
            # (che entra nel correction loop con questo errore, non un generico
            # "syntax error").
            verify_msg = self.runtime.verify_task_files([str(full)])
            if verify_msg.startswith("ERROR"):
                try:
                    full.unlink(missing_ok=True)
                except Exception:
                    pass
                self._audit("runtime_verify_failed",
                            f'path="{self._q(path)}" err="{self._q(verify_msg)}"',
                            "HIGH")
                log_security_event(
                    "runtime_verify_failed",
                    f'path="{self._q(path)}" err="{self._q(verify_msg)}"',
                    "HIGH", worker=self.worker,
                )
                self.log.warning(f"write_file runtime verify FAILED: {verify_msg}")
                return verify_msg
            self.log.debug(f"wrote {len(content)} bytes -> {path}")
            extra = self._track_python(path)
            msg = f"OK: wrote {len(content)} bytes to {path}"
            return f"{msg}\n{extra}" if extra else msg
        except Exception as e:
            try:
                tmp.unlink(missing_ok=True)  # type: ignore[possibly-undefined]
            except Exception:
                pass
            return f"ERROR writing {path}: {e}"

    # ----- 2b. edit_file (patch atomica old->new, riusa i gate di write_file) -----
    def edit_file(self, path: str, old_string: str, new_string: str,
                  replace_all: bool = False, dry_run: bool = False) -> str:
        """Sostituisce testo in un file esistente dentro project/ (atomico).

        - `old_string` deve comparire nel file; se compare più volte e
          `replace_all` è False, l'edit fallisce (chiedendo contesto più preciso).
        - `new_string` deve essere diverso da `old_string`.
        - La scrittura passa dagli stessi controlli di sicurezza di write_file.
        - Con `dry_run=True` ritorna il diff unificato senza modificare nulla.
        """
        if not isinstance(old_string, str) or not isinstance(new_string, str):
            return "ERROR: old_string and new_string must be strings"
        if old_string == new_string:
            return "ERROR: old_string and new_string must differ"
        if old_string == "":
            return "ERROR: old_string must not be empty"

        try:
            full = safe_project_path(path, self.project_root, for_write=False)
        except SecurityError as exc:
            self._audit("blocked_path", f'op=edit path="{self._q(path)}" reason="{exc}"',
                        "WARNING")
            return f"ERROR: {exc}. Edit only inside project/."

        if not full.exists() or not full.is_file():
            return f"ERROR: file not found: {path}"
        max_read = int(self.cfg.get("routing", {}).get("max_file_size_readable", 200000))
        if full.stat().st_size > max_read:
            return (f"ERROR: file too large to edit ({full.stat().st_size} bytes, "
                    f"max {max_read})")

        try:
            content = full.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            return f"ERROR reading {path}: {e}"

        count = content.count(old_string)
        if count == 0:
            preview = old_string[:120].replace("\n", "\\n")
            return (f"ERROR: old_string not found in {path}. "
                    f"Read the file and copy the exact text to replace (preview: {preview!r}).")

        if count > 1 and not replace_all:
            return (f"ERROR: old_string matches {count} times in {path}; "
                    "provide more context or set replace_all=true.")

        if replace_all:
            updated = content.replace(old_string, new_string)
            replaced = count
        else:
            updated = content.replace(old_string, new_string, 1)
            replaced = 1

        if _as_bool(dry_run):
            return advanced_edit.format_preview(
                {path: content}, {path: updated}, 1,
                hint="To apply: edit_file(path, old, new)")

        result = self.write_file(path, updated, _allow_protected_edit=True)
        if result.startswith("ERROR"):
            return result
        return f"OK: edited {path} ({replaced} replacement{'s' if replaced != 1 else ''})"

    # ----- 2c. edit_multi / edit_range (multi-hunk, range, preview, rollback) -----
    def edit_multi(self, edits, dry_run: bool = False) -> str:
        """Applica più edit (testuali o per range) in modo atomico.

        `edits` è una lista di dict: {path, old, new, replace_all?} oppure
        {path, start, end, new} (righe 1-based, estremi inclusi). Con
        `dry_run=True` ritorna il diff unificato senza toccare i file.
        Su apply salva uno snapshot multi-file ripristinabile con
        `restore_snapshot(id)`; se una scrittura fallisce fa rollback.
        """
        try:
            dry = _as_bool(dry_run)
            specs = advanced_edit.normalize_edits(edits)
            originals: dict[str, str] = {}
            rels: dict[str, str] = {}
            root = Path(self.project_root).resolve()
            max_read = int(self.cfg.get("routing", {}).get(
                "max_file_size_readable", 200000))
            for spec in specs:
                path = spec["path"]
                if path in originals:
                    continue
                try:
                    full = safe_project_path(path, self.project_root,
                                             for_write=False)
                except SecurityError as exc:
                    self._audit("blocked_path",
                                f'op=edit_multi path="{self._q(path)}" '
                                f'reason="{exc}"', "WARNING")
                    return f"ERROR: {exc}. Edit only inside project/."
                if not full.exists() or not full.is_file():
                    return (f"ERROR: edit #{spec['index']} ({path}): "
                            "file not found")
                if full.stat().st_size > max_read:
                    return (f"ERROR: edit #{spec['index']} ({path}): file too "
                            f"large to edit ({full.stat().st_size} bytes, "
                            f"max {max_read})")
                try:
                    originals[path] = full.read_text(encoding="utf-8",
                                                     errors="replace")
                except Exception as exc:
                    return f"ERROR reading {path}: {exc}"
                try:
                    rels[path] = full.resolve().relative_to(root).as_posix()
                except ValueError:
                    return f"ERROR: {path} is outside project/."
            updated = advanced_edit.apply_edits(originals, specs)
            if dry:
                return advanced_edit.format_preview(
                    originals, updated, len(specs),
                    hint="To apply: edit_multi(edits, dry_run=False)")
        except advanced_edit.EditSpecError as exc:
            return f"ERROR: {exc}"
        except Exception as exc:
            return f"ERROR: edit_multi: {exc}"

        snapshot_originals = {rels[p]: originals[p] for p in updated}
        try:
            sid = advanced_edit.create_snapshot(
                self.project_root, snapshot_originals,
                kind="edit_multi", edits=len(specs))
        except Exception as exc:
            return f"ERROR: snapshot failed, no files modified: {exc}"

        for path, content in updated.items():
            res = self.write_file(path, content, _allow_protected_edit=True)
            if res.startswith("ERROR"):
                self.restore_snapshot(sid)
                return (f"ERROR: edit_multi failed on {path}: {res} "
                        f"(rollback snapshot '{sid}' ripristinato)")
        n_files = len(updated)
        n_edits = len(specs)
        return (f"OK: applied {n_edits} edit{'s' if n_edits != 1 else ''} "
                f"to {n_files} file{'s' if n_files != 1 else ''}: "
                f"{', '.join(updated)} (snapshot '{sid}'; "
                f"rollback: restore_snapshot('{sid}'))")

    def edit_range(self, path: str, start: int, end: int, new_text: str,
                   dry_run: bool = False) -> str:
        """Sostituisce le righe start..end (1-based, estremi inclusi)."""
        return self.edit_multi(
            [{"path": path, "start": start, "end": end, "new": new_text}],
            dry_run=dry_run)

    def apply_patch(self, edits: list, dry_run: bool = False) -> str:
        """Alias esplicito di edit_multi (preview/dry-run/rollback multi-file)."""
        return self.edit_multi(edits, dry_run=dry_run)

    # ----- 3. run_bash (senza shell) -----
    def _bg_procs(self) -> dict:
        if not hasattr(self, "_bg_processes"):
            self._bg_processes = {}
        return self._bg_processes

    def _bg_cleanup(self) -> None:
        procs = self._bg_procs()
        for pid, item in list(procs.items()):
            proc = item.get("proc")
            if proc is None:
                continue
            if proc.poll() is not None:
                fh = item.get("fh")
                try:
                    if fh and not fh.closed:
                        fh.close()
                except Exception:
                    pass

    def run_bash_bg(self, cmd: str, cwd: str = ".") -> str:
        """Avvia un comando lungo in background (sandbox project/)."""
        if not isinstance(cmd, str) or not cmd.strip():
            return "ERROR: empty command"
        ok, reason = validate_bash_command(cmd, self.project_root)
        if not ok:
            self._audit("blocked_command", f'cmd="{self._q(cmd)}" reason="{self._q(reason)}"', "CRITICAL")
            return f"ERROR: command blocked: {reason}."
        try:
            argv = shlex.split(cmd, posix=True)
        except ValueError as exc:
            return f"ERROR: invalid command: {exc}"
        if not argv:
            return "ERROR: empty command"
        if argv[0] == "cd":
            return f"OK: the working directory is already {self.project_root}"
        argv = normalize_bash_argv(argv)
        if argv[0] == "grep":
            sep = argv.index("--") if "--" in argv else len(argv)
            argv = [*argv[:sep], *GREP_EXCLUDES, *argv[sep:]]
        try:
            run_cwd = safe_project_path(cwd or ".", self.project_root, for_write=False)
            if not run_cwd.exists() or not run_cwd.is_dir():
                return f"ERROR: cwd not found: {cwd}"
        except SecurityError as exc:
            return f"ERROR: {exc}"
        try:
            self._bg_cleanup()
            procs = self._bg_procs()
            running = sum(1 for v in procs.values() if v.get("proc") and v["proc"].poll() is None)
            max_bg = int(self.cfg.get("routing", {}).get("max_bg_processes", 4) or 4)
            if running >= max_bg:
                return f"ERROR: too many background processes ({running}/{max_bg}). Stop one first."
            log_path = Path(self.cfg.get("paths", {}).get("state_dir", "state")) / f"bg_{int(time.time()*1000)}.log"
            log_path.parent.mkdir(parents=True, exist_ok=True)
            fh = open(log_path, "w+b")
            proc = subprocess.Popen(
                argv, cwd=str(run_cwd),
                stdout=fh, stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            proc_id = f"bg_{proc.pid}"
            procs[proc_id] = {"proc": proc, "log": str(log_path), "fh": fh, "cmd": cmd, "cwd": str(run_cwd), "started": time.time()}
            return f"OK: started {proc_id} pid={proc.pid} log={log_path}"
        except Exception as e:
            return f"ERROR run_bash_bg: {e}"

    def bash_list(self) -> str:
        """Elenca processi background noti."""
        self._bg_cleanup()
        procs = self._bg_procs()
        if not procs:
            return "BG: empty"
        lines = ["BG PROCESSES:"]
        for pid, item in procs.items():
            proc = item.get("proc")
            rc = proc.poll() if proc else None
            status = "running" if rc is None else f"exited({rc})"
            lines.append(f"- {pid} status={status} cmd={item.get('cmd','')}")
        return "\n".join(lines)

    def bash_status(self, process_id: str) -> str:
        """Stato di un processo background."""
        self._bg_cleanup()
        item = self._bg_procs().get(str(process_id))
        if not item:
            return f"ERROR: unknown process_id {process_id}"
        proc = item["proc"]
        rc = proc.poll()
        status = "running" if rc is None else f"exited({rc})"
        tail = ""
        try:
            p = Path(item["log"])
            if p.exists():
                data = p.read_bytes()[-2000:]
                tail = data.decode("utf-8", errors="replace")
        except Exception:
            tail = ""
        return f"PROCESS {process_id} status={status} cmd={item['cmd']}\n--- log tail ---\n{tail}"

    def bash_log(self, process_id: str, max_bytes: int = 2000, offset: int = 0) -> str:
        """Ritorna una porzione del log di un processo background (tail o offset)."""
        item = self._bg_procs().get(str(process_id))
        if not item:
            return f"ERROR: unknown process_id {process_id}"
        try:
            max_bytes = max(256, min(int(max_bytes or 2000), 20000))
            offset = max(0, int(offset or 0))
            p = Path(item["log"])
            if not p.exists():
                return f"PROCESS {process_id} (no log)"
            b = p.read_bytes()
            if offset:
                data = b[offset:offset+max_bytes]
            else:
                data = b[-max_bytes:]
            return data.decode("utf-8", errors="replace")
        except Exception as e:
            return f"ERROR bash_log: {e}"

    def bash_stop(self, process_id: str) -> str:
        """Ferma un processo background."""
        item = self._bg_procs().get(str(process_id))
        if not item:
            return f"ERROR: unknown process_id {process_id}"
        proc = item["proc"]
        try:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=3)
                except Exception:
                    os.killpg(proc.pid, signal.SIGKILL)
            try:
                item.get("fh") and not item["fh"].closed and item["fh"].close()
            except Exception:
                pass
            rc = proc.poll()
            return f"OK: stopped {process_id} status={'running' if rc is None else f'exited({rc})'}"
        except Exception as e:
            return f"ERROR stopping {process_id}: {e}"

    def run_bash(self, cmd: str, cwd: str = ".", timeout: int | None = None) -> str:
        """Esegue UN comando semplice nella project root, senza shell.

        Non sono supportati pipe, redirect, `&&`, backtick, `$(...)`.
        `cwd` è relativo a project/ (default '.'). Timeout di default da routing.timeout_bash.
        """
        if timeout is None:
            timeout = int(self.cfg.get("routing", {}).get("timeout_bash", 60))
        try:
            timeout = max(1, min(int(timeout), 300))
        except Exception:
            timeout = int(self.cfg.get("routing", {}).get("timeout_bash", 60))
        # cwd sicuro dentro project
        try:
            run_cwd = safe_project_path(cwd or ".", self.project_root, for_write=False)
            if not run_cwd.exists() or not run_cwd.is_dir():
                return f"ERROR: cwd not found: {cwd}"
        except SecurityError as exc:
            return f"ERROR: {exc}"
        if not isinstance(cmd, str) or not cmd.strip():
            return "ERROR: empty command"

        ok, reason = validate_bash_command(cmd, self.project_root)
        if not ok:
            self._audit(
                "blocked_command",
                f'cmd="{self._q(cmd)}" reason="{self._q(reason)}"',
                "CRITICAL",
            )
            return (
                f"ERROR: command blocked: {reason}.\n"
                f"{allowed_commands_text()}\n"
                "Hint: use the dedicated tools (write_file, git_commit, search) "
                "or a single simple command inside project/."
            )

        self._audit("allowed_command", f'cmd="{self._q(cmd)}"', "INFO")

        try:
            argv = shlex.split(cmd, posix=True)
        except ValueError as exc:
            return f"ERROR: invalid command: {exc}"
        if not argv:
            return "ERROR: empty command"

        # `cd` non ha senso: ogni comando parte già da project/.
        if argv[0] == "cd":
            return f"OK: the working directory is already {self.project_root}"

        # Accetta sia 'project/x' sia 'x' (la cwd è già project/).
        argv = normalize_bash_argv(argv)

        # grep ricorsivo: escludi sempre file sensibili (difesa anti-leak).
        # Le esclusioni vanno DOPO eventuali --include, altrimenti GNU grep
        # lascia vincere l'ultima regola (--include '*') e il file passa.
        if argv[0] == "grep":
            sep = argv.index("--") if "--" in argv else len(argv)
            argv = [*argv[:sep], *GREP_EXCLUDES, *argv[sep:]]

        return self._run(argv, timeout=timeout, cwd=run_cwd)

    # ----- 4. git_commit -----
    def git_commit(self, message: str) -> str:
        """Snapshot transazionale. Aggiunge tutto e committa."""
        if not isinstance(message, str):
            message = str(message)
        message = " ".join(message.split())[:500] or "auto"
        try:
            self._run(["git", "add", "-A"], timeout=15, cwd=self.project_root)
            r = self._run(
                ["git", "commit", "-m", message, "--allow-empty"],
                timeout=15, cwd=self.project_root,
            )
            if "exit_code=0" in r:
                return "OK: committed"
            if "nothing to commit" in r or "no changes" in r:
                return "OK: nothing to commit"
            return f"git commit fallito:\n{r[:1000]}"
        except Exception as e:
            return f"ERROR git_commit: {e}"

    # ----- 5. git_diff -----
    def git_diff(self, rev: str = "HEAD~1") -> str:
        """Mostra il diff rispetto a una revisione locale."""
        rev = self._safe_ref(rev)
        if rev is None:
            return ("ERROR: invalid revision. Use HEAD, HEAD~1, a hash "
                    "or a local branch name.")
        try:
            # Per evitare che git diff restituisca un errore se non ci sono commit,
            # o se il ref è valido ma non c'è diff, gestiamo l'output.
            r = self._run(["git", "diff", rev], timeout=20, cwd=self.project_root)

            # Se l'output contiene 'exit_code=0' ma è vuoto, significa che non c'è diff.
            # Se contiene un errore di git, lo restituiamo.
            if "exit_code=0" in r:
                stdout = r.split("--- stdout ---")[1].split("--- stderr ---")[0].strip()
                return stdout if stdout else "(no diff)"

            return r
        except Exception as e:
            return f"ERROR git_diff: {e}"

    # ----- 6. search (grep ricorsivo) -----
    def search(self, pattern: str, file_glob: str = "*") -> str:
        """Cerca pattern regex nei file del progetto."""
        if not isinstance(pattern, str) or not pattern:
            return "ERROR: missing pattern"
        if len(pattern) > 500:
            return "ERROR: pattern too long (max 500)"
        if not isinstance(file_glob, str):
            file_glob = "*"
        if not validate_chars(file_glob, "glob") or ".." in Path(file_glob).parts:
            return "ERROR: invalid file_glob"
        try:
            cmd = [
                "grep", "-rn", "-E",
                "--include", file_glob,
                *GREP_EXCLUDES,
                "--", pattern, ".",
            ]
            r = self._run(cmd, timeout=20, cwd=self.project_root)
            if "exit_code=1" in r and "stdout" in r:
                return "(no matches)"
            return r if r.strip() else "(no matches)"
        except Exception as e:
            return f"ERROR search: {e}"

    # ----- 6b. delete_file (ciclo di vita file: create esiste, delete no) -----
    def delete_file(self, path: str) -> str:
        """Cancella UN file dentro project/ (mai directory, mai root)."""
        gate = self._approval_gate("delete_file", [path])
        if gate:
            return gate
        try:
            full = safe_project_path(path, self.project_root, for_write=True)
        except SecurityError as exc:
            self._audit("blocked_path",
                        f'op=delete path="{self._q(path)}" reason="{exc}"',
                        "WARNING")
            return f"ERROR: {exc}. You can only delete files inside project/."

        if not full.exists():
            return f"ERROR: file not found: {path}"
        if full.is_dir():
            return ("ERROR: '{p}' is a directory: delete_file deletes "
                    "single files only.".format(p=path))

        # 🆕 Cycle 79: file di infrastruttura critica — non cancellabili.
        if os.path.basename(path).lower() in PROTECTED_FILES:
            self._audit("blocked_protected_delete",
                        f'path="{self._q(path)}"', "CRITICAL")
            return ("ERROR: delete_file blocked: '%s' is a critical "
                    "infrastructure file (protected)." % path)

        size = full.stat().st_size
        try:
            full.unlink()
            self._audit("file_deleted", f'path="{self._q(path)}" bytes={size}', "INFO")
            return f"OK: deleted {path} ({size} bytes)"
        except Exception as e:
            return f"ERROR deleting {path}: {e}"

    # ----- 6c. move_file (rinomina/sposta file dentro project/) -----
    def move_file(self, path: str, new_path: str) -> str:
        """Rinomina o sposta un file dentro project/. Non sovrascrive."""
        gate = self._approval_gate("move_file", [path, new_path])
        if gate:
            return gate
        try:
            src = safe_project_path(path, self.project_root, for_write=True)
            dst = safe_project_path(new_path, self.project_root, for_write=True)
        except SecurityError as exc:
            self._audit("blocked_path",
                        f'op=move "{self._q(path)}"->"{self._q(new_path)}" '
                        f'reason="{exc}"', "WARNING")
            return f"ERROR: {exc}. You can only move files inside project/."

        if not src.exists():
            return f"ERROR: file not found: {path}"
        if src.is_dir():
            return (f"ERROR: '{path}' is a directory: move_file moves "
                    "single files only.")

        # 🆕 Cycle 79: file di infrastruttura critica — non sovrascrivibili
        # via move (dst protetto).
        if os.path.basename(new_path).lower() in PROTECTED_FILES and dst.exists():
            self._audit("blocked_protected_move",
                        f'"{self._q(path)}"->"{self._q(new_path)}"', "CRITICAL")
            return ("ERROR: move_file blocked: destination '%s' is a "
                    "critical infrastructure file (protected)." % new_path)
        if dst.exists():
            return f"ERROR: '{new_path}' already exists: choose another name."
        if src == dst:
            return "ERROR: source and destination are the same."

        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            src.rename(dst)
            self._audit("file_moved",
                        f'from="{self._q(path)}" to="{self._q(new_path)}"', "INFO")
            return f"OK: moved {path} -> {new_path}"
        except Exception as e:
            return f"ERROR moving {path} -> {new_path}: {e}"

    # ----- 6d. list_files (listing sicuro con glob) -----
    def list_files(self, path: str = ".", pattern: str = "*") -> str:
        """Elenca file e cartelle dentro project/ (glob, esclude sensibili)."""
        if not isinstance(pattern, str) or not validate_chars(pattern or "*", "glob"):
            return "ERROR: invalid pattern (use e.g. '*.py')"
        try:
            base = safe_project_path(path or ".", self.project_root)
        except SecurityError as exc:
            self._audit("blocked_path",
                        f'op=list path="{self._q(path)}" reason="{exc}"',
                        "WARNING")
            return f"ERROR: {exc}. You can only list directories inside project/."

        if not base.exists():
            return f"ERROR: directory not found: {path}"
        if not base.is_dir():
            return f"ERROR: '{path}' is not a directory."

        try:
            entries = sorted(base.glob(pattern))[:200]
            lines = []
            for e in entries:
                if is_sensitive_path(e):
                    continue
                tag = "/" if e.is_dir() else ""
                size = f" ({e.stat().st_size}b)" if e.is_file() else ""
                lines.append(f"{e.relative_to(self.project_root)}{tag}{size}")
            if not lines:
                return "(empty)"
            out = "\n".join(lines)
            if len(entries) == 200:
                out += TRUNCATED
            return out
        except Exception as e:
            return f"ERROR list_files: {e}"

    def find_files(self, pattern: str = "*", path: str = ".", max_results: int = 200) -> str:
        """Trova file per pattern nome/path dentro project/ (glob ricorsivo)."""
        if not isinstance(pattern, str) or not pattern.strip():
            return "ERROR: missing pattern"
        if not isinstance(pattern, str) or not validate_chars(pattern or "*", "glob"):
            return "ERROR: invalid pattern"
        try:
            base = safe_project_path(path or ".", self.project_root)
        except SecurityError as exc:
            self._audit("blocked_path", f'op=find_files path="{self._q(path)}" reason="{exc}"', "WARNING")
            return f"ERROR: {exc}. You can only search inside project/."
        if not base.exists() or not base.is_dir():
            return f"ERROR: directory not found: {path}"
        try:
            max_results = max(1, min(int(max_results or 200), 500))
            pat = pattern.strip()
            # supporta sia nome che pattern con /
            matches = base.rglob(pat) if "/" in pat or "**" in pat else base.rglob(pat)
            lines = []
            for e in sorted(matches):
                if is_sensitive_path(e):
                    continue
                rel = e.relative_to(self.project_root).as_posix()
                tag = "/" if e.is_dir() else ""
                lines.append(f"{rel}{tag}")
                if len(lines) >= max_results:
                    break
            if not lines:
                return "(no matches)"
            out = "\n".join(lines)
            if len(lines) >= max_results:
                out += TRUNCATED
            return out
        except Exception as e:
            return f"ERROR find_files: {e}"

    # ----- 6e. read_file_slice (porzioni di file grandi, 1-based) -----
    def read_file_slice(self, path: str, start_line: int, end_line: int) -> str:
        """Legge le righe [start_line, end_line] di un file (max 200 a chiamata)."""
        try:
            full = safe_project_path(path, self.project_root)
        except SecurityError as exc:
            self._audit("blocked_path",
                        f'op=read_slice path="{self._q(path)}" reason="{exc}"',
                        "WARNING")
            return f"ERROR: {exc}. You can only read files inside project/."

        if not full.exists():
            return f"ERROR: file not found: {path}"
        if full.is_dir():
            return f"ERROR: '{path}' is a directory."

        try:
            start_line = int(start_line)
            end_line = int(end_line)
        except (TypeError, ValueError):
            return "ERROR: start_line and end_line must be integers (1-based)."

        if start_line < 1:
            start_line = 1
        if end_line < start_line:
            return f"ERROR: end_line ({end_line}) < start_line ({start_line})."
        if end_line - start_line + 1 > 200:
            end_line = start_line + 199  # cap: 200 righe per chiamata

        try:
            out_lines = []
            total = 0
            with full.open("r", encoding="utf-8", errors="replace") as fh:
                for i, line in enumerate(fh, start=1):
                    if i < start_line:
                        continue
                    if i > end_line:
                        break
                    piece = f"{i}\t{line.rstrip(chr(10))[:500]}"
                    out_lines.append(piece)
                    total += len(piece) + 1
                    if total > self.max_output:
                        out_lines.append(TRUNCATED.strip())
                        break
            if not out_lines:
                return f"(no lines in {start_line}-{end_line}: file is empty or shorter)"
            return "\n".join(out_lines)
        except Exception as e:
            return f"ERROR read_file_slice: {e}"

    # ----- 7. git_status -----
    def git_status(self) -> str:
        """Stato del repo: file modificati/non tracciati."""
        try:
            r = self._run(["git", "status", "--porcelain"],
                          timeout=10, cwd=self.project_root)
            return r
        except Exception as e:
            return f"ERROR git_status: {e}"

    # ----- 8. git_log -----
    def git_log(self, n: int = 10) -> str:
        """Ultimi N commit del repo (1-50)."""
        try:
            n = max(1, min(50, int(n)))
        except (TypeError, ValueError):
            n = 10
        try:
            r = self._run(["git", "log", f"--max-count={n}", "--oneline"],
                          timeout=10, cwd=self.project_root)
            return r or "(no commits)"
        except Exception as e:
            return f"ERROR git_log: {e}"

    # ----- 9. git_branch -----
    def git_branch(self, action: str = "list", name: str = "") -> str:
        """Gestione branch: list | create | switch | delete (locale)."""
        action = str(action).lower().strip()
        try:
            if action == "list":
                return self._run(["git", "branch", "-a"],
                                 timeout=10, cwd=self.project_root)
            if action not in ("create", "switch", "delete"):
                return f"ERROR: invalid action '{action}' (list|create|switch|delete)"

            if self._safe_ref(name) is None:
                return "ERROR: invalid branch name"

            if action == "delete":
                if name in PROTECTED_BRANCHES:
                    self._audit("blocked_branch_delete",
                                f'branch="{name}" reason="protected"', "WARNING")
                    return f"ERROR: protected branch '{name}' cannot be deleted."

            cmd = {
                "create": ["git", "checkout", "-b", name],
                "switch": ["git", "checkout", name],
                "delete": ["git", "branch", "-D", name],
            }[action]
            r = self._run(cmd, timeout=10, cwd=self.project_root)
            if "exit_code=0" in r:
                verb = {"create": "created", "switch": "switched to",
                        "delete": "deleted"}[action]
                return f"OK: {verb} {name}"
            return r
        except Exception as e:
            return f"ERROR git_branch: {e}"

    # ----- 10. git_merge -----
    def git_merge(self, branch: str) -> str:
        """Merge di un branch locale nel branch corrente."""
        if self._safe_ref(branch) is None:
            return "ERROR: invalid branch name"
        try:
            r = self._run(
                ["git", "merge", "--no-ff", branch, "-m", f"Merge branch '{branch}'"],
                timeout=30, cwd=self.project_root,
            )
            if "exit_code=0" in r:
                return f"OK: merged {branch}"
            return f"ERROR merge {branch}:\n{r[:1500]}"
        except Exception as e:
            return f"ERROR git_merge: {e}"

    # ----- 11. git_pull (DISABILITATO) -----
    def git_pull(self, remote: str = "origin", branch: str = "") -> str:
        """DISABILITATO: i worker non parlano con il remote."""
        return self._disabled("git_pull")

    # ----- 12. git_push (DISABILITATO) -----
    def git_push(self, remote: str = "origin", branch: str = "") -> str:
        """DISABILITATO: i worker non pushano su GitHub."""
        return self._disabled("git_push")

    # ----- 13. git_remote (solo list) -----
    def git_remote(self, action: str = "list", name: str = "", url: str = "") -> str:
        """Gestione remote: solo `list` è consentito ai worker."""
        action = str(action).lower().strip()
        if action != "list":
            return self._disabled(f"git_remote({action})")
        try:
            return self._run(["git", "remote", "-v"],
                             timeout=10, cwd=self.project_root) or "(no remotes)"
        except Exception as e:
            return f"ERROR git_remote: {e}"

    # ----- utility -----
    def _resolve(self, path: str) -> Path:
        """Compatibilità: risolve un path confinandolo in project_root."""
        return safe_project_path(path, self.project_root)

    def action_template(self, action: str = "write_file", args: list | None = None, thought: str = "next step", done: bool = False, result: str = "") -> str:
        """Restituisce un JSON azione valido (aiuto formato/step)."""
        obj = {
            "thought": str(thought)[:120],
            "action": str(action),
            "args": args if isinstance(args, list) else [],
            "done": bool(done),
        }
        if done:
            obj["result"] = str(result)[:500]
        return json.dumps(obj, ensure_ascii=False)

    def list_tools(self) -> dict:
        """Firma dei tool per il system prompt dell'agente."""
        return dict(TOOL_SIGNATURES)

    def run_macro(self, steps_json) -> str:
        """Esegue una macro (pipeline skill/tool/mcp) in sequenza.

        steps_json: lista di dict con chiave 'type' (skill/tool/mcp) e payload.
        Ritorna un report testuale dei passi eseguiti.
        """
        import json as _json
        try:
            if isinstance(steps_json, str):
                steps = _json.loads(steps_json)
            else:
                steps = list(steps_json)
        except Exception as e:
            return f"ERROR: invalid steps_json: {e}"
        if not isinstance(steps, list) or not steps:
            return "ERROR: steps must be a non-empty list"

        # tool_caller: chiama i tool di questo ToolSet
        def _tool_caller(name, args):
            method = getattr(self, name, None)
            if not callable(method):
                return f"ERROR: unknown tool '{name}'"
            try:
                return method(*args) if args else method()
            except Exception as e:
                return f"ERROR: {e}"

        skill_exec = getattr(self, "skill_executor", None)
        mcp_client = None
        # mcp_client iniettato dal Worker se disponibile
        mcp_client = getattr(self, "mcp_client", None)

        try:
            from CORE.macro import run_macro as _run
            result = _run(
                steps, task={"title": "macro", "description": ""},
                skill_executor=skill_exec, tool_caller=_tool_caller,
                mcp_client=mcp_client, stop_on_error=False)
        except Exception as e:
            return f"ERROR: macro failed: {e}"

        lines = [f"Macro: {len(result.steps)} steps, ok={result.ok}"]
        for i, st in enumerate(result.steps, 1):
            status = "OK" if st.ok else "FAIL"
            out = (st.result or "")[:200]
            lines.append(f"  {i}. [{st.type}] {status}: {out}")
        lines.append(f"Final output: {result.final_output[:300]}")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _audit(self, event_type: str, details: str, severity: str) -> None:
        log_security_event(event_type, details, severity, worker=self.worker)

    @staticmethod
    def _q(value) -> str:
        """Rende un valore sicuro da mettere in una riga di log."""
        return str(value).replace("\n", "\\n").replace("\r", "\\r")[:300]

    # ----- approvazioni uniformi azioni rischiose (SAFETY/approvals.py) -----
    def _approval_gate(self, tool_name: str, args: list | tuple) -> str | None:
        """Ritorna messaggio di blocco se l'azione richiede approvazione umana."""
        try:
            decision = approvals_policy.classify_tool_action(tool_name, list(args or []))
        except Exception:
            return None
        if not approvals_policy.requires_human(decision.get("level")):
            return None
        if approvals_policy.is_approved(self.project_root, tool=tool_name, args=list(args or [])):
            return None
        rec = approvals_policy.request_approval(
            self.project_root, tool=tool_name, args=list(args or []), decision=decision)
        self._audit(
            "approval_required",
            f'tool={tool_name} level={decision.get("level")} '
            f'request_id={rec.get("id")} reason="{self._q(decision.get("reason", ""))}"',
            "WARNING")
        return approvals_policy.format_approval_required(decision, rec)

    def list_action_approvals(self, pending_only: bool = True) -> str:
        """Elenca richieste di approvazione tool (per umano/orchestratore)."""
        try:
            path = Path(self.project_root) / "state" / "tool_approvals.json"
            if not path.exists():
                return "No action approval requests."
            data = json.loads(path.read_text(encoding="utf-8"))
            src = data.get("pending", {}) if pending_only else {
                **data.get("pending", {}), **data.get("approved", {})}
            rows = [r for r in src.values() if isinstance(r, dict)]
            if pending_only:
                rows = [r for r in rows if r.get("status") == "pending"]
            if not rows:
                return "No pending action approvals."
            lines = ["Action approval requests:"]
            for r in rows:
                lines.append(
                    f"- {r.get('id')} [{r.get('status')}] {r.get('level')} "
                    f"{r.get('tool')}: {str(r.get('reason',''))[:120]}")
            return "\n".join(lines)
        except Exception as e:
            return f"ERROR: {e}"

    def approve_action_request(self, request_id: str, actor: str = "human") -> str:
        """Approva una richiesta L2 (non esposto ai worker)."""
        res = approvals_policy.approve(self.project_root, request_id, actor=actor)
        if not res.get("ok"):
            return f"ERROR: {res.get('error', 'approve failed')}"
        rec = res.get("request", {})
        self._audit("action_approved",
                    f'request_id={request_id} tool={rec.get("tool")} actor="{self._q(actor)}"',
                    "INFO")
        return f"OK: approved action request {request_id} ({rec.get('tool')})"

    def _disabled(self, tool: str) -> str:
        self._audit("blocked_tool", f'tool={tool} reason="disabled for workers"',
                    "WARNING")
        return (
            f"ERROR: {tool} is disabled for workers (security).\n"
            "Git remote is handled manually as the real user: ./sync.sh "
            "or ./sync.sh --pull."
        )

    # ----- 19. rename_symbol -----
    @staticmethod
    def _rename_occurrences(text: str, old: str):
        """Posizioni token NAME + occorrenze in stringhe/commenti."""
        positions = []
        text_hits = 0
        try:
            stream = io.StringIO(text).readline
            for tok in tokenize.generate_tokens(stream):
                if tok.type == tokenize.NAME and tok.string == old:
                    positions.append((tok.start[0], tok.start[1], tok.end[1]))
                elif tok.type in (tokenize.STRING, tokenize.COMMENT):
                    text_hits += len(re.findall(
                        r"\b" + re.escape(old) + r"\b", tok.string))
        except (tokenize.TokenError, IndentationError, SyntaxError):
            positions = []
            text_hits = 0
            for row, line in enumerate(text.splitlines(), 1):
                for m in re.finditer(r"\b" + re.escape(old) + r"\b", line):
                    positions.append((row, m.start(), m.end()))
        return positions, text_hits

    def _rename_plan(self, old: str, new: str) -> list[dict]:
        """Piano di rename senza scritture: testo nuovo per ogni file."""
        plan = []
        root = Path(self.project_root)
        for path in sorted(root.rglob("*.py")):
            if any(part in _RENAME_SKIP_DIRS for part in path.parts):
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            positions, text_hits = self._rename_occurrences(text, old)
            if not positions:
                continue
            lines = text.splitlines(keepends=True)
            for row, start, end in sorted(positions, reverse=True):
                line = lines[row - 1]
                lines[row - 1] = line[:start] + new + line[end:]
            plan.append({
                "path": path,
                "rel": str(path.relative_to(root)),
                "old": text,
                "new": "".join(lines),
                "hits": len(positions),
                "text_hits": text_hits,
            })
        return plan

    @staticmethod
    def _format_rename_diff(plan: list[dict], limit: int = 160) -> list[str]:
        """Righe di diff unificato per l'anteprima del rename."""
        lines = []
        shown = 0
        for item in plan:
            lines.append(f"--- {item['rel']} ({item['hits']})")
            diff = difflib.unified_diff(
                item["old"].splitlines(), item["new"].splitlines(),
                fromfile=item["rel"], tofile=item["rel"], lineterm="")
            for line in diff:
                if shown >= limit:
                    lines.append("... (diff troncato)")
                    return lines
                lines.append(line)
                shown += 1
        return lines

    def rename_symbol(self, old_symbol: str, new_symbol: str,
                      apply: bool = False) -> str:
        """Rinomina un simbolo nei .py: default = solo anteprima.

        Usa i token NAME (non regex): stringhe e commenti non vengono toccati.
        Con `apply=True` scrive in modo transazionale e salva uno snapshot
        ripristinabile con `restore_snapshot(id)`.
        """
        try:
            valid = re.compile(r"^[A-Za-z_]\w*$")
            if (not isinstance(old_symbol, str)
                    or not isinstance(new_symbol, str)
                    or not valid.match(old_symbol)
                    or not valid.match(new_symbol)):
                return "ERROR: invalid symbols ([A-Za-z_][A-Za-z0-9_]*)."
            if old_symbol == new_symbol:
                return "ERROR: old and new are identical."
            apply = _as_bool(apply)

            plan = self._rename_plan(old_symbol, new_symbol)
            code_hits = sum(p["hits"] for p in plan)
            text_hits = sum(p["text_hits"] for p in plan)
            header = (f"RENAME {old_symbol} -> {new_symbol}\n"
                      f"Files: {len(plan)} | code occurrences: {code_hits} | "
                      f"in strings/comments (not touched): {text_hits}")
            if not plan:
                return header + "\nNo occurrences: no changes."

            if not apply:
                lines = ["RENAME — PREVIEW (no files modified)", header,
                         "To apply: rename_symbol(old, new, apply=True)"]
                lines.extend(self._format_rename_diff(plan))
                return "\n".join(lines)

            sid = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
            base = Path(self.project_root) / "state" / "refactor_snapshots" / sid
            base.mkdir(parents=True, exist_ok=True)
            manifest = {"id": sid, "old": old_symbol, "new": new_symbol,
                        "files": [p["rel"] for p in plan]}
            for item in plan:
                snap = base / item["rel"]
                snap.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item["path"], snap)
            (base / "manifest.json").write_text(
                json.dumps(manifest, indent=2, ensure_ascii=False),
                encoding="utf-8")

            for item in plan:
                tmp = item["path"].parent / _tmp_name(item["path"].name, ".rename")
                tmp.write_text(item["new"], encoding="utf-8")
                os.replace(tmp, item["path"])
            return (f"OK: {code_hits} occurrences in {len(plan)} files. "
                    f"Snapshot '{sid}' — rollback: restore_snapshot('{sid}')")
        except Exception as e:
            return f"ERROR renaming symbol: {e}"

    def restore_snapshot(self, snapshot_id: str) -> str:
        """Ripristina i file di uno snapshot di rename precedente."""
        try:
            sid = str(snapshot_id).strip()
            if not re.fullmatch(r"[A-Za-z0-9_-]+", sid):
                return "ERROR: invalid snapshot_id."
            root = Path(self.project_root).resolve()
            base = root / "state" / "refactor_snapshots" / sid
            manifest_path = base / "manifest.json"
            if not manifest_path.is_file():
                return f"ERROR: snapshot '{sid}' not found."
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            restored = 0
            for rel in manifest.get("files", []):
                source = (base / rel).resolve()
                dest = (root / rel).resolve()
                if not str(dest).startswith(str(root) + os.sep):
                    return "ERROR: snapshot path outside the project."
                if not source.is_file():
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, dest)
                restored += 1
            return f"OK: restored {restored} files from snapshot '{sid}'."
        except Exception as e:
            return f"ERROR restore snapshot: {e}"

    # ----- 20. analyze_complexity -----
    def analyze_complexity(self, path: str) -> str:
        """Calcola una stima della complessità ciclotomatica di un file.

        Conta i punti di decisione (if, for, while, except, with, and, or).
        """
        try:
            full = safe_project_path(path, self.project_root)
            if not full.exists():
                return f"ERROR: file not found: {path}"

            content = full.read_text(encoding="utf-8", errors="replace")
            # Punti di decisione tipici in Python
            decision_points = [
                r"\bif\b", r"\belif\b", r"\bfor\b", r"\bwhile\b",
                r"\bexcept\b", r"\bwith\b", r"\band\b", r"\bor\b"
            ]

            total_complexity = 0
            details = []
            for line in content.splitlines():
                line_complexity = 0
                for p in decision_points:
                    line_complexity += len(re.findall(p, line))
                if line_complexity > 0:
                    total_complexity += line_complexity
                    details.append(f"L{content.splitlines().index(line)+1}: {line.strip()[:50]}...")

            return f"Estimated complexity: {total_complexity}\n" + \
                   ("\n".join(details[:10]) if details else "Linear code, low complexity.")
        except Exception as e:
            return f"ERROR analyzing complexity: {e}"

    # ----- 21. get_call_graph -----
    def get_call_graph(self, symbol: str) -> str:
        """Mappa chi chiama la funzione/classe specificata.

        Cerca nel progetto tutte le chiamate al simbolo fornito.
        """
        # In questo caso, find_references è già l'implementazione di base
        # ma lo specializziamo per mostrare chiaramente la relazione "chi chiama"
        return self.find_references(symbol)

    # ----- 21b. find_dead_code (report-only) -----
    def find_dead_code(self, path: str = ".") -> str:
        """Report di funzioni/classi/import non referenziati: NON modifica file.

        Analisi AST deterministico. L'utente deve verificare i candidati con
        ``find_references`` prima di qualsiasi rimozione (hook e dynamic
        dispatch possono dare falsi positivi).
        """
        try:
            from CORE.dead_code import format_report, scan
            target = path if isinstance(path, str) and path.strip() else "."
            full = safe_project_path(target, self.project_root)
            findings = scan(full)
            label = target if target != "." else "."
            return format_report(findings, label)
        except Exception as e:
            return f"ERROR: ricerca codice morto fallita: {e}"

    # ----- 22. extract_method -----
    def extract_method(self, path: str, old_block: str, new_method_name: str, new_method_body: str) -> str:
        """Sposta un blocco di codice in una nuova funzione e aggiorna la chiamata.

        Sostituisce `old_block` con la chiamata `new_method_name()` e aggiunge
        la definizione di `new_method_body` alla fine del file o prima della funzione corrente.
        """
        try:
            full = safe_project_path(path, self.project_root)
            if not full.exists():
                return f"ERROR: file not found: {path}"

            content = full.read_text(encoding="utf-8", errors="replace")
            if old_block not in content:
                return "ERROR: code block not found in the file."

            # 1. Sostituisci il blocco con la chiamata
            new_content = content.replace(old_block, f"{new_method_name}()")

            # 2. Aggiungi la definizione della nuova funzione alla fine del file
            # (In un'implementazione avanzata, cercheremmo il posto giusto per evitarne l'ombra)
            new_content += f"\n\ndef {new_method_name}():\n    {new_method_body}\n"

            if len(new_content) > self.max_write_bytes:
                return "ERROR: resulting file too large."

            tmp = full.parent / _tmp_name(full.name, ".extract")
            tmp.write_text(new_content, encoding="utf-8")
            os.replace(tmp, full)

            return f"OK: extracted '{new_method_name}' in {path}"
        except Exception as e:
            return f"ERROR extracting method: {e}"

    # ----- 15. analyze_project -----
    def analyze_project(self) -> str:
        """Genera una mappa strutturale del progetto (classi e funzioni).

        Scansiona i file .py in project/ e usa regex per identificare le definizioni.
        """
        results = []
        try:
            files = sorted(self.project_root.glob("**/*.py"))
            for f in files:
                rel_path = f.relative_to(self.project_root)
                content = f.read_text(encoding="utf-8", errors="replace")

                # Regex per classi e funzioni (via RegexController)
                classes = _REGEX.findall("py_class", content)
                funcs = _REGEX.findall("py_def", content)

                if classes or funcs:
                    entry = f"File: {rel_path}\n"
                    if classes: entry += f"  Classes: {', '.join(classes)}\n"
                    if funcs: entry += f"  Functions: {', '.join(funcs)}\n"
                    results.append(entry)

            if not results:
                return "No classes or functions found in the project."
            return "\n".join(results)
        except Exception as e:
            return f"ERROR analyzing project: {e}"

    # ----- 16. find_references -----
    def find_references(self, symbol: str) -> str:
        """Cerca tutte le occorrenze di un simbolo (funzione/variabile) nel progetto.

        Ritorna i file e le righe in cui il simbolo compare.
        """
        try:
            matches = []
            # Cerchiamo il simbolo come parola intera
            pattern = rf"\b{re.escape(symbol)}\b"
            files = sorted(self.project_root.glob("**/*.py"))
            for f in files:
                rel_path = f.relative_to(self.project_root)
                content = f.read_text(encoding="utf-8", errors="replace")
                for i, line in enumerate(content.splitlines(), 1):
                    if re.search(pattern, line):
                        matches.append(f"{rel_path}:{i} -> {line.strip()}")

            if not matches:
                return f"No occurrences of '{symbol}' found."
            return "\n".join(matches)
        except Exception as e:
            return f"ERROR finding references: {e}"

    # ----- 17. run_test_suite -----
    def list_symbols(self, path: str = "", query: str = "", limit: int = 50) -> str:
        """Elenca simboli dal code_map (opzionale filtro per file/query)."""
        try:
            from CORE.code_map import rebuild, symbols as _symbols
            rebuild(self.project_root)
            rows = _symbols(self.project_root)
            q = str(query or "").lower().strip()
            p = str(path or "").replace("\\", "/").strip()
            out = []
            for r in rows:
                filep = str(r.get("file", ""))
                if p and not filep.replace("\\", "/").endswith(p) and filep != p:
                    continue
                name = str(r.get("name", ""))
                qual = str(r.get("qualname", ""))
                if q and q not in name.lower() and q not in qual.lower():
                    continue
                out.append(f"{filep}:{r.get('line')} {r.get('kind')} {qual or name}{r.get('signature','')}")
                if len(out) >= max(1, min(int(limit or 50), 200)):
                    break
            if not out:
                return "(no symbols)"
            return "SYMBOLS:\n" + "\n".join(out)
        except Exception as e:
            return f"ERROR list_symbols: {e}"

    def open_symbol(self, name: str, path: str = "") -> str:
        """Mostra definizione simbolo usando code_map + read slice."""
        if not name:
            return "ERROR: missing symbol name"
        try:
            from CORE.code_map import rebuild, symbols as _symbols
            rebuild(self.project_root)
            rows = _symbols(self.project_root)
            want = str(name).strip()
            p = str(path or "").replace("\\", "/").strip()
            candidates = []
            for r in rows:
                qual = str(r.get("qualname", ""))
                nm = str(r.get("name", ""))
                filep = str(r.get("file", ""))
                if p and not filep.replace("\\", "/").endswith(p) and filep != p:
                    continue
                if want == qual or want == nm or qual.endswith("." + want):
                    candidates.append(r)
            if not candidates:
                return f"ERROR: symbol not found: {name}"
            r = candidates[0]
            filep = str(r.get("file"))
            line = int(r.get("line") or 1)
            start = max(1, line - 5)
            end = line + 60
            snippet = self.read_file_slice(filep, start, end)
            return f"SYMBOL {r.get('qualname') or r.get('name')} @ {filep}:{line}\n{snippet}"
        except Exception as e:
            return f"ERROR open_symbol: {e}"

    def run_tests(self, target: str = "") -> str:
        """Esegue pytest su un target specifico dentro project/ (test mirato)."""
        root = Path(self.project_root)
        target = str(target or "").strip().replace("\\", "/")
        if not target:
            return self.run_test_suite()
        # consenti solo path relativi semplici sotto project/
        if target.startswith("/") or ".." in Path(target).parts:
            return "ERROR: invalid target path"
        # limita a tests/ o file .py dentro project
        try:
            full = safe_project_path(target, self.project_root, for_write=False)
        except SecurityError as exc:
            return f"ERROR: {exc}"
        if not full.exists():
            return f"ERROR: target not found: {target}"
        try:
            rel = full.relative_to(root).as_posix()
        except Exception:
            return "ERROR: invalid target"
        cmd, env = sandbox.build_command(
            self._sandbox_argv([sys.executable, "-m", "pytest", "-q", rel]),
            self.project_root,
        )
        try:
            proc = subprocess.Popen(
                cmd, cwd=str(root),
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding="utf-8", errors="replace",
                env=env, start_new_session=True, preexec_fn=self._preexec(90),
            )
            stdout, stderr = proc.communicate()
            out = (stdout or "") + (("\n" + stderr) if stderr else "")
            out = out.strip()
            if len(out) > 6000:
                out = out[:6000] + "\n...[truncated]"
            status = "PASS" if proc.returncode == 0 else "FAIL"
            return f"TEST TARGET {rel}: {status} (exit {proc.returncode})\n{out or '(no output)'}"
        except Exception as e:
            return f"ERROR run_tests: {e}"

    def run_test_suite(self) -> str:
        """Esegue i test del PROGETTO del worker e restituisce un report.

        Il worker lavora su project_root (es. project/): la suite da
        eseguire è quella DEL PROGETTO, non quella del repo host (mai
        visibile dentro il sandbox). Ordine:
          1. <project_root>/tests/run_tests.py (runner JSON) se esiste
          2. altrimenti `python -m pytest -q` su <project_root>/tests
          3. altrimenti errore istruttivo
        """
        try:
            root = Path(self.project_root)
            runner_path = root / "tests" / "run_tests.py"

            if runner_path.exists():
                # 1. Runner JSON del progetto (output strutturato)
                cmd, env = sandbox.build_command(
                    self._sandbox_argv(
                        [sys.executable, str(runner_path), "--json"]),
                    self.project_root,
                )

                proc = subprocess.Popen(
                    cmd,
                    cwd=str(self.project_root),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    env=env,
                    start_new_session=True,
                    preexec_fn=self._preexec(60),
                )
                stdout, stderr = proc.communicate()

                if proc.returncode != 0 and not stdout:
                    return f"ERROR executing tests: {stderr}"

                # Parsing del report JSON
                raw = stdout.strip()
                start, end = raw.find("{"), raw.rfind("}")
                if start < 0 or end <= start:
                    return f"ERROR: invalid test report\n{stdout[:500]}"

                data = json.loads(raw[start:end+1])
                summary = data.get("summary", {})

                report = (
                    f"TEST REPORT: {summary.get('passed', 0)}/{summary.get('total', 0)} PASS\n"
                    f"FAIL: {summary.get('failed', 0)} | ERR: {summary.get('errors', 0)}\n"
                    "---"
                )

                # Aggiungi solo i test falliti per non saturare il contesto
                for t in data.get("tests", []):
                    if t["status"] in ("FAIL", "ERROR"):
                        report += f"\n[{t['status']}] {t['name']}: {t['detail']}"

                return report if len(report) > 15 else report + "\nAll tests passed!"

            # 2. Fallback: pytest diretto sulla suite del progetto
            tests_dir = root / "tests"
            if tests_dir.is_dir():
                out = self._run(
                    [sys.executable, "-m", "pytest", "-q",
                     str(tests_dir.relative_to(root))],
                    timeout=180, cwd=root,
                )
                # Sintesi per non saturare il contesto del worker
                lines = [ln for ln in out.splitlines() if ln.strip()]
                tail = "\n".join(lines[-12:])
                return f"PYTEST REPORT:\n{tail}"

            # 3. Nessuna suite nel progetto
            if not getattr(self, "test_generation_enabled", True):
                return (
                    "INFO: no tests/ directory in project "
                    f"({root.name}); test generation is disabled for this "
                    "task. Do not create test files. If the requested change "
                    "is complete, declare done."
                )
            return (
                "ERROR: no tests/ directory in project "
                f"({root.name}). Create tests/ before requesting "
                "the test suite run."
            )
        except Exception as e:
            return f"ERROR running test suite: {e}"

    # ----- 18. lint_code -----
    def lint_code(self, path: str) -> str:
        """Controlli statici su un file: py_compile + Bandit + Mypy.

        Bandit e Mypy girano SEMPRE nel sandbox (via `_run`). Se non sono
        installati vengono segnalati con un errore istruttivo, il gate
        sintattico resta comunque bloccante.
        """
        try:
            full = safe_project_path(path, self.project_root)
            if not full.exists():
                return f"ERROR: file not found: {path}"

            # 1. Sintassi (bloccante)
            import py_compile
            try:
                py_compile.compile(str(full), doraise=True)
            except SyntaxError as e:
                return f"SYNTAX ERROR in {path}:\n{str(e)}"

            report = [f"SYNTAX OK: {path}"]

            # 2. Bandit (analisi sicurezza statica)
            try:
                rel = str(full.relative_to(self.project_root))
                r = self._run(
                    [sys.executable, "-m", "bandit", "-q", "-f", "text", rel],
                    timeout=120, cwd=self.project_root,
                )
                if "No module named bandit" in r:
                    report.append(
                        "BANDIT: skipped (not installed). "
                        "Partial static gate: py_compile only."
                    )
                elif "No issues identified." in r or "Total issues: 0" in r:
                    report.append("BANDIT OK: no security issues.")
                else:
                    snippet = r.strip()[:800]
                    report.append(f"BANDIT ISSUES:\n{snippet}")
            except Exception as e:
                report.append(f"BANDIT: execution error: {e}")

            # 3. Mypy (tipi statici, best-effort)
            try:
                rel = str(full.relative_to(self.project_root))
                r = self._run(
                    [sys.executable, "-m", "mypy", "--no-error-summary", rel],
                    timeout=120, cwd=self.project_root,
                )
                if "No module named mypy" in r:
                    report.append(
                        "MYPY: skipped (not installed). "
                        "Type check not run."
                    )
                elif "Success: no issues found" in r or r.strip().endswith("exit_code=0"):
                    report.append("MYPY OK: no type errors.")
                else:
                    snippet = r.strip()[:800]
                    report.append(f"MYPY ISSUES:\n{snippet}")
            except Exception as e:
                report.append(f"MYPY: execution error: {e}")

            return "\n".join(report)
        except Exception as e:
            return f"ERROR linting {path}: {e}"

    # ----- 13.5. diary_llm (diario di bordo LLM) -----
    def diary_llm(self, task_id: str, content: str) -> str:
        """Diario di bordo LLM (Cycle 53): scrive l'apprendimento di un task.

        L'LLM usa questo tool al termine di un task per lasciare tutto il
        necessario per risolvere/ottimizzare (problem, context, attempts,
        failures, learnings, optimization). Persistenza: state/diary/<task>.md.
        """
        try:
            if not isinstance(content, str) or len(content) > self.max_output:
                return (f"ERROR: diary entry too long ({len(content) if isinstance(content, str) else 0} chars)."
                        f" Max {self.max_output}.")
            task_id_safe = "".join(
                c for c in str(task_id) if c.isalnum() or c in "-_"
            )[:64] or "task"
            diary_dir = Path(self.cfg["paths"]["state_dir"]).resolve() / "diary"
            diary_dir.mkdir(parents=True, exist_ok=True)
            p = diary_dir / f"{task_id_safe}.md"
            p.write_text(
                f"# LLM diary — task {task_id_safe}\n\n{content}\n",
                encoding="utf-8",
            )
            self.log.info(f"diary_llm: task {task_id_safe} saved to {p}")
            return f"OK: diary saved to {p}"
        except Exception as e:
            return f"ERROR: diary_llm failed: {e}"

    # ----- 14. patch_code -----

    def show_symbol(self, path: str, name: str) -> str:
        """Mostra il blocco di una funzione/classe (best-effort, python)."""
        try:
            full = safe_project_path(path, self.project_root)
        except SecurityError as exc:
            return f"ERROR: {exc}"
        if not full.exists() or full.is_dir():
            return f"ERROR: file not found: {path}"
        try:
            lines = full.read_text(encoding="utf-8", errors="replace").splitlines()
        except Exception as e:
            return f"ERROR: {e}"
        name = str(name).strip()
        if not name:
            return "ERROR: name is required"
        start = None
        indent = 0
        for i, line in enumerate(lines):
            m = re.match(r'^(\s*)(def|class)\s+' + re.escape(name) + r'\b', line)
            if m:
                start = i
                indent = len(m.group(1))
                break
        if start is None:
            return f"ERROR: symbol not found: {name}"
        end = len(lines)
        for j in range(start + 1, len(lines)):
            line = lines[j]
            if not line.strip():
                continue
            cur = len(line) - len(line.lstrip(' '))
            if cur <= indent and re.match(r'^\s*(def|class)\s+\w+', line):
                end = j
                break
        block = "\n".join(lines[start:end]).rstrip()
        return block[:8000]

    def add_docstring(self, path: str, function_name: str, docstring: str) -> str:
        """Inserisce una docstring in una funzione Python (deterministico)."""
        try:
            full = safe_project_path(path, self.project_root)
        except SecurityError as exc:
            return f"ERROR: {exc}"
        if not full.exists() or full.is_dir():
            return f"ERROR: file not found: {path}"
        try:
            text = full.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            return f"ERROR: {e}"
        lines = text.splitlines()
        fn = str(function_name).strip()
        doc = str(docstring).strip().strip(chr(34) + chr(39))
        if not fn:
            return "ERROR: function_name is required"
        # Rifiuta "docstring" che sono in realta' codice (il 3B passa
        # l'intera funzione): verrebbe inserita una docstring con dentro
        # def/return, file corrotto ma sintatticamente valido (minimal-02).
        _code_like = any(
            re.match(r"^\s*(?:def|class|return|import|from|@)\b", ln)
            for ln in doc.splitlines()
        ) or (chr(34) * 3 in doc) or (chr(39) * 3 in doc)
        if not doc or _code_like:
            return (
                "ERROR: docstring must be a plain-text description "
                f"(e.g. add_docstring(path, '{fn}', 'Describe {fn}.')), "
                "not code or another function definition.")
        idx = None
        def_indent = ""
        for i, line in enumerate(lines):
            m = re.match(r'^(\s*)def\s+' + re.escape(fn) + r'\b', line)
            if m:
                idx = i
                def_indent = m.group(1)
                break
        if idx is None:
            return f"ERROR: function not found: {fn}"
        j = idx + 1
        while j < len(lines) and lines[j].strip() == "":
            j += 1
        if j < len(lines):
            s = lines[j].lstrip()
            if s.startswith(chr(34)*3) or s.startswith(chr(39)*3):
                return "OK: docstring already present"
        body_indent = def_indent + "    "
        doc_line = body_indent + chr(34)*3 + doc + chr(34)*3
        new_lines = lines[:idx+1] + [doc_line] + lines[idx+1:]
        new_text = "\n".join(new_lines) + ("\n" if text.endswith("\n") else "")
        try:
            full.write_text(new_text, encoding="utf-8")
        except Exception as e:
            return f"ERROR: {e}"
        extra = self._track_python(path)
        msg = f"OK: docstring added to {fn} in {path}"
        if extra:
            msg += "\n" + extra
        return msg

    def verify_file_contains(self, path: str, marker: str):
        """Verifica se un file contiene marker. Ritorna True/False."""
        try:
            full = safe_project_path(path, self.project_root)
        except SecurityError as exc:
            return f"ERROR: {exc}"
        if not full.exists() or full.is_dir():
            return False
        try:
            text = full.read_text(encoding="utf-8", errors="replace")
        except Exception:
            return False
        return str(marker) in text

    def patch_code(self, path: str, old_text: str, new_text: str) -> str:
        """Modifica una porzione specifica di un file (alias atomico di edit_file)."""
        result = self.edit_file(path, old_text, new_text, replace_all=False)
        if result.startswith("OK: edited "):
            return result.replace("OK: edited ", "OK: patch applicata a ", 1)
        return result


    # ----- diagnose_file (diagnostica rapida post-edit) -----
    def diagnose_file(self, path: str) -> str:
        """Diagnostica rapida: py_compile per .py + ruff se disponibile (best-effort)."""
        import py_compile
        try:
            full = safe_project_path(path, self.project_root)
        except SecurityError as exc:
            return f"ERROR: {exc}"
        if not full.exists() or not full.is_file():
            return f"ERROR: file not found: {path}"
        rel = full.relative_to(self.project_root).as_posix()
        lines = [f"DIAG {rel}"]
        if full.suffix == ".py":
            try:
                py_compile.compile(str(full), doraise=True)
                lines.append("PY_COMPILE OK")
            except py_compile.PyCompileError as e:
                return f"ERROR: PY_COMPILE FAILED for {rel}: {e.msg}"
            # ruff opzionale
            try:
                r = self._run(["ruff", "check", "--quiet", rel], timeout=30, cwd=self.project_root)
                if "not found" in r.lower() or "no such file" in r.lower():
                    lines.append("RUFF SKIP (not installed)")
                elif r.strip() == "" or r.startswith("OK"):
                    lines.append("RUFF OK")
                else:
                    lines.append("RUFF:\n" + r.strip()[:1200])
            except Exception as e:
                lines.append(f"RUFF SKIP ({e})")
            # pyright opzionale (LSP-like static typing)
            try:
                r = self._run(["pyright", rel], timeout=45, cwd=self.project_root)
                low = r.lower()
                if "not found" in low or "no such file" in low:
                    lines.append("PYRIGHT SKIP (not installed)")
                elif "0 errors" in low:
                    lines.append("PYRIGHT OK")
                else:
                    # estrai righe utili
                    keep = []
                    for ln in r.splitlines():
                        if "error:" in ln.lower() or "warning:" in ln.lower():
                            keep.append(ln.strip())
                        if len(keep) >= 12:
                            break
                    lines.append("PYRIGHT:\n" + ("\n".join(keep)[:1200] if keep else r.strip()[:1200]))
            except Exception as e:
                lines.append(f"PYRIGHT SKIP ({e})")
        else:
            lines.append("No python diagnostics (non-.py)")
        if lines and lines[-1].startswith("ERROR:"):
            pass
        if full.suffix == ".py":
            lines.append("ACTION: if errors remain, run run_tests(target='tests') or a specific test file.")
        return "\n".join(lines)

    # ----- web_fetch (opzionale, sicuro, sola lettura) -----
    def _web_allowed(self, url: str) -> tuple[bool, str]:
        try:
            from urllib.parse import urlparse
            p = urlparse(str(url or ""))
            dom = (p.netloc or "").lower()
            allow = self.cfg.get("security", {}).get("web_allowed_domains", [])
            if allow:
                allow = [str(x).lower() for x in allow if str(x).strip()]
                if not any(dom == a or dom.endswith("." + a) for a in allow):
                    return False, f"domain not allowed: {dom}"
            # rate limit semplice
            now = time.time()
            rl = getattr(self, "_web_last_ts", [])
            window = int(self.cfg.get("security", {}).get("web_rate_window_s", 60) or 60)
            max_calls = int(self.cfg.get("security", {}).get("web_rate_max_calls", 20) or 20)
            rl = [x for x in rl if now - x < window]
            if len(rl) >= max_calls:
                self._web_last_ts = rl
                return False, f"rate limit exceeded ({len(rl)}/{max_calls} in {window}s)"
            rl.append(now)
            self._web_last_ts = rl
            return True, ""
        except Exception as e:
            return False, str(e)

    def web_fetch(self, url: str, max_bytes: int = 20000) -> str:
        """Scarica una URL http/https (sola lettura, limite dimensione)."""
        try:
            enabled = bool(self.cfg.get("security", {}).get("web_fetch_enabled", False))
            if not enabled:
                return "ERROR: web_fetch disabled by config (security.web_fetch_enabled=false)"
            import urllib.request
            from urllib.parse import urlparse
            u = str(url or "").strip()
            p = urlparse(u)
            if p.scheme not in ("http", "https"):
                return "ERROR: only http/https URLs are allowed"
            if not p.netloc:
                return "ERROR: invalid URL"
            ok_dom, why = self._web_allowed(u)
            if not ok_dom:
                return f"ERROR: web_fetch blocked: {why}"
            max_bytes = max(1024, min(int(max_bytes or 20000), 200000))
            req = urllib.request.Request(u, headers={"User-Agent": "byte-swarmy/1.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                raw = resp.read(max_bytes + 1)
                ctype = resp.headers.get("Content-Type", "")
            truncated = len(raw) > max_bytes
            if truncated:
                raw = raw[:max_bytes]
            text = raw.decode("utf-8", errors="replace")
            suffix = "\n[...truncated...]" if truncated else ""
            return f"URL: {u}\nContent-Type: {ctype}\n\n{text}{suffix}"
        except Exception as e:
            return f"ERROR web_fetch: {e}"

    def web_search(self, query: str, max_results: int = 5) -> str:
        """Ricerca web best-effort (disabilitata di default)."""
        try:
            sec = self.cfg.get("security", {})
            enabled = bool(sec.get("web_search_enabled", sec.get("web_fetch_enabled", False)))
            if not enabled:
                return "ERROR: web_search disabled by config (security.web_search_enabled/web_fetch_enabled=false)"
            import urllib.request, urllib.parse, re, html
            q = str(query or "").strip()
            if not q:
                return "ERROR: empty query"
            max_results = max(1, min(int(max_results or 5), 10))
            url = "https://duckduckgo.com/html/?q=" + urllib.parse.quote_plus(q)
            req = urllib.request.Request(url, headers={"User-Agent": "byte-swarmy/1.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                raw = resp.read(120000)
            text = raw.decode("utf-8", errors="replace")
            # estrazione semplice link/label
            results = []
            for m in re.finditer(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', text, re.S):
                href = html.unescape(m.group(1))
                title = html.unescape(re.sub("<.*?>", "", m.group(2))).strip()
                if href.startswith("//duckduckgo.com/l/?"):
                    # DDG redirect; keep as-is
                    pass
                results.append(f"- {title}\n  {href}")
                if len(results) >= max_results:
                    break
            if not results:
                return f"SEARCH: {q}\n(no parsed results; try web_fetch on a specific URL)"
            return f"SEARCH: {q}\n" + "\n".join(results)
        except Exception as e:
            return f"ERROR web_search: {e}"

    # ----- web RAG locale (fonti+data+contenuto) -----
    def _web_state_dir(self) -> str:
        return str(self.cfg.get("paths", {}).get("state_dir", "state"))

    def web_ingest(self, url: str, query: str = "", title: str = "", max_bytes: int = 20000) -> str:
        """Scarica una URL e la salva nel mini DB RAG (fonte/data/contenuto)."""
        fetched = self.web_fetch(url, max_bytes=max_bytes)
        if fetched.startswith("ERROR"):
            return fetched
        content = fetched
        # estrai body dopo header
        if "\n\n" in fetched:
            content = fetched.split("\n\n", 1)[1]
        try:
            from CORE.web_rag import upsert_source
            res = upsert_source(self._web_state_dir(), url=url, title=title, query=query, content_text=content, status="ok")
            return f"OK: web_ingest id={res.get('id')} dedup={res.get('dedup')} hash={res.get('hash')} url={url}"
        except Exception as e:
            return f"ERROR web_ingest: {e}"

    def web_sources(self, limit: int = 20) -> str:
        """Elenca fonti web salvate nel mini DB."""
        try:
            from CORE.web_rag import list_sources
            rows = list_sources(self._web_state_dir(), limit=limit)
            if not rows:
                return "(no web sources)"
            lines = ["WEB SOURCES:"]
            for r in rows:
                ts = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(r.get('fetched_at') or 0))
                lines.append(f"- [{r.get('id')}] {ts} {r.get('domain')} hash={r.get('content_hash')} len={r.get('content_len')} {r.get('url')}")
            return "\n".join(lines)
        except Exception as e:
            return f"ERROR web_sources: {e}"

    def web_rag_search(self, query: str, limit: int = 5) -> str:
        """Cerca nelle fonti web salvate (RAG locale)."""
        try:
            from CORE.web_rag import search_sources
            rows = search_sources(self._web_state_dir(), query=query, limit=limit)
            if not rows:
                return "(no matches)"
            lines = [f"WEB RAG RESULTS for: {query}"]
            for r in rows:
                ts = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(r.get('fetched_at') or 0))
                snippet = str(r.get('snippet') or '').replace('\n',' ')[:240]
                lines.append(f"- [{r.get('id')}] {ts} {r.get('url')}\n  {snippet}")
            return "\n".join(lines)
        except Exception as e:
            return f"ERROR web_rag_search: {e}"

    def _preexec(self, timeout: int):
        """Limiti per processo (Linux/Unix)."""
        max_mem = self.max_memory_mb * 1024 * 1024
        max_file = self.max_file_limit

        def _limit() -> None:  # eseguito nel figlio prima di exec
            try:
                resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
            except (ValueError, OSError):
                pass
            try:
                resource.setrlimit(resource.RLIMIT_CPU, (timeout, timeout + 2))
            except (ValueError, OSError):
                pass
            try:
                resource.setrlimit(resource.RLIMIT_FSIZE, (max_file, max_file))
            except (ValueError, OSError):
                pass
            try:
                resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
            except (ValueError, OSError):
                pass
            try:
                resource.setrlimit(resource.RLIMIT_AS, (max_mem, max_mem))
            except (ValueError, OSError):
                pass

        return _limit

    def _sandbox_argv(self, argv: Sequence[str]) -> list[str]:
        """Mappa un argv host → argv visibile dentro il sandbox.

        `sys.executable` e i path assoluti sotto project_root NON esistono
        dentro bwrap (progetto montato in /workspace, venv in /opt/venv).
        Senza questa traduzione bandit/mypy/run_test_suite falliscono con
        "bwrap: execvp ... No such file or directory".
        """
        root = Path(self.project_root).resolve()
        out: list[str] = []
        for i, a in enumerate(argv):
            s = str(a)
            if i == 0 and (s == sys.executable or s.startswith(sys.prefix)):
                out.append(sandbox.python_executable())
                continue
            p = Path(s)
            if p.is_absolute():
                try:
                    rel = p.resolve().relative_to(root)
                    out.append(f"{sandbox.WORKSPACE}/{rel.as_posix()}")
                    continue
                except (ValueError, OSError):
                    pass
            out.append(s)
        return out

    def _run(self, argv: Sequence[str], timeout: int,
             cwd: Optional[Path] = None) -> str:
        """Esegue argv dentro il sandbox bubblewrap, senza shell.

        Fail closed: se bubblewrap non è disponibile il comando non viene
        eseguito sull'host e l'evento viene registrato come CRITICAL.
        """
        # M7: quota disco — non avviare comandi con project/ satura.
        guard = self._disk_guard()
        if guard:
            return guard

        # 3. Sandbox opzionale: se disabilitato, esegui direttamente
        sandbox_enabled = self.cfg.get("safety", {}).get("sandbox_enabled", True)
        if not sandbox_enabled:
            try:
                proc = subprocess.Popen(
                    argv,
                    cwd=str(cwd or self.project_root),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    start_new_session=True,
                    preexec_fn=self._preexec(timeout),
                )
                stdout, stderr = proc.communicate(timeout=timeout)
                stdout = self._truncate(stdout or "")
                stderr = self._truncate(stderr or "")
                return (
                    f"exit_code={proc.returncode}\n"
                    f"--- stdout ---\n{stdout}\n"
                    f"--- stderr ---\n{stderr}"
                )
            except Exception as e:
                return f"ERROR: {e}"

        try:
            workdir = sandbox.sandbox_workdir(cwd, self.project_root)
            cmd, env = sandbox.build_command(
                self._sandbox_argv(argv), self.project_root, workdir=workdir,
            )
        except sandbox.SandboxError as exc:
            self._audit(
                "sandbox_unavailable",
                f'cmd="{self._q(" ".join(str(a) for a in argv))}" '
                f'reason="{self._q(exc)}" action="fail-closed"',
                "CRITICAL",
            )
            return (
                "ERROR: sandbox not available, command NOT executed "
                "(fail closed).\n"
                f"Detail: {exc}\n"
                "Install bubblewrap with: sudo apt install bubblewrap"
            )

        try:
            proc = subprocess.Popen(
                cmd,
                cwd=str(self.project_root),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                start_new_session=True,
                preexec_fn=self._preexec(timeout),
            )
        except FileNotFoundError:
            return f"ERROR: command not found: {argv[0]} (or bwrap missing)"
        except Exception as e:
            return f"ERROR: cannot execute {argv[0]}: {e}"

        try:
            stdout, stderr = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                proc.kill()
            try:
                stdout, stderr = proc.communicate(timeout=5)
            except Exception:
                stdout, stderr = "", ""
            self._audit("resource_limit", f'limit=timeout value={timeout}s',
                        "WARNING")
            return f"ERROR: timeout after {timeout}s (process terminated)"

        stdout = self._truncate(stdout or "")
        stderr = self._truncate(stderr or "")

        # bwrap riporta così un eseguibile assente nel sandbox: traduci in un
        # errore istruttivo per i modelli piccoli.
        if proc.returncode != 0 and "bwrap: execvp" in stderr:
            missing = str(argv[0])
            for line in stderr.splitlines():
                if "bwrap: execvp" in line:
                    missing = line.split("execvp", 1)[1].strip().rstrip(":")
                    break
            return (
                f"ERROR: command not available in the sandbox: {missing}\n"
                "Check the name (e.g. 'python3', 'gcc') and retry with a "
                "single simple command."
            )

        return (
            f"exit_code={proc.returncode}\n"
            f"--- stdout ---\n{stdout}\n"
            f"--- stderr ---\n{stderr}"
        )

    def _truncate(self, text: str) -> str:
        if len(text) <= self.max_output:
            return text
        half = self.max_output // 2
        return text[:half] + TRUNCATED + text[-half:]

    def _project_disk_mb(self) -> int:
        """Usa cumulata in MB dei file in project/ (non .git)."""
        total = 0
        for root, dirs, files in os.walk(self.project_root):
            if ".git" in dirs:
                dirs.remove(".git")
            for name in files:
                try:
                    total += os.path.getsize(os.path.join(root, name))
                except OSError:
                    continue
        return total // (1024 * 1024)

    def _disk_guard(self) -> str:
        """Rifiuta l'esecuzione se project/ supera la quota (M7)."""
        used = self._project_disk_mb()
        if used >= self.max_project_mb:
            self._audit(
                "resource_limit",
                f'project_size={used}MB limit={self.max_project_mb}MB',
                "WARNING",
            )
            return (
                f"ERROR: project/ disk quota exceeded "
                f"({used} MB >= limit {self.max_project_mb} MB). "
                "Delete large temporary files in project/ and retry."
            )
        return ""

    # ----- 23. inspect_usb_devices -----
    def inspect_usb_devices(self) -> str:
        """Returns detailed information about connected USB devices."""
        try:
            r = self._run(["lsusb", "-v"], timeout=20, cwd=self.project_root)
            return r if r.strip() else "(no USB devices found)"
        except Exception as e:
            return f"ERROR inspecting USB: {e}"

    # ----- 24. capture_usb_traffic(bus, duration) -----
    def capture_usb_traffic(self, bus: str, duration: int = 5) -> str:
        """Captures USB traffic on a specific bus for a duration using tshark."""
        try:
            cmd = [
                "tshark", "-i", f"usbmon{bus}",
                "-a", f"duration:{duration}",
                "-c", "100",
                "-T", "text"
            ]
            r = self._run(cmd, timeout=duration + 10, cwd=self.project_root)
            return r if r.strip() else "(no traffic captured on this bus)"
        except Exception as e:
            return f"ERROR capturing USB traffic: {e}"

    def _safe_ref(self, ref: str) -> Optional[str]:
        """Validates a git reference to prevent injection attacks."""
        if not ref:
            return None
        if validate_chars(ref, "ref"):
            return ref
        return None
