---
id: py-arch-decision
title: Python architectural decision (pattern choice) (single file)
keywords: architettura, architecture, architetturale, refactoring architetturale, pattern, pattern class, stato condiviso, single file, design, scelta, scelta pattern, trade-off, struttura, progettazione, sistema
---
# Recipe: architectural decision (single file)

STEPS:
1. Choose ONE pattern from the table (first match).
2. Write the two header comments, then project/main.py from TEMPLATE.
3. done=true with a one-line result.

## DECISION TREE
| # | Task mentions | Pattern |
|---|---|---|
| 1 | large file, streaming, memory | GENERATOR |
| 2 | open/close, with, cleanup | CONTEXT_MANAGER |
| 3 | wrap, measure, retry, log, cache | DECORATOR |
| 4 | thread, concurrency, lock | THREADING |
| 5 | shared state, CRUD, persistence | CLASS |
| 6 | CLI, flags, subcommands | ARGPARSE |
| 7 | cache, memoize, lru | CACHE |
| 8 | retry, backoff, resilience | RETRY |
| 9 | validation, schema, input checks | VALIDATION |
| fallback | none of the above | CLASS |

TEMPLATE:
```python
# PATTERN_SCELTO={{ PATTERN }}
# TRADEOFF={{ ONE-LINE REASON }}


def main():
    {{ IMPLEMENTATION }}
    print(f"{{ MARKER }}={{ VALUE }}")


if __name__ == "__main__":
    main()
```

RULES:
- First line MUST be `# PATTERN_SCELTO=<name>`.
- Second line MUST be `# TRADEOFF=<reason>`.
- These are comments, not prints; print only the task markers.
- No match -> CLASS. CACHE uses functools.lru_cache; RETRY uses backoff; VALIDATION checks input.
