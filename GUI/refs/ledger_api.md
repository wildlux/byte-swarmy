# Modulo: CORE.debt_ledger
# Debt Ledger API — cheat sheet (byte-swarmy)

Registro debito tecnico (SQLite, `state/debt_ledger.db`). Usa questa API Python (non SQL libero).

## Import
```python
from CORE.debt_ledger import add, next, mark, get, list_items, stats, context_for_file
```

## API reale (firme)
- `add(project_root, kind, file_path, title, rationale="", priority=2, effort="s") -> dict`
  - `kind`: `"refactor"|"optimization"|"test"|"docs"`
  - `priority`: 1 (alta), 2 (media), 3 (bassa)
  - `effort`: `"xs"|"s"|"m"|"l"`
  - ritorna l'item creato (dict con `id`, `status`, ...)
- `next(project_root=None, prefer_kind=None) -> dict | None`
  - ritorna il prossimo item `open` (priority ASC, created ASC); `None` se coda vuota
- `mark(project_root, item_id, status) -> dict`
  - `status`: `"open"|"in_progress"|"verify"|"done"|"stale"`
- `get(project_root, item_id) -> dict`
- `list_items(project_root, status=None, limit=50) -> list[dict]`
- `stats(project_root=None) -> dict`  (conteggi per stato)
- `context_for_file(project_root, file_path, cap=30) -> list[dict]` (simboli code_map, fail-open)
- `init(project_root=None) -> None` (idempotente)

## Esempio minimo
```python
from CORE.debt_ledger import add, next as next_item

item = add(None, "refactor", "CORE/worker.py", "Estrarre helper", "riduce complessità", priority=2, effort="s")
todo = next_item(None)  # prossimo item open
```

Nota: `project_root` può essere `None` (default repo) o un path.
