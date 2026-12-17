# Modulo: CORE.debt_ledger
# Debt ledger — cheat sheet (byte-swarmy)

## API Python (uso da codice) — FIRME REALI
```python
from CORE.debt_ledger import add, next as next_item

# aggiungi item (project_root=None = repo corrente)
item = add(None, "refactor", "CORE/worker.py", "Titolo", "Perché", priority=2, effort="s")

# prendi il prossimo item open
todo = next_item(None)
```

Firme reali:
- `add(project_root, kind, file_path, title, rationale="", priority=2, effort="s") -> dict`
- `next(project_root=None, prefer_kind=None) -> dict | None`
- `mark(project_root, item_id, status) -> dict`
- `get(project_root, item_id) -> dict`
- `list_items(project_root, status=None, limit=50) -> list[dict]`
- `stats(project_root=None) -> dict`

## CLI (comandi)
```bash
D=".venv/bin/python -m CORE.debt_ledger"
$D add [--root project/<nome>] --kind refactor|optimization|test|docs \
    --file <path> --title "Cosa" --rationale "Perché, con dati" \
    [--priority 1|2|3] [--effort xs|s|m|l]
$D next [--root ...]          # item valido a priorità più alta
$D list [--root ...] [--status open|done|in_progress|stale]
$D mark <id> in_progress|done|open [--root ...]
$D done <id> [--root ...]
$D get <id> [--root ...]
$D context <file> [--root ...]  # simboli dal code_map
$D stats [--root ...]
```

## Regole
- kind: `refactor|optimization|test|docs`
- effort: `xs|s|m|l` | priority: `1|2|3`
- `project_root` può essere `None` (default repo) o path.
