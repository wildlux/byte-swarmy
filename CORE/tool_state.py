# -*- coding: utf-8 -*-
"""Mixin ToolSet: stato worker, snapshot/backup, subagent."""

from __future__ import annotations

import shutil
import time
from pathlib import Path

from CORE.import_check import blocking, check_path, format_issues
from SAFETY.security import SecurityError, safe_project_path


class ToolStateMixin:
    def set_worker(self, worker: str) -> None:
        """Imposta l'id usato nei log di sicurezza (single-thread)."""
        self.worker = worker or "worker"

    def set_subagents(self, registry) -> None:
        """Collega il registry dei subagent (senza chiamare l'LLM)."""
        self.subagents = registry

    # ------------------------------------------------------------------
    # P1-2 — gate import-check (nomi indefiniti = API allucinate)
    # ------------------------------------------------------------------
    def reset_touched(self) -> None:
        """Azzera i file tracciati: chiamato a inizio task dal worker."""
        self.touched_python.clear()

    def _track_python(self, path: str) -> str:
        """Registra un .py scritto e ritorna l'eventuale warning.

        Non blocca la scrittura: a metà task un file può citare un modulo
        che verrà creato dopo. Il blocco vero è sul `done` del worker
        (come il test-gate C78); qui il feedback è immediato per poter
        correggere subito.
        """
        if not str(path).endswith(".py"):
            return ""
        try:
            full = safe_project_path(path, self.project_root)
        except Exception:
            return ""
        self.touched_python[str(path)] = str(full)
        issues = blocking(check_path(full))
        if not issues:
            return ""
        # Log neutro: evita le stringhe contate dal pattern D4 nei log;
        # il warning resta nel valore di ritorno (visto dal modello) e il
        # gate reale e' pending_import_issues() su done.
        self.log.warning(
            f"import-check {path}: {len(issues)} unresolved identifier(s)")
        return ("IMPORT-CHECK WARNING: unresolved identifiers (the `done` will be "
                "rejected while they remain):\n"
                + format_issues(issues, limit=5))

    def pending_import_issues(self) -> dict[str, list]:
        """Ricalcola i nomi indefiniti sui .py toccati (solo esistenti).

        Ritorna {path_relativo: [Issue, ...]} solo per i file che ancora
        hanno errori bloccanti — quindi una patch successiva che li
        corregge fa sparire il blocco.
        """
        pending: dict[str, list] = {}
        for rel, full in self.touched_python.items():
            if not Path(full).exists():
                continue
            issues = blocking(check_path(full))
            if issues:
                pending[rel] = issues
        return pending

    # ------------------------------------------------------------------
    # Robustezza #2 — snapshot pre-write (backup deterministico)
    # ------------------------------------------------------------------
    def _snapshot_path(self, rel_path: str):
        """Path del backup per questo file/sessione, o None se non applicabile."""
        try:
            full = safe_project_path(rel_path, self.project_root)
        except Exception:
            return None
        if not full.exists() or not full.is_file():
            return None
        backups_root = Path(self.cfg["paths"].get("backups_dir", "./backups"))
        session_dir = backups_root / f"prewrite-{self._backup_session_ts}"
        dest = session_dir / rel_path
        try:
            dest.resolve().relative_to(session_dir.resolve())
        except ValueError:
            return None
        return dest

    def snapshot_before_write(self, path: str) -> str:
        """Copia il file corrente in backups/prewrite-<ts>/<relpath>.

        Chiamato prima di ogni scrittura sovrascrivente. Fail-open: se il
        backup fallisce, la scrittura procede (il backup è una rete, non
        un gate). Ritorna il path del backup o '' se non applicabile.
        """
        dest = self._snapshot_path(path)
        if dest is None:
            return ""
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(safe_project_path(path, self.project_root), dest)
            self._prune_prewrite_backups()
            return str(dest)
        except Exception as e:
            self.log.warning(f"snapshot pre-write fallito per {path}: {e}")
            return ""

    def restore_from_backup(self, path: str, session_ts: int | None = None) -> str:
        """Ripristina un file dal backup pre-write.

        session_ts: timestamp della sessione (default: quella corrente).
        Ritorna 'OK: ...' o 'ERROR: ...'.
        """
        ts = session_ts if session_ts is not None else self._backup_session_ts
        try:
            full = safe_project_path(path, self.project_root)
        except Exception as e:
            return f"ERROR: {e}"
        backups_root = Path(self.cfg["paths"].get("backups_dir", "./backups"))
        src = backups_root / f"prewrite-{ts}" / path
        if not src.exists() or not src.is_file():
            return f"ERROR: backup not found for {path} (session {ts})"
        try:
            full.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, full)
            return f"OK: restored {path} from prewrite-{ts} backup"
        except Exception as e:
            return f"ERROR: restore failed: {e}"

    def _prune_prewrite_backups(self) -> None:
        backups_root = Path(self.cfg["paths"].get("backups_dir", "./backups"))
        if not backups_root.exists():
            return
        sessions = sorted(backups_root.glob("prewrite-*"),
                          key=lambda p: p.name)
        keep = max(1, self._backup_retention)
        for old in sessions[:-keep]:
            try:
                shutil.rmtree(old)
            except Exception:
                pass

    def retrieve_similar_task(self, query: str, k: int = 3) -> str:
        """Fase F: retrieval TF-IDF di task gia' chiusi con soluzione.

        Costruisce l'indice dal corpus di feedback (output completi) e,
        in fallback, da queue.db (result troncati). Ritorna i top-k
        simili formattati per l'iniezione nel prompt. Zero LLM.
        """
        try:
            from CORE import retrieval as _ret
            state_dir = self.cfg["paths"].get("state_dir", "./state")
            tasks_dir = self.cfg["paths"].get("tasks_dir", "./tasks")
            r = _ret.build_from_corpus(state_dir)
            if not r.tasks:
                r = _ret.build_from_queue_db(tasks_dir=tasks_dir,
                                            state_dir=state_dir)
            results = r.retrieve(query, k=max(1, int(k)))
            return r.format_results(results)
        except Exception as e:
            self.log.warning(f"retrieve_similar_task fallito: {e}")
            return f"ERROR: retrieval failed: {e}"

    # ----- subagent: creazione/rendicontazione figli (no LLM in spawn) -----
    def spawn_subagent(self, model_key: str, task: str) -> str:
        """Crea un subagent con ruolo modello esistente. Non lo esegue."""
        if self.subagents is None:
            return "ERROR: subagent registry not initialized."
        return self.subagents.spawn(
            self.worker, model_key, task,
            depth=getattr(self, "subagent_depth", 0))

    def get_subagent_report(self, agent_id: str) -> str:
        """Report del figlio; se pending applica i gate e lo esegue."""
        if self.subagents is None:
            return "ERROR: subagent registry not initialized."
        return self.subagents.get_report(agent_id)

    def list_subagents(self) -> str:
        """Elenco dei figli creati in questa sessione."""
        if self.subagents is None:
            return "ERROR: subagent registry not initialized."
        return self.subagents.list_agents()

