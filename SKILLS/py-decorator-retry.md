---
id: py-decorator-retry
title: Python retry decorator (single file)
keywords: decoratore, decoratori, decorator, retry, ritenta, tentativo, tentativi
---
# Recipe: retry decorator (single file)

STEPS (follow in order):
1. Create project/main.py using the TEMPLATE below.
2. 3. done=true with a one-line result.

TEMPLATE (keep every line that has no {{...}} exactly as-is):
```python
from functools import wraps


def retry(max_tentativi=3):
    """Ritenta func fino a max_tentativi volte se solleva eccezione."""
    def decoratore(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            for tentativo in range(1, max_tentativi + 1):
                try:
                    print(f"TENTATIVO={tentativo}")
                    return func(*args, **kwargs)
                except Exception:
                    if tentativo == max_tentativi:
                        raise
        return wrapper
    return decoratore


_chiamate = {"n": 0}


@retry(max_tentativi=3)
def {{ FUNCTION NAME }}({{ PARAMETERS }}):
    """{{ WHAT IT COMPUTES }}"""
    _chiamate["n"] += 1
    if _chiamate["n"] < 3:
        raise ValueError("fail")
    return {{ COMPUTATION }}


def main():
    result = {{ FUNCTION NAME }}({{ ARGUMENTS }})
    print(f"RESULT={result}")


if __name__ == "__main__":
    main()
```

RULES:
- The retry decorator MUST be defined and applied with @ to the function.
- Print TENTATIVO=n on EVERY attempt (including the last successful one).
- The target function must fail the first 2 times and succeed on the 3rd.
- Use an external counter (_chiamate) to simulate the failure.
- Use the EXACT quantity from the task for the final result.
- Adjust the final print marker to the one the task requests.