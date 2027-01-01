# -*- coding: utf-8 -*-
"""Mixin ToolSet: audit/approvals/disable helper."""

from __future__ import annotations

import json
from pathlib import Path

from SAFETY import approvals as approvals_policy
from SAFETY.security import log_security_event


class ToolApprovalMixin:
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
        except Exception as e:
            # Fail-closed: classificazione non affidabile => blocca.
            self._audit("approval_classify_error",
                        f'tool={tool_name} error="{self._q(e)}"', "ERROR")
            return f"ERROR: approval classification failed (fail-closed): {e}"
        try:
            needs_human = approvals_policy.requires_human(decision.get("level"))
        except Exception as e:
            self._audit("approval_classify_error",
                        f'tool={tool_name} error="{self._q(e)}"', "ERROR")
            return f"ERROR: approval level check failed (fail-closed): {e}"
        if not needs_human:
            return None
        try:
            approved = approvals_policy.is_approved(self.project_root, tool=tool_name, args=list(args or []))
        except Exception as e:
            self._audit("approval_check_error",
                        f'tool={tool_name} error="{self._q(e)}"', "ERROR")
            return f"ERROR: approval check failed (fail-closed): {e}"
        if approved:
            return None
        try:
            rec = approvals_policy.request_approval(
                self.project_root, tool=tool_name, args=list(args or []), decision=decision)
        except Exception as e:
            self._audit("approval_request_error",
                        f'tool={tool_name} error="{self._q(e)}"', "ERROR")
            return f"ERROR: approval request failed (fail-closed): {e}"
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

