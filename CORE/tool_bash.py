# -*- coding: utf-8 -*-
"""Mixin ToolSet: run_bash + processi background (sandbox)."""

from __future__ import annotations

import os
import shlex
import signal
import subprocess
import time
from pathlib import Path

from SAFETY.security import (
    SecurityError,
    allowed_commands_text,
    normalize_bash_argv,
    safe_project_path,
    validate_bash_command,
)
from CORE.tool_support import GREP_EXCLUDES
from CORE import sandbox


class ToolBashMixin:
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

    def cleanup_background_processes(self) -> list[str]:
        """Ferma tutti i processi background (Fase 3: no processi orfani a fine task)."""
        stopped = []
        for pid in list(self._bg_procs().keys()):
            res = self.bash_stop(pid)
            stopped.append(f"{pid}:{res[:60]}")
        return stopped

    def run_bash_bg(self, cmd: str, cwd: str = ".") -> str:
        """Avvia un comando lungo in background (sandbox project/).

        SEC-01: passa da bubblewrap come run_bash (fail-closed).
        """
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

        guard = self._disk_guard()
        if guard:
            return guard

        try:
            workdir = sandbox.sandbox_workdir(run_cwd, self.project_root)
            sandbox_cmd, env = sandbox.build_command(
                self._sandbox_argv(argv), self.project_root, workdir=workdir,
                tasks_max=int(getattr(self, "max_nproc", 256) or 256),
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
                sandbox_cmd,
                cwd=str(self.project_root),
                stdin=subprocess.DEVNULL,
                stdout=fh,
                stderr=subprocess.STDOUT,
                env=env,
                start_new_session=True,
                preexec_fn=self._preexec(None),
            )
            proc_id = f"bg_{proc.pid}"
            procs[proc_id] = {"proc": proc, "log": str(log_path), "fh": fh,
                              "cmd": cmd, "cwd": str(run_cwd), "started": time.time()}
            return f"OK: started {proc_id} pid={proc.pid} log={log_path}"
        except FileNotFoundError:
            return "ERROR: command not found: bwrap (or sandbox executable missing)"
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
