---
id: py-context-manager
title: Python context manager (__enter__/__exit__) (single file)
keywords: context manager, __enter__, __exit__, risorsa, gestione risorse, apertura e chiusura
---
# Recipe: context manager (single file)

STEPS (follow in order):
1. Create project/main.py using the TEMPLATE below.
2. 3. done=true with a one-line result.

TEMPLATE (keep every line that has no {{...}} exactly as-is):
```python
import time


class Timer:
    """Context manager that measures the ms of a with block."""
    def __enter__(self):
        self.start = time.perf_counter()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.end = time.perf_counter()
        self.elapsed_ms = (self.end - self.start) * 1000
        return False


def main():
    with Timer() as cm:
        result = sum(range(1, 100001))
        print(f"SOMMA={result}")
    print(f"TEMPO={cm.elapsed_ms:.2f}")


if __name__ == "__main__":
    main()
```

RULES:
- `__exit__` signature EXACTLY: `def __exit__(self, exc_type, exc, tb)`.
- `__exit__` returns False (propagate errors) unless the task says to suppress.
- ALWAYS store values as self.attribute (self.start, self.end, self.elapsed_ms) — never local variables, because main() reads them outside the with block via cm.attribute.
- Acquire in `__enter__`, release in `__exit__` — never leak the resource outside the `with` block.
- Adapt the names (Timer, start, end, elapsed_ms) to the task, but keep the self.* pattern in both methods.