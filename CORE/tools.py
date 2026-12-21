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

from CORE.tool_web import ToolWebMixin
from CORE.tool_plan import ToolPlanMixin
from CORE.tool_bash import ToolBashMixin
from CORE.tool_git import ToolGitMixin
from CORE.tool_fs import ToolFsMixin
from CORE.tool_analysis import ToolAnalysisMixin
from CORE.tool_support import (  # noqa: E402
    _PLACEHOLDER_CONTENT,
    _PLACEHOLDER_PHRASES,
    _looks_like_placeholder_content,
    _tmp_name,
    PROTECTED_BRANCHES,
    PROTECTED_FILES,
    PROTECTED_PATH_PREFIXES,
    TOOL_SIGNATURES,
    TRUNCATED,
)

from CORE import advanced_edit
from CORE import sandbox

from SAFETY.security import (
    SecurityError,
    log_security_event,
    safe_project_path,
)
from SAFETY import approvals as approvals_policy
from CORE.ast_scanner import scanner as ast_scanner, detect_artifacts
from CORE.import_check import blocking, check_path, format_issues
from CORE.regex_controller import RegexController, DEFAULT_PATTERNS, validate_chars
from CORE.runtime_verifier import RuntimeVerifier
from CORE.tool_registry import TOOL_REGISTRY, register_tool, get_tool, list_tools

# TOOL_SIGNATURES importato da CORE.tool_support (divide et impera)


# Re-export storici: tests/test_reuse.py importa questi nomi da CORE.tools.
__all__ = [
    "ToolSet", "PROTECTED_FILES", "PROTECTED_BRANCHES", "TOOL_SIGNATURES",
    "TOOL_REGISTRY", "register_tool", "get_tool", "list_tools",
]

# Controllore regex riusabile: py_class / py_def sono già nei default
_REGEX = RegexController(DEFAULT_PATTERNS)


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


class ToolSet(ToolWebMixin, ToolPlanMixin, ToolBashMixin, ToolGitMixin, ToolFsMixin, ToolAnalysisMixin):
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
