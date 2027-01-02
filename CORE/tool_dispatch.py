# -*- coding: utf-8 -*-
"""Mixin ToolSet: utility dispatch/macro/template."""

from __future__ import annotations

import json

from CORE.tool_support import TOOL_SIGNATURES


class ToolDispatchMixin:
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
        try:
            if isinstance(steps_json, str):
                steps = json.loads(steps_json)
            else:
                steps = list(steps_json)
        except Exception as e:
            return f"ERROR: invalid steps_json: {e}"
        if not isinstance(steps, list) or not steps:
            return "ERROR: steps must be a non-empty list"

        # tool_caller: chiama SOLO i tool allowlistati di questo ToolSet.
        # SECURITY: getattr senza allowlist permetteva a un worker (output
        # LLM non fidato) di invocare qualunque metodo — incluse le funzioni
        # di approvazione (auto-approvazione L2) e i metodi privati (_run,
        # bypass dell'allowlist comandi). Fail-closed sul nome.
        def _tool_caller(name, args):
            if not isinstance(name, str) or name.startswith("_"):
                return f"ERROR: unknown tool '{name}'"
            try:
                allowed = self.allowed_tools()
            except Exception:
                allowed = set()
            if name not in allowed:
                try:
                    from SAFETY.security import log_security_event
                    log_security_event(
                        "blocked_macro_tool",
                        f'tool={name} reason="not in allowed_tools"',
                        "CRITICAL")
                except Exception:
                    pass
                return f"ERROR: unknown tool '{name}'"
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
