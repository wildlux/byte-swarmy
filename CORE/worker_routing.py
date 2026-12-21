# -*- coding: utf-8 -*-
"""Mixin Worker: routing/direct lane/clarify/tool-gap (Blocco 5)."""

from __future__ import annotations

import re
import time
from pathlib import Path


class WorkerRoutingMixin:
    def _direct_mode_enabled(self) -> bool:
        """True se questo worker deve girare in modalità DIRETTA (senza tool).

        Due livelli (l'attore vince sul modello):
          1. master override: CONFIG/actors.json → llm.no_tools
             (pannello Attori → LLM → "Generazione diretta")
          2. per-modello: CONFIG/config.toml → [models.<model_key>] no_tools
             (pannello Configurazione → Modelli LLM → Worker Coder/General)

        Fail-open: se qualcosa manca, resta il loop ReAct classico.
        """
        try:
            from GUI.actors_panel import load_actors
            if bool(load_actors().get("llm", {}).get("no_tools", False)):
                return True
        except Exception:
            pass
        try:
            cfg = self.models.models_cfg.get(self.model_key, {})
            return bool(cfg.get("no_tools", False))
        except Exception:
            return False

    def _route_model_key(self, task: dict) -> tuple[str, str, str]:
        """M9 — Decide il model_key per il loop ReAct (come run_direct).

        Ritorna (model_key, livello, decisione_leggibile) — la stessa
        3-tuple di route_model_key, così il caller può registrare il
        motivo nell'evento di memoria.

        Combo: complessità MAX(keyword, impatto dal grafo code_map) +
        isteresi persistente (M7) + guardia termica (M4). Heavy
        installato + non in zona pausa → worker_granite; altrimenti
        resta sul base. Fail-open ovunque: se qualcosa manca resta
        self.model_key con livello e route vuoti.

        Attivo SOLO con ModelClient reale (CLI/GUI); client finti
        (test) lo disattivano per mantenere i test deterministici —
        stesso contratto di _is_real_client in skill_executor.
        """
        # Detezione client reale: stesso check di run_direct
        try:
            from CORE.ollama_client import ModelClient
            real = isinstance(self.models, ModelClient)
        except Exception:
            real = False
        if not real:
            return (self.model_key, "", "")  # test: routing OFF, determinismo
        title = str(task.get("title", ""))
        description = str(task.get("description", ""))
        try:
            project_root = str(getattr(self.tools, "project_root", "./project"))
        except Exception:
            project_root = "./project"
        try:
            from CORE.routing import route_model_key
            from CORE import model_knowledge as mk
            cfg = getattr(self.models, "config", None) or getattr(
                self.models, "models_cfg", {})
            # Se models_cfg è il dict di [models.*] serve il config intero
            # (route_model_key legge complexity_routing). Proviamo a
            # caricarlo via orchestrator.load_config se disponibile.
            try:
                from CORE.orchestrator import load_config
                cfg = load_config()
            except Exception:
                pass
            installed = mk.installed_names()
            # exclude_files: il file target del task (rumore per il
            # code_map). Default "main.py" come in run_direct.
            exclude = {"main.py"}
            return route_model_key(
                title, description, cfg, self.model_key, installed,
                project_root=project_root, exclude_files=exclude)
        except Exception as e:
            self.log.warning(
                f"[{self.agent_id}] routing fail-open: {e}")
            return (self.model_key, "", "")

    def _make_clarify_ask_fn(self):
        """Costruisce un ask_fn per il clarifier (fail-open).

        - Se stdin è un tty → input() (CLI).
        - Altrimenti (GUI/headless) → scrive le domande su
          state/clarification.txt e attende state/clarification_answer.txt
          (timeout 30 s, polling 1 s). Se non arriva risposta, restituisce
          "" (fail-open: procede senza chiarimento).
        """
        import sys as _sys

        if _sys.stdin is not None and getattr(_sys.stdin, "isatty", lambda: False)():
            def _cli(text):
                try:
                    return input(text)
                except (EOFError, KeyboardInterrupt):
                    return ""
            return _cli

        def _file(text):
            try:
                p = Path("state")
                p.mkdir(parents=True, exist_ok=True)
                (p / "clarification.txt").write_text(
                    text, encoding="utf-8")
                ans_path = p / "clarification_answer.txt"
                for _ in range(30):
                    if ans_path.exists():
                        ans = ans_path.read_text(encoding="utf-8").strip()
                        try:
                            ans_path.unlink(missing_ok=True)
                        except Exception:
                            pass
                        try:
                            (p / "clarification.txt").unlink(missing_ok=True)
                        except Exception:
                            pass
                        return ans
                    time.sleep(1)
                try:
                    (p / "clarification.txt").unlink(missing_ok=True)
                except Exception:
                    pass
                return ""
            except Exception:
                return ""
        return _file

    def _record_tool_gap(self, name: str) -> None:
        """Registra un gap di tool e, se ricorrente, propone una bozza skeleton.

        Ibrido: rilevamento automatico + bozza skeleton; raffinamento e
        approvazione restano manuali via CLI (complessi/ripetitivi).
        Fail-open: mai bloccare un task.
        """
        try:
            import json
            from pathlib import Path
            state = Path("state")
            state.mkdir(parents=True, exist_ok=True)
            gaps_file = state / "tool_gaps.json"
            gaps = {}
            if gaps_file.exists():
                try:
                    gaps = json.loads(gaps_file.read_text(encoding="utf-8"))
                except Exception:
                    gaps = {}
            entry = gaps.get(name, {"count": 0})
            entry["count"] = int(entry.get("count", 0)) + 1
            gaps[name] = entry
            gaps_file.write_text(json.dumps(gaps, indent=2, ensure_ascii=False),
                                encoding="utf-8")

            if entry["count"] >= 3:
                try:
                    from CORE.tool_proposer import propose
                    skeleton = (
                        f"def {name}(*args, **kwargs):\n"
                        f'    """TODO: implement {name}.\n\n'
                        f"    Draft generated automatically by the Worker after "
                        f"{entry['count']} requests for a missing tool.\n"
                        f"    Refine and approve via:\n"
                        f"      python -m CORE.tool_proposer gate {name}\n"
                        f"      python -m CORE.tool_proposer approve {name}\n"
                        f'    """\n'
                        f"    raise NotImplementedError('{name} not implemented')\n"
                        f"\n__all__ = ['{name}']\n"
                    )
                    propose(name, skeleton)
                    self.log.info(
                        "[tool_gap] skeleton proposal created for '%s' "
                        "(occurrences=%d)", name, entry["count"])
                except Exception as _e:
                    self.log.debug("[tool_gap] propose fallito: %s", _e)
        except Exception as _e:
            self.log.debug("[tool_gap] record fallito: %s", _e)

    def _execute_direct(self, task: dict) -> str:
        """Generazione DIRETTA per modelli senza tool (CORE.skill_executor).

        Il modello risponde con UN blocco di codice; l'host estrae, scrive
        il file nel progetto, verifica con py_compile e corregge fino a 3
        tentativi (correction prompt con skill re-iniettata).

        Stesso contratto di execute(): stringa; prefisso "ERROR" → il
        dispatcher arma il correction loop (che usa self.last_code).
        """
        from CORE.skill_executor import run_direct

        project_root = str(getattr(self.tools, "project_root", "./project"))
        self.log.info(
            f"[{self.agent_id}] direct mode (no tool) active "
            f"for model '{self.model_key}'")
        # Segnala il progresso nella GUI (stesso canale dello streaming)
        try:
            sf = Path("state/streaming.txt")
            sf.parent.mkdir(parents=True, exist_ok=True)
            sf.write_text("[direct mode] generation with skill in progress…",
                          encoding="utf-8")
        except Exception:
            pass

        res = run_direct(task, project_root, model_key=self.model_key,
                         client=self.models, max_retries=3)
        self.last_attempts = int(res.get("attempts") or 1)
        self.last_code = str(res.get("code") or "")
        # 🆕 Fase 7: la decisione di routing visibile nei log/memoria
        route_txt = str(res.get("route") or "")
        if route_txt:
            self.log.info(f"[{self.agent_id}] [routing] {route_txt}")
        self.memory.add_event({
            "type": "task_end" if res["ok"] else "task_failed",
            "content": (f"direct mode: {res.get('path', '?')} tentativi="
                        f"{res.get('attempts', self.last_attempts)} errore={res.get('error', '')} "
                        f"model={res.get('model', self.model_key)} "
                        f"route={route_txt or 'n/d'}"),
        })
        code = self.last_code
        preview = (code[:160] + "...") if len(code) > 160 else code
        if res["ok"]:
            return (f"File generato in modalità diretta: {res.get('path', '?')} "
                    f"(tentativi: {res.get('attempts', self.last_attempts)})\n{preview}")
        return f"ERROR: generazione diretta fallita: {res['error']}"

    # ── 🆕 Cycle 64: CORSAIA VELOCE (single-shot) ──────────────────────
    # Il benchmark esterno (RAG/DOCS/BENCH.md) ha dimostrato che il prompt
    # "nudo" batte il loop ReAct: 50% primo colpo in ~14s contro 12.5% in
    # ~192s. La corsia veloce riusa ESATTAMENTE quel prompt per i task
    # con un solo file target, e delega la scrittura a ToolSet.write_file
    # (che ha già dentro AST scanner, safe path, runtime verifier e
    # rollback — difese deterministiche che il benchmark ha mostrato
    # costare poco). Zero loop ReAct, zero audit LLM, zero test generation:
    # un solo colpo, al massimo un retry con l'errore specifico.

    _FAST_LANE_FILE_RE = re.compile(
        r"[A-Za-z0-9_\-/][A-Za-z0-9_\-./]{0,120}"
        r"\.(?:py|md|txt|json|toml|cfg|ini|ya?ml|sh)\b"
    )

