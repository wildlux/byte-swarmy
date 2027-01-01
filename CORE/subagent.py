"""
CORE/subagent.py — registry deterministico di subagent a un solo livello.

Un subagent è un `Worker` con `agent_id`, `AgentMemory` e `model_key` propri,
creato da un worker padre per un sotto-task delimitato. Il modulo:

- valida il modello richiesto contro `[models.*]` del config (nessun ruolo nuovo
  inventato al volo);
- vieta l'annidamento (profondità max 1) e limita il numero di figli;
- non chiama MAI l'LLM in fase di costruzione: il figlio gira solo quando
  `run()`/`get_subagent_report()` lo richiede, con cap wall-clock;
- applica i gate termico (≤60 °C) e `state/pause.flag` prima di ogni run.

I test usano `temp_fn` e `runner` iniettati: zero LLM, zero rete.
"""
from __future__ import annotations

import re
import threading
import time
import uuid
from pathlib import Path
from typing import Callable

MAX_DEPTH = 1
MAX_CHILDREN = 4
MAX_TOTAL = 32
MAX_TASK_CHARS = 4000
TEMP_LIMIT = 60.0
SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
EXCLUDED_MODELS = frozenset({"orchestrator", "planner", "embedding"})


def read_max_temp() -> float | None:
    """Temperatura massima letta dai sensori sysfs (None se non disponibile)."""
    values = []
    for sensor in Path("/sys/class/thermal").glob("thermal_zone*/temp"):
        try:
            values.append(float(sensor.read_text().strip()) / 1000.0)
        except (OSError, ValueError):
            continue
    return max(values) if values else None


