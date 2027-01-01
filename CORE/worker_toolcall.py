# -*- coding: utf-8 -*-
"""Mixin Worker: tool-call adapter (Blocco 7)."""

from __future__ import annotations

import json

from typing import Optional

from CORE import tool_contract as tool_contract_module
from SAFETY.security import log_security_event


class WorkerToolCallMixin:
    @classmethod
    def _meta_action_hint(cls, name) -> str:
        if isinstance(name, str) and name.strip().lower() in cls._META_ACTIONS:
            return ("'%s' is not a tool. To move forward use a concrete "
                    "tool: read_file(path) to inspect the file, then "
                    "patch_code(path, old, new) or write_file(path, content)."
                    % name.strip())
        return ""

    def _summarize_result(self, name: str, result: str) -> str:
        """T11/C2: osservazione compressa (fonte unica in tool_contract)."""
        return tool_contract_module.compact_observation(name, result)

    def _parse_action(self, raw: str) -> Optional[dict]:
        # C2: parser unico e testato in CORE/tool_contract.py.
        return tool_contract_module.parse_action(raw)

    def _call_tool(self, name: str, args: list) -> str:
        """Contratto verificato: _call_tool restituisce SEMPRE str.

        Alcuni tool (es. verify_file_contains) ritornano bool: il loop
        ReAct chiama .startswith() sull'output e crashava con
        AttributeError 'bool' object has no attribute 'startswith'
        (misurato: eval-arch-01).
        """
        import time as _time
        t0 = _time.monotonic()
        try:
            raw = self._call_tool_impl(name, args)
        except Exception as e:
            dt = _time.monotonic() - t0
            try:
                self.log.warning("[%s] tool=%s crash dt=%.2fs err=%s", self.agent_id, name, dt, e)
            except Exception:
                pass
            return f"ERROR: tool crash {name}: {e}"
        dt = _time.monotonic() - t0
        out = raw if isinstance(raw, str) else str(raw)
        try:
            if dt >= 2.0 or out.startswith("ERROR"):
                self.log.info("[%s] tool=%s dt=%.2fs err=%s", self.agent_id, name, dt, out.startswith("ERROR"))
        except Exception:
            pass
        return out

    def _call_tool_impl(self, name: str, args: list) -> str:
        # Cancellazione cooperativa (es. timeout subagent): nessun tool
        # deve poter modificare file dopo che il parent ha annullato il figlio.
        cancel_event = getattr(self, "cancel_event", None)
        if cancel_event is not None and cancel_event.is_set():
            return "ERROR: cancelled by parent"
        # USB tools: disabilitati di default, abilitabili da GUI (settings_store)
        if name in ("inspect_usb_devices", "capture_usb_traffic", "usb", "capture"):
            try:
                from GUI.settings_store import get_usb_tools_enabled
                if not get_usb_tools_enabled():
                    return "ERROR: tool disabled. The USB tools (inspect_usb_devices, capture_usb_traffic) are disabled. Enable them in Settings > USB Tools."
            except Exception:
                return "ERROR: tool disabled."
        # T9: normalizza codici brevi → nomi tool completi (guardia: nomi
        # completi passano invariati grazie a TOOL_CODE_MAP aggiornato).
        if isinstance(name, str):
            name = self.TOOL_CODE_MAP.get(name, name)
        # T19: deduplicazione tool call identiche — se il modello ripete
        # la stessa chiamata (nome + args), restituisci il risultato cachato
        # senza re-eseguire il tool.
        try:
            import json as _json
            _cache_key = (name, _json.dumps(args, sort_keys=True, default=str))
            if getattr(self, "_last_tool_call", None) == _cache_key:
                _cached = getattr(self, "_last_tool_result", None)
                if _cached is not None:
                    self.log.info(f"[{self.agent_id}] tool dedup: {name} (cached)")
                    return _cached + " (cached — same call as previous step)"
            self._last_tool_call = _cache_key
        except Exception:
            pass
        # ... (rest of _call_tool) ...
        # Guardia anche qui: il loop la intercetta prima, ma i test e i
        # chiamanti diretti devono ottenere lo stesso hint concreto.
        meta_hint = self._meta_action_hint(name)
        if meta_hint:
            return f"ERROR: {meta_hint}"
        if not isinstance(name, str) or name not in self.tools.allowed_tools():
            log_security_event(
                "unknown_tool",
                f'tool="{str(name)[:80]}"',
                "WARNING",
                worker=self.agent_id,
            )
            if isinstance(name, str) and name.strip():
                self._record_tool_gap(name.strip())
            return (f"ERROR: unknown tool '{name}'. Use only the listed tools. "
                    f"Call list_tools() to see the available tools.")
        if not isinstance(args, list):
            args = []
        try:
            for handler in (
                self._dispatch_read_tools,
                self._dispatch_write_tools,
                self._dispatch_plan_tools,
                self._dispatch_web_tools,
                self._dispatch_bash_tools,
                self._dispatch_git_tools,
                self._dispatch_analysis_tools,
            ):
                out = handler(name, args)
                if out is not None:
                    return out
            if isinstance(name, str) and name.strip():
                self._record_tool_gap(name.strip())
            return f"ERROR: unknown tool '{name}'"
        except IndexError:
            sig = ""
            try:
                from CORE.tools import TOOL_SIGNATURES
                sig = TOOL_SIGNATURES.get(str(name), "")
            except Exception:
                sig = ""
            hint = f" Signature: {sig}" if sig else ""
            return f"ERROR: missing args for {name}.{hint}"
        except Exception as e:
            return f"ERROR: {e}"

    def _dispatch_read_tools(self, name: str, args: list):
        if name == "read_file":
            return self.tools.read_file(args[0])
        elif name == "read_document":
            return self.tools.read_document(args[0])
        elif name == "list_refs":
            return self.tools.list_refs()
        elif name == "api_lookup":
            return self.tools.api_lookup(
                args[0] if args else "",
                args[1] if len(args) > 1 else "",
                args[2] if len(args) > 2 else False)
        elif name == "search":
            return self.tools.search(args[0], args[1] if len(args) > 1 else "*")
        elif name == "list_tools":
            return json.dumps(self.tools.list_tools(), indent=1)
        elif name == "action_template":
            action = args[0] if len(args) > 0 else "write_file"
            targs = args[1] if len(args) > 1 and isinstance(args[1], list) else []
            thought = str(args[2]) if len(args) > 2 else "next step"
            done = bool(args[3]) if len(args) > 3 else False
            result = str(args[4]) if len(args) > 4 else ""
            return self.tools.action_template(action, targs, thought, done, result)
        elif name == "list_files":
            return self.tools.list_files(
                args[0] if args else ".",
                args[1] if len(args) > 1 else "*"
            )

        elif name == "find_files":
            return self.tools.find_files(
                args[0] if args else "*",
                args[1] if len(args) > 1 else ".",
                int(args[2]) if len(args) > 2 else 200
            )
        elif name == "read_file_slice":
            return self.tools.read_file_slice(args[0], args[1], args[2])
        return None

    def _guard_pyqt_write(self, args: list):
        # Guardia GUI: evita stub/placeholder per task PyQt.
        try:
            _plugin = str(((self._active_plugin or {}).get("id")) or "")
        except Exception:
            _plugin = ""
        if _plugin == "py-gui" and len(args) > 1:
            _p = str(args[0]).replace("\\", "/").split("/")[-1].lower()
            _c = str(args[1] or "")
            if _p.endswith(".py") and ("class " not in _c or "QApplication" not in _c):
                return ("ERROR: incomplete PyQt GUI: the file must contain at least "
                        "one class and QApplication. "
                        "Copy the SKILL TEMPLATE above (in full) and replace only {{...}}; "
                        "then write_file('main.py', '<complete content>').")
        return None

    def _dispatch_write_tools(self, name: str, args: list):
        if name == "write_file":
            guard_err = self._guard_pyqt_write(args)
            if guard_err:
                return guard_err
            return self.tools.write_file(args[0], args[1])
        elif name == "patch_code":
            return self.tools.patch_code(args[0], args[1], args[2])
        elif name == "edit_file":
            replace_all = bool(args[3]) if len(args) > 3 else False
            return self.tools.edit_file(args[0], args[1], args[2], replace_all=replace_all)
        elif name == "edit_multi":
            if not args:
                return ("ERROR: edit_multi needs edits: "
                        '{"action":"edit_multi","args":[[{"path":"a.py",'
                        '"old":"x","new":"y"}]],"done":false}')
            edits = args[0]
            dry_run = args[1] if len(args) > 1 else False
            if isinstance(edits, dict) and "dry_run" in edits:
                dry_run = edits.get("dry_run", dry_run)
            return self.tools.edit_multi(edits, dry_run=dry_run)
        elif name == "edit_range":
            if len(args) < 4:
                return ("ERROR: edit_range needs 4 args [path, start, end, "
                        "new_text] (1-based lines)")
            dry_run = args[4] if len(args) > 4 else False
            return self.tools.edit_range(
                args[0], args[1], args[2], args[3], dry_run=dry_run)
        elif name == "apply_patch":
            if not args:
                return "ERROR: apply_patch needs edits list (same as edit_multi)"
            edits = args[0]
            dry_run = args[1] if len(args) > 1 else False
            return self.tools.apply_patch(edits, dry_run=dry_run)
        elif name == "add_docstring":
            return self.tools.add_docstring(args[0], args[1] if len(args) > 1 else "", args[2] if len(args) > 2 else "")
        elif name == "rename_symbol":
            return self.tools.rename_symbol(
                args[0], args[1], args[2] if len(args) > 2 else False)
        elif name == "restore_snapshot":
            return self.tools.restore_snapshot(args[0] if args else "")
        elif name == "run_macro":
            return self.tools.run_macro(args[0] if args else "[]")
        elif name == "diary_llm":
            return self.tools.diary_llm(args[0], args[1])
        elif name == "delete_file":
            return self.tools.delete_file(args[0])
        elif name == "move_file":
            return self.tools.move_file(args[0], args[1])
        return None

    def _dispatch_plan_tools(self, name: str, args: list):
        if name == "plan_read":
            return self.tools.plan_read()
        elif name == "plan_update":
            items = self._normalize_plan_update_items(args)
            return self.tools.plan_update(items)
        elif name == "plan_clear":
            return self.tools.plan_clear()
        return None

    def _dispatch_web_tools(self, name: str, args: list):
        if name == "web_fetch":
            max_bytes = int(args[1]) if len(args) > 1 else 20000
            return self.tools.web_fetch(args[0], max_bytes=max_bytes)
        elif name == "web_search":
            max_results = int(args[1]) if len(args) > 1 else 5
            return self.tools.web_search(args[0], max_results=max_results)
        elif name == "web_ingest":
            query = str(args[1]) if len(args) > 1 else ""
            title = str(args[2]) if len(args) > 2 else ""
            max_bytes = int(args[3]) if len(args) > 3 else 20000
            return self.tools.web_ingest(args[0], query=query, title=title, max_bytes=max_bytes)
        elif name == "web_sources":
            limit = int(args[0]) if args else 20
            return self.tools.web_sources(limit=limit)
        elif name == "web_rag_search":
            limit = int(args[1]) if len(args) > 1 else 5
            return self.tools.web_rag_search(args[0], limit=limit)
        return None

    def _dispatch_plan_web_tools(self, name: str, args: list):
        # Compat: wrapper mantenuto per eventuali chiamanti esterni.
        out = self._dispatch_plan_tools(name, args)
        if out is not None:
            return out
        return self._dispatch_web_tools(name, args)


    def _normalize_plan_update_items(self, args: list):
        items = args[0] if args else []
        # tolleranza forme modello/normalizzatore:
        # - args[0] = [{"text":..,"status":..}, ...]
        # - args = [{"text":..,"status":..}, ...]
        # - args[0] = {"items":[...]}
        # - args = ["text","doing"] (singolo item appiattito)
        # - args = ["a","todo","b","doing"] (coppie appiattite)
        if isinstance(items, dict) and "items" in items:
            items = items.get("items", [])
        elif (isinstance(items, str) and len(args) == 2
              and isinstance(args[1], str)
              and args[1] in {"todo", "doing", "done", "in_progress", "failed", "blocked"}):
            items = [{"text": args[0], "status": args[1]}]
        elif (args and all(isinstance(a, dict) for a in args)
              and any(("text" in a or "status" in a) for a in args)):
            items = list(args)
        elif isinstance(items, str):
            try:
                items = json.loads(items)
            except Exception:
                items = [{"text": items, "status": "todo"}]
        elif (isinstance(items, list) and items
              and all(isinstance(a, str) for a in items)
              and len(items) % 2 == 0
              and all(items[i+1] in {"todo", "doing", "done", "in_progress", "failed", "blocked"}
                      for i in range(0, len(items), 2))):
            items = [{"text": items[i], "status": items[i+1]} for i in range(0, len(items), 2)]
        elif (not isinstance(items, list)
              and args and all(isinstance(a, str) for a in args)
              and len(args) % 2 == 0
              and all(args[i+1] in {"todo", "doing", "done", "in_progress", "failed", "blocked"}
                      for i in range(0, len(args), 2))):
            items = [{"text": args[i], "status": args[i+1]} for i in range(0, len(args), 2)]
        if not isinstance(items, list):
            items = [items]
        return items
    def _dispatch_bash_tools(self, name: str, args: list):
        if name == "run_bash":
            cwd = str(args[1]) if len(args) > 1 else "."
            timeout = int(args[2]) if len(args) > 2 else None
            return self.tools.run_bash(args[0], cwd=cwd, timeout=timeout)
        elif name == "run_bash_bg":
            cwd = str(args[1]) if len(args) > 1 else "."
            return self.tools.run_bash_bg(args[0], cwd=cwd)
        elif name == "bash_status":
            return self.tools.bash_status(args[0])
        elif name == "bash_stop":
            return self.tools.bash_stop(args[0])
        elif name == "bash_list":
            return self.tools.bash_list()
        elif name == "bash_log":
            max_bytes = int(args[1]) if len(args) > 1 else 2000
            offset = int(args[2]) if len(args) > 2 else 0
            return self.tools.bash_log(args[0], max_bytes=max_bytes, offset=offset)
        return None

    def _dispatch_git_tools(self, name: str, args: list):
        if name == "git_commit":
            return self.tools.git_commit(args[0] if args else "auto")
        elif name == "git_diff":
            return self.tools.git_diff(args[0] if args else "HEAD~1")
        elif name == "git_status":
            return self.tools.git_status()
        elif name == "git_log":
            return self.tools.git_log(int(args[0]) if args else 10)
        elif name == "git_branch":
            return self.tools.git_branch(
                args[0] if args else "list",
                args[1] if len(args) > 1 else ""
            )
        elif name == "git_merge":
            return self.tools.git_merge(args[0] if args else "")
        elif name == "git_pull":
            return self.tools.git_pull(
                args[0] if args else "origin",
                args[1] if len(args) > 1 else ""
            )
        elif name == "git_push":
            return self.tools.git_push(
                args[0] if args else "origin",
                args[1] if len(args) > 1 else ""
            )
        elif name == "git_remote":
            return self.tools.git_remote(
                args[0] if args else "list",
                args[1] if len(args) > 1 else "",
                args[2] if len(args) > 2 else ""
            )
        return None

    def _dispatch_analysis_tools(self, name: str, args: list):
        if name == "show_symbol":
            return self.tools.show_symbol(args[0], args[1] if len(args) > 1 else "")
        elif name == "verify_file_contains":
            return self.tools.verify_file_contains(args[0], args[1] if len(args) > 1 else "")
        elif name == "analyze_project":
            return self.tools.analyze_project()
        elif name == "find_references":
            return self.tools.find_references(args[0])
        elif name == "list_symbols":
            return self.tools.list_symbols(
                args[0] if args else "",
                args[1] if len(args) > 1 else "",
                int(args[2]) if len(args) > 2 else 50)
        elif name == "open_symbol":
            return self.tools.open_symbol(
                args[0] if args else "",
                args[1] if len(args) > 1 else "")
        elif name == "run_test_suite":
            return self.tools.run_test_suite()
        elif name == "run_tests":
            return self.tools.run_tests(args[0] if args else "")
        elif name == "diagnose_file":
            return self.tools.diagnose_file(args[0])
        elif name == "lint_code":
            return self.tools.lint_code(args[0])
        elif name == "spawn_subagent":
            return self.tools.spawn_subagent(
                args[0] if args else "", args[1] if len(args) > 1 else "")
        elif name == "get_subagent_report":
            return self.tools.get_subagent_report(args[0] if args else "")
        elif name == "list_subagents":
            return self.tools.list_subagents()
        elif name == "retrieve_similar_task":
            return self.tools.retrieve_similar_task(
                str(args[0]) if args else "",
                int(args[1]) if len(args) > 1 else 3)
        elif name == "analyze_complexity":
            return self.tools.analyze_complexity(args[0])
        elif name == "get_call_graph":
            return self.tools.get_call_graph(args[0])
        elif name == "find_dead_code":
            return self.tools.find_dead_code(args[0] if args else ".")
        elif name == "extract_method":
            return self.tools.extract_method(args[0], args[1], args[2], args[3])
        return None
