---
id: py-refactor
title: Python refactoring (rename, extract, typehints, async, modularize) (single file)
keywords: refactoring, refactor, rinomina, rename, estrai metodo, estrai funzione, extract method, extract function, funzione separata, validate_input, type hints, annotazioni, async, await, asincrono, modularize, moduli, separa, split, riuso, multi-file
---
# Recipe: refactoring (single file)

STEPS:
1. Read existing main.py; preserve behavior. Do not replace real code with TEMPLATE.
2. Choose ONE operation from the table.
3. EXTRACT: insert exact new name; move/call logic; preserve prints.
4. `lint_code`, then `run_test_suite`.
5. done=true only after tests ran; if failed, fix/rerun. Never `not_tested`.

## OPERATION
| Task says... | Operation | Delta |
|---|---|---|
| rinomina, rename, symbol | RENAME | rename the def and its call |
| estrai, extract, method, validate_input | EXTRACT | move the logic into the new function and call it |
| type hints, annotations, types | TYPEHINTS | annotate params and return |
| async, await, asynchronous | ASYNC | `async def`, `await`, `asyncio.run(main())` |
| modularize, split, modules | MODULARIZE | two functions and two markers |

## TEMPLATE
```python
def {{ NEW NAME }}({{ PARAMS }}):
    """{{ WHAT }}"""
    {{ BODY }}
    return {{ RESULT }}


def main():
    result = {{ NEW NAME }}({{ ARGS }})
    print(f"{{ MARKER }}={result}")


if __name__ == "__main__":
    main()
```

RULES:
- ONE file: project/main.py. Keep the program output identical.
- EXTRACT: the new function MUST have the exact name the task asks for.
- ASYNC: use `async def` + `await` + `asyncio.run(main())`.
- MODULARIZE: two functions, two prints, one `main()`.
- Replace every {{...}} in TEMPLATE; print marker only if requested.
