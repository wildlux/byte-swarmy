# -*- coding: utf-8 -*-
"""Mixin ToolSet: operazioni git (sandbox project/)."""

from __future__ import annotations

import shlex

from SAFETY.security import log_security_event


class ToolGitMixin:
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

