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

import logging
import time
from pathlib import Path

log = logging.getLogger("byte-swarmy")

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
from CORE.tool_runtime import ToolRuntimeMixin
from CORE.tool_approval import ToolApprovalMixin
from CORE.tool_dispatch import ToolDispatchMixin
from CORE.tool_support import (  # noqa: E402
    PROTECTED_BRANCHES,
    PROTECTED_FILES,
    TOOL_SIGNATURES,
)


from SAFETY.security import (
    log_security_event,
)
from CORE.runtime_verifier import RuntimeVerifier
from CORE.tool_registry import TOOL_REGISTRY, register_tool, get_tool, list_tools

# TOOL_SIGNATURES importato da CORE.tool_support (divide et impera)


# Re-export storici: tests/test_reuse.py importa questi nomi da CORE.tools.
__all__ = [
    "ToolSet", "PROTECTED_FILES", "PROTECTED_BRANCHES", "TOOL_SIGNATURES",
    "TOOL_REGISTRY", "register_tool", "get_tool", "list_tools",
]




class ToolSet(ToolWebMixin, ToolPlanMixin, ToolBashMixin, ToolGitMixin, ToolFsMixin, ToolAnalysisMixin, ToolStateMixin, ToolReadWriteMixin, ToolRuntimeMixin, ToolApprovalMixin, ToolDispatchMixin):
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
        self.max_nproc = int(sec.get("max_nproc", 256))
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
            log.warning("tools: security disabled via config, policy ignored")
        log.debug(
            "tools: ToolSet ready project=%s max_output=%s max_write=%s max_project_mb=%s test_gen=%s",
            self.project_root, self.max_output, self.max_write_bytes, self.max_project_mb, self.test_generation_enabled,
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
        except Exception as e:
            log.debug("tools: USB tools toggle non disponibile (fail-open): %s", e)
        return tools
