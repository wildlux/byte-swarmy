# -*- coding: utf-8 -*-
"""Mixin ToolSet: ricerca/lista/cancella/sposta/slice file (project/)."""

from __future__ import annotations

import os
from pathlib import Path

from SAFETY.security import SecurityError, is_sensitive_path, safe_project_path
from CORE.regex_controller import validate_chars
from CORE.tool_support import GREP_EXCLUDES, PROTECTED_FILES, TRUNCATED


class ToolFsMixin:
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
