# -*- coding: utf-8 -*-
"""Mixin Worker: prepare task before execute loop (Blocco 9a)."""

from __future__ import annotations

from pathlib import Path

from CORE.worker_support import (
    VERIFICATION_FAILED,
    VERIFICATION_VERIFIED,
    _is_test_tool_result,
    _looks_like_file_path,
    _test_run_unavailable,
    _tests_passed,
    classify_verification,
    verification_report_line,
)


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

    def _looks_like_stub_py(self, path: "Path") -> bool:
        """True se un .py scritto sembra stub (solo pass/ellipsis/NotImplementedError)."""
        try:
            import ast
            text = path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            return False
        if not text.strip():
            return True
        try:
            tree = ast.parse(text)
        except Exception:
            return False
        funcs = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        if not funcs:
            # modulo senza funzioni: se molto corto e senza istruzioni utili -> stub
            body = [n for n in tree.body if not isinstance(n, (ast.Import, ast.ImportFrom, ast.Assign, ast.AnnAssign))]
            return len(body) == 0
        # stub se tutte le funzioni hanno corpo solo pass/ellipsis/raise NotImplementedError/docstring
        def _is_stub_fn(fn):
            stmts = [s for s in fn.body if not (isinstance(s, ast.Expr) and isinstance(getattr(s, "value", None), ast.Constant) and isinstance(s.value.value, str))]
            if not stmts:
                return True
            for s in stmts:
                if isinstance(s, ast.Pass):
                    continue
                if isinstance(s, ast.Expr) and isinstance(getattr(s, "value", None), ast.Constant) and s.value.value is ...:
                    continue
                if isinstance(s, ast.Raise):
                    exc = s.exc
                    if isinstance(exc, ast.Call) and getattr(exc.func, "id", "") == "NotImplementedError":
                        continue
                    if isinstance(exc, ast.Name) and exc.id == "NotImplementedError":
                        continue
                return False
            return True
        return all(_is_stub_fn(fn) for fn in funcs)

    def _task_contract_feedback(self, task: dict | None = None) -> str:
        """Feedback esplicito se il codice scritto non rispetta contratto nome/return richiesto dal task.
        Fail-open: su errore interno ritorna stringa vuota."""
        try:
            root = Path(getattr(self.tools, "project_root", ""))
            if not root.exists():
                return ""
            py_files = []
            for p in root.rglob("*.py"):
                if not p.is_file():
                    continue
                rel = p.relative_to(root).as_posix()
                # Ignora test/snapshot/state e boilerplate template workspace.
                if (rel.startswith("tests/") or rel.startswith("state/") or "/tests/" in ("/" + rel)
                        or rel.startswith("utils/") or rel.startswith("GUI/") or rel.startswith("templates/")
                        or rel.startswith("vendor/") or "/__pycache__/" in ("/" + rel)):
                    continue
                py_files.append(p)
            if not py_files:
                return ""
            if any(self._looks_like_stub_py(p) for p in py_files):
                return "il file scritto e' stub/placeholder (pass/...). Scrivi implementazione reale."
            task_text = ((str((task or {}).get("title", "")) + " " + str((task or {}).get("description", ""))))
            task_low = task_text.lower()
            wants_return = ("ritorna" in task_low or "return " in task_low or "restituisc" in task_low)
            wants_string = ("stringa" in task_low or "comand" in task_low)
            import ast, re
            m = re.search(r"\b(?:funzione|function|def)\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(", task_text)
            wanted = m.group(1) if m else ""
            for p in py_files:
                try:
                    tree = ast.parse(p.read_text(encoding="utf-8", errors="ignore"))
                except Exception:
                    continue
                funcs = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
                if not funcs:
                    continue
                if wanted:
                    target = [n for n in funcs if n.name == wanted]
                    if not target:
                        names = ", ".join(sorted({n.name for n in funcs})[:5])
                        return (f"devi definire def {wanted}(...): ...; "
                                f"niente funzione diversa. Funzioni trovate: [{names}]")
                    funcs = target
                if wants_return:
                    target_fn = funcs[0]
                    has_return = any(isinstance(n, ast.Return) and n.value is not None for n in ast.walk(target_fn))
                    if not has_return:
                        what = "una stringa con i comandi richiesti" if wants_string else "il valore richiesto"
                        name = wanted or target_fn.name
                        return (f"devi definire def {name}(...): ... return {what}; "
                                "niente print/pass o funzione senza return.")
                    name = wanted or target_fn.name
                    # Stub nel corpo (pass/ellipsis/return None) anche se poi c'e' un return.
                    for st in ast.walk(target_fn):
                        if isinstance(st, ast.Pass):
                            return (f"devi definire def {name}(...): ... return <valore>; "
                                    "niente pass/placeholder nel corpo.")
                        if isinstance(st, ast.Expr) and isinstance(getattr(st, 'value', None), ast.Constant) and st.value.value is Ellipsis:
                            return (f"devi definire def {name}(...): ... return <valore>; "
                                    "niente .../placeholder nel corpo.")
                        if isinstance(st, ast.Return) and (st.value is None or (isinstance(st.value, ast.Constant) and st.value.value is None)):
                            return (f"devi definire def {name}(...): ... return <valore>; "
                                    "niente return None/return vuoto.")
                    # Semantica: se la funzione ha parametri e il task chiede stringa/comandi,
                    # il return deve usare il parametro (evita '{service}' letterale / print-style).
                    arg_names = [a.arg for a in target_fn.args.args + target_fn.args.kwonlyargs]
                    returns = [n for n in ast.walk(target_fn) if isinstance(n, ast.Return) and n.value is not None]
                    if wants_string and arg_names:
                        def _uses_name(node, name_):
                            for nn in ast.walk(node):
                                if isinstance(nn, ast.Name) and nn.id == name_:
                                    return True
                                if isinstance(nn, ast.FormattedValue) and isinstance(getattr(nn, 'value', None), ast.Name) and nn.value.id == name_:
                                    return True
                            return False
                        used_any = any(_uses_name(r.value, a) for r in returns if r.value is not None for a in arg_names)
                        if not used_any:
                            return (f"devi definire def {name}(...): ... return f\"...{{{arg_names[0]}}}...\"; "
                                    f"il return deve usare il parametro {arg_names[0]} (niente stringa costante/{{service}} letterale, niente print).")
                    # Valida stringa comando riga-per-riga (no riga interamente quotata / vuota).
                    if wants_string and returns:
                        def _str_parts(node):
                            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                                return [node.value]
                            if isinstance(node, ast.JoinedStr):
                                parts=[]
                                for v in node.values:
                                    if isinstance(v, ast.Constant) and isinstance(v.value, str):
                                        parts.append(v.value)
                                    elif isinstance(v, ast.FormattedValue):
                                        parts.append('{x}')
                                return [''.join(parts)]
                            return []
                        for r in returns:
                            for sval in _str_parts(r.value):
                                for raw in sval.split('\n'):
                                    line = raw.strip()
                                    if not line:
                                        continue
                                    if (len(line) >= 2 and ((line[0] == line[-1] == '"') or (line[0] == line[-1] == "'"))):
                                        return (f"devi definire def {name}(...): ... return stringa con comandi reali; "
                                                "niente riga interamente tra apici/quote (es. \"systemctl ...\").")
                                    # comando vuoto/spazzatura tipo solo quote
                                    if line in ('"', "'", '""', "''"):
                                        return (f"devi definire def {name}(...): ... return stringa con comandi reali; "
                                                "niente riga comando vuota/quotata.")
            return ""
        except Exception:
            return ""

    def _written_files_look_stub(self, task: dict | None = None) -> bool:
        """Rileva fallback-stub su file .py scritti nel workspace."""
        return bool(self._task_contract_feedback(task))

    def _last_test_outcome(self):
        """Ultimo esito test della history corrente: True/False/None.

        None = nessuna suite eseguita (o suite non disponibile). Serve ai
        fallback (max steps/breaker): anche senza un `done` esplicito non si
        può dichiarare COMPLETED se l'ultimo test vero è rosso.
        """
        try:
            history = self.memory.get_history()
        except Exception:
            return None
        for event in reversed(list(history or [])):
            if not _is_test_tool_result(event):
                continue
            content = str(event.get("content") or "")
            if _test_run_unavailable(content):
                return None
            return _tests_passed(content)
        return None

    def _record_fallback_verification(self, test_passed) -> str:
        """Registra lo stato di verifica di un fallback (mai done silenzioso)."""
        try:
            pending = (self.tools.pending_import_issues()
                       if hasattr(self.tools, "pending_import_issues") else {})
        except Exception:
            pending = {}
        status = classify_verification(pending, test_passed)
        self.last_verification_status = status
        try:
            self.last_verification_override = False
        except Exception:
            pass
        mode = "verified" if status == VERIFICATION_VERIFIED else "unverified"
        line = verification_report_line(status, mode)
        try:
            self.memory.add_event({
                "type": "verification",
                "content": line or f"[verification_status={status}]",
                "status": status,
                "override": False,
                "mode": "fallback",
            })
        except Exception:
            pass
        return status

    def _handle_max_steps(self, task: dict, wrote_file: bool, last_tool_result: str,
                          _allow_think_retry: bool) -> str:
        """Fallback/errore a fine loop: successo soft se ha scritto file, altrimenti retry think=false o errore."""
        if wrote_file:
            vstatus = self._record_fallback_verification(self._last_test_outcome())
            if vstatus == VERIFICATION_FAILED:
                self.log.warning(
                    f"[{self.agent_id}] max steps reached: file written but "
                    "verification failed (tests/import), not declaring done")
                self.memory.add_event({
                    "type": "fallback_rejected",
                    "content": "file written but verification failed (tests/import)",
                })
            elif self._written_files_look_stub(task):
                self.log.warning(f"[{self.agent_id}] max steps reached: file written but looks stubby, not declaring done")
                self.memory.add_event({"type": "fallback_stub_rejected", "content": "file written but stub/placeholder content"})
            else:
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
