# Namespace: Orchestrator
# Modulo: CORE.orchestrator
# Orchestrator API — cheat sheet (byte-swarmy)

Modulo: CORE.orchestrator. Il worker NON istanzia l'orchestratore (è il
processo padre); questo ref serve per scrivere codice che lo richiama o
per capire le sue funzioni di bootstrap.

## Funzioni di modulo
- `setup_logger(config)` → logger
- `load_config(path="CONFIG/config.toml")` → dict
- `main()` → entry point CLI

## Classe `Orchestrator`
Costruttore: `Orchestrator(config_path="CONFIG/config.toml")`.

Metodi pubblici (API stabile):
- `preflight_and_queue(prompt, params)`
- `run()`

## Coda task: `TaskQueue`

# Modulo: CORE.task_queue
# Namespace: TaskQueue

La coda persistente usata dall'orchestratore è separata in `task_queue.py`.

```python
from pathlib import Path
from CORE.task_queue import TaskQueue

queue = TaskQueue(Path("tasks"), logger)
task_id = queue.add({
    "id": "task-1",
    "title": "Esempio",
    "description": "Aggiunge un task alla coda",
})
prossimo = queue.next_pending()  # dict | None
```

Metodi principali: `add(task) -> id`, `next_pending()`, `peek_pending()`,
`claim_by_id(id)`, `mark_done(id, result)`, `mark_failed(id, reason)`,
`list_tasks()`, `stats()`.

## Note
- Non istanziare `Orchestrator` dal worker: è già in esecuzione come
  processo padre (PID in `state/orchestrator.pid`).
- Per interagire dal worker: tool swarm_status, swarm_time, pause,
  resume, cancel_task, approve_task, run_audit (vedi toolset_api.md).

## Regola d'oro
L'orchestratore è il supervisore: il worker non lo tocca direttamente.
Se serve uno stato, usa `state/` o i tool swarm_*.
