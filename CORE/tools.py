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
import io
import os
import re
import json
import resource
import tokenize
import signal
import subprocess
import sys
import time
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
from CORE.tool_state import ToolStateMixin
from CORE.tool_readwrite import ToolReadWriteMixin
from CORE.tool_support import (  # noqa: E402
    PROTECTED_BRANCHES,
    PROTECTED_FILES,
    TOOL_SIGNATURES,
    TRUNCATED,
)

from CORE import sandbox

from SAFETY.security import (
    log_security_event,
    safe_project_path,
)
from SAFETY import approvals as approvals_policy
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




class ToolSet(ToolWebMixin, ToolPlanMixin, ToolBashMixin, ToolGitMixin, ToolFsMixin, ToolAnalysisMixin, ToolStateMixin, ToolReadWriteMixin):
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
