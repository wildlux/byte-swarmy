# -*- coding: utf-8 -*-
"""Mixin ToolSet: piano/todo agente (state/agent_plan.json)."""

from __future__ import annotations

import json
import time
from pathlib import Path


class ToolPlanMixin:
    def _plan_path(self) -> Path:
        state = Path(self.cfg.get("paths", {}).get("state_dir", "state"))
        return state / "agent_plan.json"

    def plan_read(self) -> str:
        """Legge il piano/todo corrente dell'agente."""
        p = self._plan_path()
        if not p.exists():
            return "PLAN: empty"
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            items = data.get("items", []) if isinstance(data, dict) else []
            if not items:
                return "PLAN: empty"
            lines = ["PLAN:"]
            for i, it in enumerate(items, 1):
                if isinstance(it, dict):
                    status = it.get("status", "todo")
                    text = it.get("text", "")
                else:
                    status, text = "todo", str(it)
                lines.append(f"{i}. [{status}] {text}")
            return "\n".join(lines)
        except Exception as e:
            return f"ERROR reading plan: {e}"

    def plan_update(self, items: list) -> str:
        """Aggiorna il piano/todo. items: lista di stringhe o {text,status}."""
        p = self._plan_path()
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            norm = []
            for it in (items or []):
                if isinstance(it, dict):
                    norm.append({
                        "text": str(it.get("text", ""))[:500],
                        "status": str(it.get("status", "todo"))[:30],
                    })
                else:
                    norm.append({"text": str(it)[:500], "status": "todo"})
            payload = {"updated_at": time.time(), "items": norm}
            p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            return self.plan_read()
        except Exception as e:
            return f"ERROR updating plan: {e}"

    def plan_clear(self) -> str:
        """Svuota il piano/todo agente."""
        p = self._plan_path()
        try:
            if p.exists():
                p.unlink()
            return "PLAN: cleared"
        except Exception as e:
            return f"ERROR clearing plan: {e}"

