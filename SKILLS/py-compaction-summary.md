---
id: py-compaction-summary
title: Python compattazione/riassunto testo (single file)
keywords: compattazione, compact, riassunto, summary, sintesi, condensare, comprimere, testo lungo, log, file grande, ridurre, riassumi, sintetizza, comprimi, riduci, condensa, output lungo, testo grande
---
# Recipe: text compaction/summarization (single file)

STEPS:
1. Create project/main.py from the TEMPLATE.
2. Replace ONLY {{...}}; set max_lines from the task if given.
3. done=true with the exact RESULT marker requested.

TEMPLATE (keep every line that has no {{...}} exactly as-is):
```python
import sys


def compact_text(text: str, max_lines: int = 10) -> str:
    """Dedupe lines; keep keywords and head/tail."""
    lines = list(dict.fromkeys(
        ln.strip() for ln in text.splitlines() if ln.strip()))
    if len(lines) <= max_lines:
        return "\n".join(lines)
    keys = ("error", "warn", "fail", "def ", "class ", "import", "TODO")
    important = [ln for ln in lines if any(k in ln for k in keys)]
    half = max_lines // 2
    picked = lines[:half] + important + lines[-half:]
    return "\n".join(list(dict.fromkeys(picked))[:max_lines])


def main():
    if len(sys.argv) > 1:
        text = open(sys.argv[1], encoding="utf-8", errors="replace").read()
    else:
        text = sys.stdin.read()
    compact = compact_text(text)
    print("=== COMPACTED ===")
    print(compact)
    print(f"RESULT={len(compact.splitlines())}")


if __name__ == "__main__":
    main()
```

RULES:
- Use compact_text() to shrink long text; never modify the original.
- Print the exact RESULT marker requested (TEMPLATE prints compacted lines).
- If the task asks for word frequencies, add Counter(words).most_common(top).
