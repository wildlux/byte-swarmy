---
id: py-class-module
title: Python class module with dunder methods (single file)
keywords: classe, class, __len__, __contains__, __iter__, __str__, dunder, protocollo, collezione, collection, stack, pila, metodi, methods, eccezioni, exceptions
---
# Recipe: Python class module (single file)

STEPS:
1. Create project/main.py from the TEMPLATE.
2. Replace ONLY {{...}}; adapt the method name/parameters to the task.
3. done=true with the requested markers printed.

TEMPLATE (keep every line that has no {{...}} exactly as-is):
```python
class {{ CLASS }}:
    def __init__(self):
        self.items = []

    def {{ METHOD }}(self, item):
        self.items.append(item)

    def __len__(self):
        return len(self.items)

    def __contains__(self, item):
        return item in self.items

    def __iter__(self):
        return iter(self.items)


def main():
    coll = {{ CLASS }}()
    try:
        coll.{{ METHOD }}("a")
    except Exception as e:
        print(e)
    # MARKERS: print EXACTLY the requested ones, e.g. print(f"LEN={len(coll)}")
    for item in coll:
        print(item)


if __name__ == "__main__":
    main()
```

RULES:
- Replace every {{...}}; a placeholder left is a SyntaxError.
- Drain with `for item in coll: print(item)`; never `next(iter(x))` in a loop.
- Print EVERY requested marker exactly (LEN=3, HAS=True).
- Custom exceptions: `class NomeError(Exception)` and use them in `except`.
- If the project map already has the class/function, import it; otherwise define it.
- All code stays inside `main()`.
