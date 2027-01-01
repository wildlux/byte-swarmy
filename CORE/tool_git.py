# -*- coding: utf-8 -*-
"""Mixin ToolSet: operazioni git (sandbox project/)."""

from __future__ import annotations

from CORE.tool_support import PROTECTED_BRANCHES


class ToolGitMixin:
    def git_commit(self, message: str) -> str:
        """Snapshot transazionale. Aggiunge tutto e committa."""
        if not isinstance(message, str):
            message = str(message)
        message = " ".join(message.split())[:500] or "auto"
        try:
            self._run(["git", "add", "-A"], timeout=15, cwd=self.project_root, expose_git=True)
            r = self._run(
                ["git", "commit", "-m", message, "--allow-empty"],
                timeout=15, cwd=self.project_root, expose_git=True,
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
            r = self._run(["git", "diff", rev], timeout=20, cwd=self.project_root, expose_git=True)

            # Se l'output contiene 'exit_code=0' ma è vuoto, significa che non c'è diff.
            # Se contiene un errore di git, lo restituiamo.
            if "exit_code=0" in r:
                stdout = r.split("--- stdout ---")[1].split("--- stderr ---")[0].strip()
                return stdout if stdout else "(no diff)"

            return r
        except Exception as e:
            return f"ERROR git_diff: {e}"

    # ----- 6. search (grep ricorsivo) -----
    def git_status(self) -> str:
        """Stato del repo: file modificati/non tracciati."""
        try:
            r = self._run(["git", "status", "--porcelain"],
                          timeout=10, cwd=self.project_root, expose_git=True)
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
                          timeout=10, cwd=self.project_root, expose_git=True)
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
                                 timeout=10, cwd=self.project_root, expose_git=True)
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
            r = self._run(cmd, timeout=10, cwd=self.project_root, expose_git=True)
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
                timeout=30, cwd=self.project_root, expose_git=True,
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
                             timeout=10, cwd=self.project_root, expose_git=True) or "(no remotes)"
        except Exception as e:
            return f"ERROR git_remote: {e}"

