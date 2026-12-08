---
id: py-refactor
title: Python refactoring (rename, extract, typehints, async, modularize) (single file)
keywords: refactoring, rinomina, rename, estrai, extract, type hints, annotazioni, async, await, asincrono, modularize, moduli, separa, split, riuso, multi-file
---
# Recipe: refactoring (single file)

STEPS (follow in order):
1. Read the task and choose ONE operation from the DECISION TREE table.
2. Create project/main.py using the TEMPLATE of the chosen operation.
3. 4. done=true with a one-line result.

## DECISION TREE

| If the task mentions... | Operation | Template |
|---|---|---|
| rinomina, rename, symbol | RENAME | A |
| estrai, extract, method | EXTRACT | B |
| type hints, annotations, types | TYPEHINTS | C |
| async, await, asynchronous | ASYNC | D |
| modularize, separate, split, modules | MODULARIZE | E |

## TEMPLATE A — RENAME
```python
def {{ NEW NAME }}({{ PARAMS }}):
    """{{ WHAT IT COMPUTES }}"""
    return {{ COMPUTATION }}

def main():
    result = {{ NEW NAME }}({{ ARGS }})
    print(f"{{ MARKER }}={result}")

if __name__ == "__main__":
    main()
```

## TEMPLATE B — EXTRACT
```python
def {{ EXTRACTED NAME }}({{ PARAMS }}):
    """{{ WHAT IT COMPUTES }}"""
    {{ BODY }}
    return {{ RESULT }}

def main():
    result = {{ EXTRACTED NAME }}({{ ARGS }})
    print(f"{{ MARKER }}={result}")

if __name__ == "__main__":
    main()
```

## TEMPLATE C — TYPEHINTS
```python
from typing import List, Optional

def {{ NAME }}({{ PARAM }}: {{ TYPE }}) -> {{ RETURN }}:
    """{{ WHAT }}"""
    {{ BODY }}
    return {{ RESULT }}

def main():
    result = {{ NAME }}({{ ARGS }})
    print(f"{{ MARKER }}={result}")

if __name__ == "__main__":
    main()
```

## TEMPLATE D — ASYNC
```python
import asyncio

async def {{ NAME }}({{ PARAMS }}):
    """{{ WHAT }} (async)."""
    await asyncio.sleep(0)
    return {{ RESULT }}

async def main():
    result = await {{ NAME }}({{ ARGS }})
    print(f"{{ MARKER }}={result}")

if __name__ == "__main__":
    asyncio.run(main())
```

## TEMPLATE E — MODULARIZE
```python
# Responsibility 1
def {{ FUNC1 }}({{ PARAMS1 }}):
    """{{ WHAT1 }}"""
    return {{ RESULT1 }}

# Responsibility 2
def {{ FUNC2 }}({{ PARAMS2 }}):
    """{{ WHAT2 }}"""
    return {{ RESULT2 }}

def main():
    r1 = {{ FUNC1 }}({{ ARGS1 }})
    r2 = {{ FUNC2 }}({{ ARGS2 }})
    print(f"{{ MARKER1 }}={r1}")
    print(f"{{ MARKER2 }}={r2}")

if __name__ == "__main__":
    main()
```

RULES:
- Pick the FIRST template that matches. Use ONLY that one.
- - Do NOT change the output of the program.