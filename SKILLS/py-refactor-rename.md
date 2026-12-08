---
id: py-refactor-rename
title: Python rename symbol across files (multi-file refactoring)
keywords: rinomina, rename, rinominare, classe, tutto il progetto, referenzia, referenziato, dipendenze, multi-file, multi file
---
# Recipe: rename symbol across files (multi-file)

STEPS (follow in order):
1. Identify the symbol to rename (class/function) and its DEFINITION:
   look for `class {{OLD NAME}}` or `def {{OLD NAME}}` in the file
   where it is defined.
2. Find ALL files that reference it: definition, imports, call sites
   `{{OLD NAME}}(...)` and `import {{OLD NAME}}` in the modules named
   in the task (e.g. utils.py, app.py) and in their tests
   (e.g. test_app.py). Do NOT touch other parts.
3. Rename it to the same name in EVERY referenced file, including the
   definition: the class/function keeps the SAME signature and behavior.
   Also update error strings and comments that explicitly mention the
   old name.
4. Do NOT change the logic: only the name. No reformatting of the rest
   of the code, no moving functions between files.
5. done=true with one line: symbol renamed in N files (list).

RULES:
- Rename ALL references found, not only the definition: a symbol renamed
  only in the definition breaks imports.
- Do not rename homonymous symbols in modules NOT involved in the task.
- Do not add new files unless the task asks for it.