class SubagentRegistry:
    """Registry locale di figli: creazione, esecuzione limitata, report."""

    def __init__(self, config: dict, model_client, logger,
                 temp_fn: Callable[[], float | None] | None = None,
                 pause_file: Path | None = None,
                 runner: Callable | None = None):
        self.config = config
        self.models = model_client
        self.log = logger
        self.temp_fn = temp_fn or read_max_temp
        state = config.get("paths", {}).get("state_dir", "state")
        self.pause_file = Path(pause_file or Path(state) / "pause.flag")
        self.runner = runner
        self._children: dict[str, list[str]] = {}
        self._records: dict[str, dict] = {}
        self._lock = threading.RLock()

    def model_keys(self) -> set[str]:
        """Ruoli modello utilizzabili come subagent (solo worker esistenti)."""
        return {
            key for key, value in self.config.get("models", {}).items()
            if isinstance(value, dict) and value.get("name")
            and key not in EXCLUDED_MODELS
        }

    def spawn(self, parent_id: str, model_key: str, task: str,
              depth: int = 0) -> str:
        """Crea un figlio senza eseguirlo. Ritorna il suo agent_id."""
        if not isinstance(parent_id, str) or not SAFE_ID.fullmatch(parent_id):
            return "ERROR: invalid parent_id ([A-Za-z0-9_-], 1-64 chars)."
        if not isinstance(model_key, str) or model_key not in self.model_keys():
            valid = ", ".join(sorted(self.model_keys()))
            return f"ERROR: invalid model '{model_key}'. Available: {valid}."
        if not isinstance(task, str) or not task.strip():
            return "ERROR: empty subagent task."
        if len(task) > MAX_TASK_CHARS:
            return f"ERROR: task troppo lungo (>{MAX_TASK_CHARS} caratteri)."
        if not isinstance(depth, int) or isinstance(depth, bool) or depth < 0:
            return "ERROR: invalid depth."
        if depth >= MAX_DEPTH:
            return f"ERROR: annidamento vietato (profondità max {MAX_DEPTH})."
        if len(self._children.get(parent_id, [])) >= MAX_CHILDREN:
            return f"ERROR: limite di {MAX_CHILDREN} figli per agente raggiunto."
        if len(self._records) >= MAX_TOTAL:
            return f"ERROR: limite globale di {MAX_TOTAL} subagent raggiunto."

        agent_id = f"sub-{parent_id}-{uuid.uuid4().hex[:8]}"
        try:
            worker = self._build_worker(agent_id, model_key, depth)
        except Exception as e:
            return f"ERROR: creazione subagent fallita: {e}"

        with self._lock:
            self._records[agent_id] = {
                "agent_id": agent_id, "parent": parent_id, "model_key": model_key,
                "task": task.strip(), "depth": depth, "worker": worker,
                "status": "pending", "report": None,
                "thread": None,
                "created": time.strftime("%Y%m%d-%H%M%S"),
            }
            self._children.setdefault(parent_id, []).append(agent_id)
        return (f"OK: subagent '{agent_id}' created (model {model_key}, "
                f"depth {depth}). "
                f"Use get_subagent_report('{agent_id}') to run it and "
                f"get the report.")

    def _build_worker(self, agent_id: str, model_key: str,
                      depth: int = 0):
        """Costruisce Worker + AgentMemory + ToolSet senza chiamare l'LLM."""
        from CORE.memory import AgentMemory
        from CORE.tools import ToolSet
        from CORE.worker import Worker

        state = Path(self.config.get("paths", {}).get("state_dir", "state"))
        state.mkdir(parents=True, exist_ok=True)
        memory = AgentMemory(agent_id=agent_id, state_dir=state,
                             model_client=self.models, logger=self.log)
        tools = ToolSet(self.config, self.log)
        # P0 1.4: il figlio nasce a depth+1; il suo spawn_subagent
        # richiederà quel depth e verrà bloccato da MAX_DEPTH.
        tools.subagent_depth = depth + 1
        worker = Worker(agent_id=agent_id, model_key=model_key, tools=tools,
                        memory=memory, model_client=self.models, logger=self.log)
        # Anche con runner iniettato i tool devono conoscere il loro agente.
        tools.set_worker(agent_id)
        return worker

    def _gate(self) -> str | None:
        """Blocco termico / pause. Ritorna il motivo oppure None."""
        if self.pause_file.exists():
            return "BLOCKED: state/pause.flag presente, run subagent sospeso."
        try:
            temp = self.temp_fn()
        except Exception as e:
            return f"BLOCKED: temperature not verified ({e})."
        if temp is None:
            return "BLOCKED: temperature not detected, subagent run suspended."
        if temp > TEMP_LIMIT:
            return (f"BLOCKED: {temp:.1f}°C supera il limite di "
                    f"{TEMP_LIMIT:.0f}°C.")
        return None

    def _invoke(self, record: dict, timeout: int) -> str:
        """Esegue il figlio con cap wall-clock, restituendo il report."""
        task = {"id": record["agent_id"],
                "title": record["task"][:80],
                "description": record["task"]}
        holder = {"out": None, "exc": None}

        def target():
            try:
                if self.runner is not None:
                    holder["out"] = self.runner(record["worker"], task)
                else:
                    holder["out"] = record["worker"].execute(task)
            except Exception as e:  # noqa: BLE001 - report come testo, mai sollevare
                holder["exc"] = e

        thread = threading.Thread(
            target=target, daemon=True,
            name=f"subagent-{record['agent_id']}")
        with self._lock:
            record["thread"] = thread
        thread.start()
        thread.join(max(1, int(timeout)))
        if thread.is_alive():
            # P0 1.4: non restituire il report con un figlio ancora vivo.
            # Cancellazione cooperativa + attesa di grazia; se il runner
            # ignora il segnale, il thread resta daemon ma viene segnalato.
            cancel = getattr(record["worker"], "cancel", None)
            if callable(cancel):
                cancel()
            thread.join(max(1, int(timeout)))
            if thread.is_alive():
                self.log.warning(
                    f"subagent {record['agent_id']}: thread ancora vivo "
                    f"dopo timeout e cancellazione")
            return f"TIMEOUT: subagent '{record['agent_id']}' oltre {timeout}s."
        if holder["exc"] is not None:
            return f"ERROR: subagent fallito: {holder['exc']}"
        return str(holder["out"] or "")

    def run(self, agent_id: str, timeout: int = 60) -> str:
        """Esegue un figlio creato, rispettando i gate.

        Idempotente su done/failed e non riavvia mai un figlio ancora in
        esecuzione (un solo thread per record). Dopo un timeout il record
        resta failed: eventuali thread residui non possono essere rilanciati.
        """
        key = str(agent_id).strip()
        with self._lock:
            record = self._records.get(key)
            if record is None:
                return f"ERROR: subagent '{agent_id}' not found."
            if record["status"] == "running":
                return f"ERROR: subagent '{agent_id}' già in esecuzione."
            if record["status"] in ("done", "failed"):
                return record["report"]
        blocked = self._gate()
        if blocked:
            return blocked
        with self._lock:
            # Ricontrollo dopo il gate: un'altra chiamata può aver avviato il figlio.
            if record["status"] == "running":
                return f"ERROR: subagent '{agent_id}' già in esecuzione."
            if record["status"] in ("done", "failed"):
                return record["report"]
            record["status"] = "running"
        try:
            report = self._invoke(record, timeout)
        except Exception as e:  # noqa: BLE001 - mai propagare eccezioni
            report = f"ERROR: subagent fallito: {e}"
        with self._lock:
            record["report"] = report
            record["status"] = ("done" if report.startswith("OK")
                                or not report.startswith(
                                    ("TIMEOUT", "ERROR", "BLOCKED"))
                                else "failed")
        return report

    def get_report(self, agent_id: str) -> str:
        """Report del figlio; se pending lo esegue prima di rispondere."""
        key = str(agent_id).strip()
        with self._lock:
            record = self._records.get(key)
            if record is None:
                return f"ERROR: subagent '{agent_id}' not found."
            status = record["status"]
            if status == "running":
                return f"ERROR: subagent '{agent_id}' già in esecuzione."
            if status != "pending":
                return record["report"]
        return self.run(agent_id)

    def list_agents(self) -> str:
        """Elenco testuale dei figli con stato e modello."""
        if not self._records:
            return "No subagent created."
        lines = [f"SUBAGENT ({len(self._records)}):"]
        for agent_id, rec in sorted(self._records.items()):
            lines.append(f"  {agent_id} · {rec['model_key']} · "
                         f"{rec['status']} · {rec['created']}")
        return "\n".join(lines)
