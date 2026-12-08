---
id: py-arch-decision
title: Python architectural decision (pattern choice) (single file)
keywords: architettura, architecture, pattern, design, scelta, trade-off, struttura, progettazione, sistema
---
# Recipe: architectural decision (single file)

STEPS (follow in order):
1. Read the task and choose ONE pattern from the DECISION TREE table.
2. Print # PATTERN_SCELTO=<name> and # TRADEOFF=<reason> as the first 2 lines of the file.
3. Create project/main.py using the generic TEMPLATE + the chosen pattern.
4. 5. done=true with a one-line result.

## DECISION TREE (choose the FIRST match)

| # | If the task mentions... | Pattern |
|---|---|---|
| 1 | large file, streaming, line by line, limited memory | GENERATOR |
| 2 | resource to open/close, with, cleanup | CONTEXT_MANAGER |
| 3 | wrap, measure, retry, log, cache | DECORATOR |
| 4 | thread, concurrency, producer-consumer, lock | THREADING |
| 5 | shared state, CRUD, persistence, data | CLASS |
| 6 | CLI, arguments, flags, subcommands | ARGPARSE |
| 7 | cache, memoize, lru, optimization, reusable result | CACHE |
| 8 | retry, backoff, resilience, fault tolerance | RETRY |
| 9 | validation, input, schema, pydantic, data checks | VALIDATION |
| fallback | none of the above | CLASS |

TEMPLATE (keep every line that has no {{...}} exactly as-is):
```python
# PATTERN_SCELTO={{ PATTERN FROM THE TABLE }}
# TRADEOFF={{ ONE-LINE REASON }}
# (CACHE: functools.lru_cache; RETRY: exponential backoff; VALIDATION: schema check)


def main():
    {{ IMPLEMENTATION OF THE CHOSEN PATTERN }}
    print(f"{{ MARKER }}={{ VALUE }}")


if __name__ == "__main__":
    main()
```

RULES:
- Before writing code, the first line of the file MUST be: # PATTERN_SCELTO=<name>
- The second line MUST be: # TRADEOFF=<one-line reason>
- PATTERN_SCELTO is a CODE comment, not a print. print() only emits the task markers.
- If the task fits no category -> use CLASS (fallback).