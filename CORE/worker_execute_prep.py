# -*- coding: utf-8 -*-
"""Mixin Worker: prepare task before execute loop (Blocco 9a)."""

from __future__ import annotations

from CORE.worker_support import _looks_like_file_path


class WorkerExecutePrepMixin:
    def _suggest_auto_tools(self, task: dict) -> dict:
        """Auto-tool: rileva tool pertinenti al task (keyword) e li
        aggiunge al contesto come suggerimento. Fail-open."""
        try:
            from CORE.auto_tool import detect_names
            _task_text = (str(task.get("title", "")) + " "
                          + str(task.get("description", "")))
            _available = (list(self.tools.allowed_tools())
                          if hasattr(self.tools, "allowed_tools") else None)
            _auto = detect_names(_task_text, available=_available)
            _doc_task = ("docstring" in _task_text.lower()
                         and (_available is None
                              or "add_docstring" in _available))
            if _doc_task and "add_docstring" not in _auto:
                _auto.insert(0, "add_docstring")
            if _auto:
                self.log.info("[auto_tool] suggeriti per il task: %s", _auto)
                task = dict(task)
                _suffix = ("\n\nSuggested tools (auto): "
                           + ", ".join(_auto))
                if _doc_task:
                    _suffix += ("\nRULE: use add_docstring(path, "
                                "function_name, docstring); do NOT rewrite "
                                "the file with write_file.")
                task["description"] = (
                    str(task.get("description", "")) + _suffix)
        except Exception as _e:
            self.log.debug("[auto_tool] fallito: %s", _e)
        return task

    def _inject_workspace_snapshot(self, task: dict) -> dict:
        """Snapshot workspace per task di refactor/fix su codice esistente.
        Generico (nessun hardcode): espone i file già presenti così il
        modello piccolo sa cosa modificare senza indovinare.
        """
        try:
            _text = f"{task.get('title', '')} {task.get('description', '')}".lower()
            _needs_ctx = any(k in _text for k in (
                "refactor", "rifattoriz", "modifica", "fix", "bug",
                "estrai", "extract", "modulo", "module", "classe",
                "class", "esistente", "existing"))
            if _needs_ctx:
                _snap = self._workspace_snapshot()
                if _snap and "[workspace files]" not in str(task.get("description", "")):
                    task = dict(task)
                    task["description"] = str(task.get("description", "")).rstrip() + "\n\n" + _snap
        except Exception as _e:
            self.log.debug("[workspace_snapshot] fail-open: %s", _e)
        return task

    def _select_react_model(self, task: dict) -> str:
        """M9 routing per ReAct: decide quale modello esegue il loop.
        Fail-open totale: se qualcosa manca resta self.model_key."""
        routed_key, _route_level, route_reason = self._route_model_key(task)
        if route_reason:
            self.log.info(f"[{self.agent_id}] [routing] {route_reason}")
            self.memory.add_event({
                "type": "routing_decision",
                "content": route_reason,
                "model": routed_key,
                "base_model": self.model_key,
            })
        return routed_key

    def _activate_plugin_for_task(self, task: dict) -> None:
        """A5: plugin match + allow-list per-task. Fail-open."""
        self._active_plugin = self._match_plugin(task)
        if self._active_plugin is not None:
            self._plugin_allowlist = self._plugin_tool_names(self._active_plugin)
            self.log.info(
                f"[{self.agent_id}] plugin attivo: "
                f"{self._active_plugin['id']} "
                f"({len(self._plugin_allowlist)} tool)")

    def _init_task_plan(self, task: dict, prompt: str) -> str:
        """C1: planner unico — checklist deterministica del task."""
        import CORE.task_plan as task_plan_module
        self.task_plan = task_plan_module.build_task_plan(task, self.tools)
        _plan_text = self.task_plan.to_prompt()
        if _plan_text:
            prompt = prompt.rstrip() + "\n\n" + _plan_text
        if self.task_plan.missing():
            self.log.info(
                f"[{self.agent_id}] planner: checklist con "
                f"{len(self.task_plan.missing())} item obbligatori")
        return prompt

    def _normalize_write_tool_args(self, tool_name, args):
        """Adatta forme argomento dei piccoli modelli (envelope/patch_code 2-arg) a write_file."""
        # tool sconosciuto ma forma (path, content) -> write_file
        if (isinstance(tool_name, str)
                and tool_name not in self.tools.allowed_tools()
                and len(args) == 2
                and all(isinstance(a, str) for a in args)
                and _looks_like_file_path(args[0])):
            self.log.info(f"[{self.agent_id}] envelope (path, content) -> write_file")
            return "write_file", list(args)

        # patch_code(path, content) senza old_text -> write_file
        _raw_canon = str(self.TOOL_CODE_MAP.get(str(tool_name), tool_name))
        if (_raw_canon == "patch_code"
                and len(args) == 2
                and all(isinstance(a, str) for a in args)
                and _looks_like_file_path(args[0])):
            self.log.info(f"[{self.agent_id}] patch_code(path, content) -> write_file")
            return "write_file", list(args)
        return tool_name, args

    def _handle_max_steps(self, task: dict, wrote_file: bool, last_tool_result: str,
                          _allow_think_retry: bool) -> str:
        """Fallback/errore a fine loop: successo soft se ha scritto file, altrimenti retry think=false o errore."""
        if wrote_file:
            self.log.info(f"[{self.agent_id}] max steps reached but file was written, declaring done")
            self.memory.add_event({"type": "fallback_done", "content": "file written but no explicit done"})
            return f"COMPLETED (fallback): file written. Last tool result: {last_tool_result[:200]}"

        self.memory.add_event({"type": "max_steps_reached"})
        # Regola: se fallisce per max-steps e think non è già disattivato, riprova una volta senza thinking.
        if _allow_think_retry:
            try:
                _cfg = self.models.models_cfg.get(self.model_key, {}) if hasattr(self.models, "models_cfg") else {}
                _think = _cfg.get("think", None)
            except Exception:
                _think = None
            if _think is not False:
                self.log.info(f"[{self.agent_id}] max steps reached: retry once with think=false")
                _old = "__MISSING__"
                try:
                    if hasattr(self.models, "models_cfg") and self.model_key in self.models.models_cfg:
                        _old = self.models.models_cfg[self.model_key].get("think", "__MISSING__")
                        self.models.models_cfg[self.model_key]["think"] = False
                    return self.execute(task, _allow_think_retry=False)
                finally:
                    try:
                        if _old == "__MISSING__":
                            self.models.models_cfg[self.model_key].pop("think", None)
                        else:
                            self.models.models_cfg[self.model_key]["think"] = _old
                    except Exception:
                        pass
        return "ERROR: max steps reached without completion"

    def _compute_step_budget(self, task: dict) -> tuple[int, int]:
        """Calcola (max_steps, max_steps_cap) per il loop ReAct."""
        # MAX_STEPS dinamico via tuner (se disponibile), altrimenti default.
        try:
            _tuner = getattr(self.models, "llm_tuner", None)
            _max_steps = _tuner.get_max_steps() if _tuner is not None else self.MAX_STEPS
        except Exception:
            _max_steps = self.MAX_STEPS
        _max_steps = max(2, min(12, int(_max_steps)))
        # Task docstring semplici: pochi step, ma lasciare margine al breaker+retry.
        _task_text = (str((task or {}).get("title", "")) + " " + str((task or {}).get("description", ""))).lower()
        _allowed = set(self.tools.allowed_tools()) if hasattr(self.tools, "allowed_tools") else set()
        if "docstring" in _task_text and "add_docstring" in _allowed:
            _max_steps = min(_max_steps, 8)
        _max_steps_cap = 20  # hard cap; adaptive boost può salire fino a qui
        return _max_steps, _max_steps_cap
