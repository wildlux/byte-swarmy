# -*- coding: utf-8 -*-
"""Mixin Worker: fast lane / single-shot / best-of-N (Blocco 6)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional


class WorkerFastLaneMixin:
    _FAST_LANE_FILE_RE = re.compile(
        r"[A-Za-z0-9_\-/][A-Za-z0-9_\-./]{0,120}"
        r"\.(?:py|md|txt|json|toml|cfg|ini|ya?ml|sh)\b"
    )

    def _fast_lane_cfg(self):
        """Legge [fast_lane] da CONFIG/config.toml. Fail-open: default."""
        try:
            from CORE.config_model import load_typed_config
            return load_typed_config().fast_lane
        except Exception:
            from CORE.config_model import FastLaneConfig
            return FastLaneConfig()

    MAX_BEST_OF = 8

    def _clamp_best_of(self, v):
        if isinstance(v, bool) or not isinstance(v, int):
            return None
        return min(self.MAX_BEST_OF, max(1, v))

    def _best_of_n(self, task: dict, cfg=None) -> int:
        """Best-of-N per questo task (Fase D-15, B1).

        Precedenza: campo `best_of` del task → `orchestrator.best_of_n`
        tipizzato → TOML grezzo → 1. Valori clampati a 1..MAX_BEST_OF.
        """
        clamp = getattr(self, "_clamp_best_of", None)
        if clamp is None:
            def clamp(v):
                if isinstance(v, bool) or not isinstance(v, int):
                    return None
                return min(self.MAX_BEST_OF, max(1, v))
        try:
            v = clamp(task.get("best_of"))
            if v is not None:
                return v
        except Exception:
            pass
        try:
            from CORE.config_model import load_typed_config
            v = clamp(getattr(load_typed_config().orchestrator,
                              "best_of_n", None))
            if v is not None:
                return v
        except Exception:
            pass
        try:
            import tomllib
            with open("CONFIG/config.toml", "rb") as f:
                raw = tomllib.load(f)
            v = clamp(raw.get("orchestrator", {}).get("best_of_n"))
            if v is not None:
                return v
        except Exception:
            pass
        return 1
    def _fast_lane_target(self, task: dict, cfg) -> Optional[str]:
        """Elegibilità alla corsia veloce: UN solo file target, testo breve.

        Euristica deterministica (costo ~0): cerca i path file nel testo del
        task; se ne trova ESATTAMENTE uno e il testo è sotto max_task_chars
        (probabile task single-file), ritorna il path relativo. Altrimenti
        None → corsia classica ReAct.
        """
        title = str(task.get("title", "") or "")
        desc = str(task.get("description", "") or "")
        # 🆕 Cycle 66: la chiave "file" esplicita è AUTOREVOLE (contratto
        # coda/benchmark): se presente, gli eventuali riferimenti nel testo
        # sono varianti dello stesso target (es. "utils.py" vs
        # "bench_target/utils.py") e non lo rendono multi-file.
        explicit = str(task.get("file", "") or "").strip()
        if explicit:
            if len(explicit) < 200 and ".." not in explicit \
                    and not explicit.startswith("/"):
                return explicit
            return None
        text = f"{title}\n{desc}"
        candidates = self._fast_lane_candidates(text)
        if len(candidates) != 1:
            return None
        if len(title) + len(desc) > cfg.max_task_chars:
            return None
        return next(iter(candidates))

    def _fast_lane_candidates(self, text: str) -> set[str]:
        candidates = set(self._FAST_LANE_FILE_RE.findall(text))
        # Path troppo lunghi/cartelle sospette fuori dal progetto
        return {
            c for c in candidates
            if len(c) < 200 and ".." not in c and not c.startswith("/")
        }

    def _read_target_content(self, rel_path: str) -> str:
        """Contenuto attuale del file target ('' se non esiste)."""
        try:
            from SAFETY.security import safe_project_path
            full = safe_project_path(rel_path, str(self.tools.project_root))
            if full.exists() and full.is_file():
                return full.read_text(encoding="utf-8", errors="replace")
        except Exception:
            pass
        return ""

    def _strip_fences(self, raw: str) -> str:
        """Estrazione contenuto: identica al benchmark naked (Cycle 59),
        ma preserva il newline finale (file sorgente POSIX-friendly)."""
        raw = (raw or "").strip()
        if raw.startswith("```"):
            parts = raw.split("```", 2)
            if len(parts) >= 2:
                raw = parts[1]
                if raw.startswith("python"):
                    raw = raw[len("python"):].strip()
        raw = raw.strip()
        return raw + "\n" if raw else ""

    def _fast_lane_prompt(self, rel_path: str, task: dict,
                          content_before: str, error: str = "") -> str:
        """Prompt della corsia veloce: variante del prompt naked del
        benchmark (stessa struttura che ha fatto 50% in ~14s/task)."""
        base = (
            "You are a programmer. You receive the content of a file and the "
            "task to apply. Return ONLY the complete new file content, "
            "no explanations, no markdown blocks.\n\n"
            f"FILE: {rel_path}\n"
            f"TASK: {task.get('title', '')}\n"
            f"DESCRIPTION: {task.get('description', '')}\n\n"
            f"CURRENT CONTENT:\n```python\n{content_before}\n```\n\n"
            f"NEW CONTENT:"
        )
        if error:
            base = (
                "Your previous content was REJECTED by the "
                "syntax/security check.\n\n"
                f"ERROR:\n{error[:400]}\n\n"
                f"{base}"
            )
        return base

    def _skill_single_shot_target(self, task):
        """(path, skill_block) per corsia single-shot, else None.

        Due strade: (a) creazione GUI con skill pyqt6 matchata;
        (b) task @@slot su template esistente (skill_block vuoto, il
        prompt usa il contenuto attuale del file). Il loop JSON/ReAct
        resta per tutto il resto.
        """
        # Solo client reale: i fake di test (code di reply via call())
        # consumerebbero la prima risposta e falserebbero loop/allowlist.
        try:
            from CORE.ollama_client import ModelClient
            if not isinstance(self.models, ModelClient):
                return None
        except Exception:
            return None
        try:
            _text = (str(task.get("title", "") or "") + " "
                     + str(task.get("description", "") or "")).lower()
            _path = (str(task.get("file", "") or "").strip()
                     or self._task_file_hint(task))
            if "@@slot" in _text:
                return (_path, "")
            if self._task_write_action(task) != "write_file":
                return None
            from CORE.skills import find_skill, format_skill_block
            sk = find_skill(str(task.get("title", "") or ""),
                            str(task.get("description", "") or ""))
            if sk is None or not str(sk.get("id", "")).startswith("pyqt6"):
                return None
            return (_path, format_skill_block(sk))
        except Exception:
            return None

    def _execute_skill_single_shot(self, task, rel_path, skill_block, cfg):
        """Single-shot col template: codice grezzo, write via ToolSet.

        Un solo tentativo di proposito: un retry riuscito conterebbe
        come attempts=2 (fallimento per il contratto di verifica), e
        in caso di errore il chiamante ricade nel loop ReAct.
        Stesso contratto di execute(): stringa, prefisso ERROR se fallisce.
        """
        attempts = 0
        last_error = ""
        _text = (str(task.get("title", "") or "") + " "
                 + str(task.get("description", "") or "")).lower()
        _marker = self._task_verify_marker(task)
        _enforce = ""
        if _marker in ("pyqtSignal", "Signal") and "custom" in _text:
            _enforce = _marker
        elif "@@slot" in _text and _marker and not _marker.startswith("<"):
            _enforce = _marker
        for attempt in range(1):
            attempts += 1
            self.last_attempts = attempts
            prompt = (
                "You are a programmer. Write the complete Python file for "
                "the task below, following the pattern below (template "
                "and/or current content; preserve everything outside the "
                "part to change, replace only {{...}} placeholders).\n"
                "Return ONLY the complete new file content, no explanations, "
                "no markdown blocks.\n\n"
                f"FILE: {rel_path}\n"
                f"TASK: {task.get('title', '')}\n"
                f"DESCRIPTION: {task.get('description', '')}\n\n"
            )
            if skill_block:
                prompt += f"SKILL TEMPLATE:\n{skill_block}\n"
            _current = self._read_target_content(rel_path)
            if _current:
                prompt += f"CURRENT CONTENT:\n```python\n{_current}\n```\n"
            if last_error:
                prompt += (f"\nPrevious attempt rejected:\nERROR:\n"
                           f"{last_error[:400]}\n")
            prompt += "\nNEW CONTENT:"
            system = ("You are a coding assistant. Output only the "
                      "new file content.")
            max_tokens = int(getattr(cfg, "max_tokens", 1500))
            governed = self._govern_model_prompt(
                prompt, system, self.model_key, output_tokens=max_tokens)
            if not governed.ok:
                self.log.warning(
                    f"[{self.agent_id}] skill single-shot bloccato dal "
                    f"Context Governor: {governed.reason}")
                self.memory.add_event({
                    "type": "task_failed",
                    "content": (f"skill single-shot budget superato: "
                                f"{rel_path} errore={governed.reason[:200]}"),
                })
                return (f"ERROR: context budget exceeded su {rel_path}: "
                        f"{governed.reason}")
            prompt = governed.prompt
            try:
                raw = self.models.call(
                    model_key=self.model_key,
                    prompt=prompt,
                    system=system,
                    max_tokens=max_tokens,
                )
            except Exception as e:
                last_error = f"chiamata LLM fallita: {e}"
                self.log.warning(
                    f"[{self.agent_id}] skill single-shot attempt "
                    f"{attempt+1} errore: {e}")
                continue
            content = self._strip_fences(raw)
            if not content:
                last_error = "risposta vuota dal modello"
                continue
            if _enforce and _enforce not in content:
                last_error = f"missing required marker {_enforce}"
                self.log.warning(
                    f"[{self.agent_id}] skill single-shot attempt "
                    f"{attempt+1}: {last_error}")
                continue
            result = self.tools.write_file(rel_path, content)
            if not str(result).startswith("ERROR"):
                self.last_code = content
                self.memory.add_event({
                    "type": "task_end",
                    "content": (f"skill single-shot: {rel_path} "
                                f"tentativi={attempts} "
                                f"model={self.model_key}"),
                })
                preview = (content[:160] + "..."
                           if len(content) > 160 else content)
                return (f"File scritto in corsia skill single-shot: "
                        f"{rel_path} (tentativi: {attempts})\n{preview}")
            last_error = str(result)
            self.log.warning(
                f"[{self.agent_id}] skill single-shot attempt "
                f"{attempt+1} rifiutato: {last_error[:200]}")
        self.memory.add_event({
            "type": "task_failed",
            "content": (f"skill single-shot fallita: {rel_path} "
                        f"tentativi={attempts} errore={last_error[:200]}"),
        })
        return f"ERROR: skill single-shot fallita su {rel_path}: {last_error}"

    def _execute_fast_lane(self, task: dict, rel_path: str, cfg) -> str:
        """Corsia veloce: prompt nudo → 1 colpo → write sicura → retry.

        Stesso contratto di execute(): stringa; prefisso "ERROR" → il
        dispatcher può armare il correction loop (sui pochi task falliti).
        """
        content_before = self._read_target_content(rel_path)
        try:
            sf = Path("state/streaming.txt")
            sf.parent.mkdir(parents=True, exist_ok=True)
            sf.write_text(f"[fast lane] single-shot: {rel_path} in corso…",
                          encoding="utf-8")
        except Exception:
            pass

        last_error = ""
        last_content = ""
        attempts = 0
        # Fase D-15: best-of-N. 1 = stato attuale (singolo colpo). >1 genera
        # N candidati per tentativo e sceglie il primo che passa il gate
        # deterministico (write_file -> AST scanner + runtime verifier).
        n = self._best_of_n(task, cfg)
        for attempt in range(max(1, int(cfg.max_attempts))):
            for cand_idx in range(n):
                attempts += 1
                self.last_attempts = attempts
                prompt = self._fast_lane_prompt(
                    rel_path, task, content_before,
                    error=last_error if (attempt > 0 or cand_idx > 0) else "",
                )
                system = ("You are a coding assistant. Output only the "
                          "new file content.")
                max_tokens = int(cfg.max_tokens)
                governed = self._govern_model_prompt(
                    prompt, system, self.model_key,
                    output_tokens=max_tokens)
                if not governed.ok:
                    self.log.warning(
                        f"[{self.agent_id}] fast lane bloccata dal Context "
                        f"Governor: {governed.reason}")
                    self.memory.add_event({
                        "type": "task_failed",
                        "content": (f"fast lane budget superato: {rel_path} "
                                    f"errore={governed.reason[:200]}"),
                    })
                    return (f"ERROR: context budget exceeded su {rel_path}: "
                            f"{governed.reason}")
                prompt = governed.prompt
                try:
                    raw = self.models.call(
                        model_key=self.model_key,
                        prompt=prompt,
                        system=system,
                        max_tokens=max_tokens,
                    )
                except Exception as e:
                    last_error = f"chiamata LLM fallita: {e}"
                    self.log.warning(
                        f"[{self.agent_id}] fast lane attempt {attempt+1} "
                        f"cand {cand_idx+1}/{n} errore: {e}")
                    continue
                content = self._strip_fences(raw)
                if not content:
                    last_error = "risposta vuota dal modello"
                    continue
                last_content = content
                # Scrittura via ToolSet: eredita AST scanner, safe path,
                # runtime verifier e rollback (difese deterministiche).
                result = self.tools.write_file(rel_path, content)
                if not str(result).startswith("ERROR"):
                    self.last_code = content
                    self.memory.add_event({
                        "type": "task_end",
                        "content": (f"fast lane: {rel_path} tentativi="
                                    f"{attempts} model={self.model_key} "
                                    f"best_of_n={n} cand={cand_idx+1}"),
                    })
                    preview = content[:160] + "..." if len(content) > 160 else content
                    return (f"File scritto in corsia veloce: {rel_path} "
                            f"(tentativi: {attempts}, best_of_n={n})\n{preview}")
                last_error = str(result)
                self.log.warning(
                    f"[{self.agent_id}] fast lane attempt {attempt+1} "
                    f"cand {cand_idx+1}/{n} rifiutato: "
                    f"{last_error[:200]}")

        self.last_code = last_content
        self.memory.add_event({
            "type": "task_failed",
            "content": (f"fast lane fallita: {rel_path} tentativi={attempts} "
                        f"errore={last_error[:200]}"),
        })
        return f"ERROR: corsia veloce fallita su {rel_path}: {last_error}"

