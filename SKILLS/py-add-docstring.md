---
id: py-add-docstring
title: Add docstring to existing function
keywords: docstring, aggiungi docstring, documenta funzione, add docstring, documenta la funzione
---
# Recipe: add a docstring to an existing function

STEPS:
1. read_file on the target file to confirm the function name.
2. Call add_docstring (NOT write_file/patch_code) with this JSON shape:
```json
{"thought":"add docstring","action":"add_docstring","args":["path/to/file.py","function_name","One-line docstring."],"done":false}
```
3. After tool result OK, reply done=true.

RULES:
- Use add_docstring. args = [path, function_name, docstring_text].
- Do NOT rewrite the whole file. Do NOT use patch_code for docstrings.
- Keep docstring short and factual.
