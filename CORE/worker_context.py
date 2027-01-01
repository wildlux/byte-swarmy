# -*- coding: utf-8 -*-
"""Mixin Worker: context/error helpers (Blocco 4)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from CORE.persistent_memory import build_context_for_prompt


class WorkerContextMixin:
    _CONTEXT_COMPRESSION_CACHE: dict = {}

    def _compress_context(self, ctx: str, model_key: Optional[str] = None) -> str:
        """T22: comprime il contesto persistente con una chiamata LLM,
        una sola volta per versione del contesto (cache per hash).

        Perché solo il contesto e non l'intero prompt: TASK/DESC/RULES e
        l'istruzione JSON sono strutturali — un compressore piccolo può
        troncarle o riformularle e rompere il loop ReAct. Il contesto
        (file esistenti, errori ricorrenti, task passati) è ridondante
        e comprimibile in sicurezza.

        Perché la cache: comprimere costa un prefill dell'intero testo
        più la generazione; usando il risultato una sola volta il
        bilancio è negativo. Ammortizzato su N task con lo stesso
        contesto diventa positivo.

        Fail-open: client finto (test), testo corto, errore qualsiasi →
        testo originale invariato. Model key = quello del routing
        (nessuna rotazione extra di modello su 4GB VRAM).
        """
        if len(ctx) <= 1500 or not ctx.strip():
            return ctx
        # Solo client reale: i mock dei test non devono consumare turni
        try:
            from CORE.ollama_client import ModelClient
            if not isinstance(self.models, ModelClient):
                return ctx
        except Exception:
            return ctx
        mk = model_key or self.model_key
        try:
            import hashlib
            # Cache invalidation intelligente: include mtime del project/
            # per invalidare quando i file cambiano.
            try:
                from pathlib import Path as _P
                # Cache invalidation per singolo file: solo i file menzionati
                # nel contesto (righe "  - path") contribuiscono al key.
                _mentioned = []
                for _line in ctx.splitlines():
                    _line = _line.strip()
                    if _line.startswith("- "):
                        _mentioned.append(_line[2:].strip())
                _mtimes = []
                for _rel in _mentioned:
                    _fp = _P("project") / _rel
                    try:
                        _mtimes.append((_rel, _fp.stat().st_mtime_ns))
                    except OSError:
                        _mtimes.append((_rel, 0))
                if not _mtimes and _P("project").exists():
                    _mtimes = [("__all__", _P("project").stat().st_mtime_ns)]
                _mtimes = tuple(sorted(_mtimes))
            except Exception:
                _mtimes = ()
            key = (hashlib.sha1(ctx.encode("utf-8", "ignore")).hexdigest()[:16],
                   mk, hash(_mtimes))
            cached = self._CONTEXT_COMPRESSION_CACHE.get(key)
            if cached is not None:
                return cached
            compressed = self.models.call(
                model_key=mk,
                prompt=(
                    "Compress the following project context keeping ONLY "
                    "essential info (file names, recurring errors, task "
                    "titles). Remove duplicates and filler words. "
                    "Reply with the compressed text ONLY, nothing else.\n\n"
                    f"CONTEXT:\n{ctx[:3000]}"
                ),
                system="You are a text compressor. Output only the compressed text.",
                max_tokens=300,
            )
            compressed = (compressed or "").strip()
            ok = (
                compressed
                and len(compressed) < len(ctx) * 0.85
                and len(compressed) > len(ctx) * 0.25
                # Guardia anti-eco: il compressore non deve ribbuttare
                # l'istruzione, solo il testo compresso
                and "CONTEXT:" not in compressed
            )
            if ok:
                comp = compressed[:1200]
                if len(self._CONTEXT_COMPRESSION_CACHE) > 32:
                    self._CONTEXT_COMPRESSION_CACHE.clear()
                self._CONTEXT_COMPRESSION_CACHE[key] = comp
                self.log.info(
                    f"[{self.agent_id}] T22: contesto compresso "
                    f"{len(ctx)} → {len(comp)} chars (cached)")
                return comp
            # Compressione inutile o sospetta: usa l'originale, no cache
            return ctx
        except Exception as e:
            self.log.warning(f"[{self.agent_id}] T22 compressione fallita: {e}")
            return ctx

    def _case_id(self, task: dict) -> str:
        """Identità del caso per isolare history/errori persistenti."""
        return str(task.get("case_id") or task.get("id") or "")

    def _cleanup_error_context_file(self) -> None:
        p = getattr(self, "_error_context_file", None)
        if not p:
            return
        try:
            Path(p).unlink(missing_ok=True)
        except Exception:
            pass
        self._error_context_file = None

    def _record_error(self, kind: str, detail: str) -> str:
        """Registra errore (compatto) e restituisce contesto per il prompt."""
        item = f"[{kind}] {str(detail).strip()[:400]}"
        hist = getattr(self, "_error_history", None)
        if hist is None:
            hist = []
            self._error_history = hist
        hist.append(item)
        # contesto compatto per prompt
        recent = hist[-6:]
        hint_lines = self._build_error_hints(recent)
        text = "Known errors from previous attempts (do not repeat):\n" + "\n".join(f"- {x}" for x in recent)
        if hint_lines:
            text += "\nSuggested skill/tool (casistica):\n" + "\n".join(hint_lines[:3])
        if len(text) <= 1200:
            return text
        # troppo lungo: scrivi dettaglio completo in file tmp e mantieni prompt corto
        try:
            import os as _os, tempfile as _tempfile
            tmp_dir = Path(_os.environ.get("OPENCODE_TMPDIR", "/tmp/opencode"))
            tmp_dir.mkdir(parents=True, exist_ok=True)
            fd, name = _tempfile.mkstemp(prefix="swarmy-err-", suffix=".txt", dir=str(tmp_dir))
            with _os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write("\n".join(hist))
            self._cleanup_error_context_file()
            self._error_context_file = name
            short = "\n".join(f"- {x}" for x in hist[-4:])
            return ("Known errors from previous attempts (do not repeat):\n"
                    f"{short}\n- Full error details (temp): {name}")
        except Exception:
            return "Known errors from previous attempts (do not repeat):\n" + "\n".join(f"- {x}" for x in recent[-4:])


    def _build_error_hints(self, recent: list[str]) -> list[str]:
        hint_lines = []
        try:
            from tools.error_hint import suggest
            seen = set()
            for x in recent[-3:]:
                for m in (suggest(x).get("matches") or []):
                    key = (m.get("casistica"), m.get("skill"))
                    if key in seen:
                        continue
                    seen.add(key)
                    hint_lines.append(
                        f"- {m.get('casistica')}: usa skill `{m.get('skill')}`; tool `{m.get('tool')}` ({m.get('why')})"
                    )
                if len(hint_lines) >= 3:
                    break
        except Exception:
            hint_lines = []
        return hint_lines


    def _persistent_preferences_context(self) -> str:
        # Preferenze utente ricorrenti dal DB SQLite (affianca il JSON legacy).
        try:
            import CORE.persistent_memory as _pm
            from CORE.preferences_db import format_context_block
            _db = Path(_pm.MEMORY_FILE).parent / "preferences.db"
            pref_ctx = format_context_block(db_path=_db)
            if pref_ctx:
                return pref_ctx
        except Exception:
            pass
        return ""
    def _ctx_budget_for_model(self, model_key: Optional[str] = None) -> int:
        """Budget token del blocco CTX, calibrato su input disponibile.

        num_ctx è la finestra totale del modello: vanno sottratti i token
        riservati all'output (num_predict). Il CTX riceve una frazione
        prudente dello spazio residuo, non l'intera finestra.
        """
        try:
            _mcfg = (self.models.models_cfg.get(
                model_key or self.model_key, {})
                if hasattr(self.models, "models_cfg") else {})
            _nctx = int(_mcfg.get("num_ctx", 3072) or 3072)
            _npred = int(_mcfg.get("num_predict", 1024) or 1024)
        except Exception:
            _nctx, _npred = 3072, 1024
        _usable = max(256, _nctx - _npred)
        return max(128, min(1200, _usable // 3))

    def _clip_ctx_to_budget(self, ctx: str, budget_tokens: int) -> str:
        """Garantisce che il CTX finale (anche dopo aggiunte) stia nel budget."""
        limit = max(400, int(budget_tokens) * 4)
        if len(ctx) <= limit:
            return ctx
        marker = "...[ctx trimmed]\n"
        keep = max(0, limit - len(marker))
        return (marker + ctx[-keep:]) if keep else ""

    def _build_ctx(self, task: dict, model_key: Optional[str] = None) -> str:
        """Unica sorgente del blocco CTX: memoria di run + persistente.

        P0 1.2–1.3: prima `execute` calcolava `context` e lo passava a
        `_build_initial_prompt`, che lo ignorava e ricostruiva un altro
        contesto. Qui la sorgente è una sola e la memoria persistente è
        filtrata per `case_id`, così casi diversi non si contaminano.
        """
        ctx_budget = self._ctx_budget_for_model(model_key)
        total_chars = max(400, int(ctx_budget) * 4)
        extra_cap = max(160, int(total_chars * 0.22))
        # Riserva spazio per persistente/preferenze/piano/errori/sysadmin:
        # la memoria di run non deve saturare da sola l'intero CTX.
        run_budget = max(128, int(ctx_budget * 0.6))

        parts: list[str] = []
        try:
            run_ctx = self.memory.build_context(max_tokens=run_budget)
            if run_ctx and str(run_ctx).strip():
                parts.append(str(run_ctx).strip())
        except Exception:
            pass

        try:
            persistent_context = build_context_for_prompt(
                task.get("title", ""), task.get("description", ""),
                case_id=self._case_id(task))
            if persistent_context and persistent_context.strip():
                parts.append(persistent_context.strip()[:extra_cap])
        except Exception:
            pass

        pref_ctx = self._persistent_preferences_context()
        if pref_ctx:
            parts.append(pref_ctx[:extra_cap])

        # Piano/todo persistente (se presente) - contesto operativo.
        try:
            plan = self.tools.plan_read()
            if isinstance(plan, str) and plan.strip() and plan.strip() != "PLAN: empty":
                parts.append(plan.strip()[:min(800, extra_cap)])
        except Exception:
            pass

        # Errori recenti del task (se presenti) per evitare ripetizioni.
        try:
            hist = getattr(self, "_error_history", None) or []
            if hist:
                err_block = ("PREVIOUS ERRORS (do not repeat):\n"
                             + "\n".join(f"- {x}" for x in hist[-4:]))
                parts.append(err_block[:extra_cap])
        except Exception:
            pass

        ctx = "\n\n".join(parts)
        try:
            ctx = self._compress_context(ctx, model_key)
        except Exception:
            pass

        # Wiring deterministico del router sistemistico: skill/refs + hint
        # anti-allucinazione. Dopo la compressione per preservare il testo
        # verbatim; fail-open e solo per task classificati sysadmin.
        try:
            from tools.sysadmin_route import format_context_block as _sysadmin_ctx
            _sys_ctx = _sysadmin_ctx(
                str(task.get("title", "")) + " " + str(task.get("description", "")))
            if _sys_ctx:
                sys_cap = max(320, min(800, total_chars // 2))
                ctx = (ctx + "\n\n" if ctx else "") + _sys_ctx[:sys_cap]
        except Exception:
            pass
        return self._clip_ctx_to_budget(ctx, ctx_budget)

