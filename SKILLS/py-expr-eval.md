---
id: py-expr-eval
title: Python expression evaluator (dict variables) (single file)
keywords: espressione, expression, eval, valuta, parser, variabili, dizionario, calcolo, formula, x * y
---
# Recipe: expression evaluator (single file)

STEPS (follow in order):
1. Create project/main.py using the TEMPLATE below.
2. 3. done=true with a one-line result.

TEMPLATE (keep every line that has no {{...}} exactly as-is):
```python
# Task variables
variabili = {"x": 5, "y": 3}

# Task expression
espressione = "x * y + 2"

# Safe evaluation with eval (only the dictionary variables)
risultato = eval(espressione, {"__builtins__": {}}, variabili)
print(f"RESULT={risultato}")


if __name__ == "__main__":
    pass
```

RULES:
- - Use eval() with __builtins__ disabled and the variables dict as
  globals/locals — NEVER eval() without restrictions.
- Replace the dict and the expression with the ones from the task.
- Print RESULT= with the computed value.
- Support +, -, *, / and the variables in the dict.