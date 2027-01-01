# -*- coding: utf-8 -*-
"""Mixin ToolSet: runtime sandbox/run/preexec + helper runtime."""

from __future__ import annotations

import os
import resource
import signal
import subprocess
import sys
from pathlib import Path
from typing import Optional, Sequence

from CORE.regex_controller import validate_chars
from CORE.tool_support import TRUNCATED
from CORE import sandbox



class ToolRuntimeMixin:
    def _preexec(self, timeout: int | None):
        """Limiti per processo (Linux/Unix). timeout=None: no CPU limit (bg)."""
        max_mem = self.max_memory_mb * 1024 * 1024
        max_file = self.max_file_limit

        def _limit() -> None:  # eseguito nel figlio prima di exec
            try:
                resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
            except (ValueError, OSError):
                pass
            if timeout is not None:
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

