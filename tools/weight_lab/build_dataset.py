#!/usr/bin/env python3
"""Costruisce il dataset di training del Weight Lab (97 esempi chat).

I prompt sono lontani dai 6 casi dell'harness (`CORE/weight_space_harness.py`)
e dai 12 task extra held-out. Scrive JSONL con righe
{"messages": [{"role": "user", ...}, {"role": "assistant", ...}]}.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE import weight_lab as wl  # noqa: E402


def fizzbuzz_lines(n: int) -> str:
    out = []
    for i in range(1, n + 1):
        if i % 15 == 0:
            out.append("FizzBuzz")
        elif i % 3 == 0:
            out.append("Fizz")
        elif i % 5 == 0:
            out.append("Buzz")
        else:
            out.append(str(i))
    return "\n".join(out)


def fizzbuzz_prompt(n: int) -> str:
    return (
        f"Reply with the FizzBuzz output for the numbers 1 to {n}, "
        "one per line (number, Fizz, Buzz or FizzBuzz)."
    )


def reverse_prompt(word: str) -> str:
    return (
        f"Write the content of the string '{word}' backwards, "
        "i.e. readable from right to left. Reply ONLY:\n"
        "RESULT: <text>"
    )


def off_by_one_prompt(var: str, start: int, body_var: str) -> str:
    return (
        f"This loop must iterate over ALL numbers from {start} to {var} inclusive:\n\n"
        f"    for i in range({start}, {var}):\n"
        f"        {body_var} += i\n\n"
        "Fix it. Reply with the corrected code."
    )


def sum_prompt(n: int) -> str:
    return (
        f"Write a Python loop that sums the numbers from 1 to {n}.\n"
        "At the end reply ONLY on this summary line:\n"
        "RESULT: <number>"
    )


def count_prompt(arr: list[int], target: int) -> str:
    return (
        f"Given nums = {arr}, count how many times {target} appears "
        "using a loop. Reply ONLY:\nRESULT: <number>"
    )


def inf_loop_prompt(var: str, limit: int) -> str:
    return (
        "This code never terminates:\n\n"
        f"    {var} = 0\n"
        f"    while {var} < {limit}:\n"
        f"        print({var})\n\n"
        "Fix it with the MINIMAL change. Reply with the complete "
        "corrected code."
    )


def _fizz_examples() -> list[tuple[str, str]]:
    # N=15 (quello dell'harness) e' volutamente escluso.
    numbers = [3, 4, 6, 8, 9, 10, 11, 12, 14, 16, 18, 20, 21, 24, 26, 27, 30,
               32, 33, 35, 38, 40, 45, 50]
    return [(fizzbuzz_prompt(n), fizzbuzz_lines(n)) for n in numbers]


def _reverse_examples() -> list[tuple[str, str]]:
    words = [
        "olleh", "dlrow", "python", "drawer", "level", "stressed",
        "abc123", "qwerty", "casa", "gatto", "321", "banana",
        "kayak", "hello!", "abcd", "rossoblu", "world", "cane",
        "pane", "latte", "mela", "verde", "blu", "sole",
        "luna", "stella", "mare", "monte", "fiume", "città",
        "nonna", "orologio",
    ]
    return [(reverse_prompt(w), f"RESULT: {w[::-1]}") for w in words]


def _off_by_one_examples() -> list[tuple[str, str]]:
    variants = [
        ("m", 1, "total"), ("k", 1, "acc"), ("limit", 1, "total"),
        ("end", 1, "sum_vals"), ("upper", 1, "result"), ("count", 1, "total"),
        ("m", 0, "total"), ("k", 0, "acc"), ("limit", 0, "res"),
        ("end", 2, "total"), ("upper", 2, "acc"), ("count", 1, "s"),
        ("last", 1, "total"), ("stop", 1, "out"), ("max_i", 1, "total"),
        ("n_items", 1, "total"), ("bound", 1, "summa"), ("top", 1, "tot"),
        ("cap", 1, "totale"), ("fine", 1, "total"), ("n_max", 1, "acc"),
        ("length", 1, "total"), ("k", 3, "res"), ("m", 2, "acc"),
    ]
    return [
        (
            off_by_one_prompt(var, start, body),
            f"```python\nfor i in range({start}, {var} + 1):\n    {body} += i\n```",
        )
        for var, start, body in variants
    ]


def _preservation_examples() -> list[tuple[str, str]]:
    examples = []
    for n in [10, 25, 50, 75, 200]:
        examples.append((sum_prompt(n), f"RESULT: {sum(range(1, n + 1))}"))
    for arr, tgt in [
        ([1, 2, 3, 1, 1], 1), ([5, 5, 2, 5], 5), ([4, 4, 4, 4], 4),
        ([9, 1, 9], 9), ([0, 2, 0, 0, 1], 0), ([6, 7, 6, 8, 6, 6], 6),
    ]:
        cnt = sum(1 for x in arr if x == tgt)
        examples.append((count_prompt(arr, tgt), f"RESULT: {cnt}"))
    for var, limit in [("x", 5), ("j", 8), ("k", 12), ("count", 7),
                       ("step", 3), ("n", 15)]:
        examples.append((
            inf_loop_prompt(var, limit),
            f"```python\n{var} = 0\nwhile {var} < {limit}:\n"
            f"    print({var})\n    {var} += 1\n```",
        ))
    return examples


def build_examples() -> list[tuple[str, str]]:
    """Ritorna tutti gli esempi (user, assistant) in ordine deterministico."""
    return (
        _fizz_examples()
        + _reverse_examples()
        + _off_by_one_examples()
        + _preservation_examples()
    )


def write_dataset(path: Path, examples=None) -> Path:
    """Scrive il dataset JSONL in `path` e ritorna il path."""
    examples = build_examples() if examples is None else examples
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    for user, assistant in examples:
        lines.append(json.dumps({
            "messages": [
                {"role": "user", "content": user},
                {"role": "assistant", "content": assistant},
            ]
        }, ensure_ascii=False))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workspace", default=None,
                    help="cartella laboratorio (default: $BYTE_SWARMY_WEIGHT_LAB "
                         "o state/weight_lab)")
    ap.add_argument("--out", default=None,
                    help="file JSONL di output (default: <workspace>/data/train.jsonl)")
    args = ap.parse_args(argv)
    paths = wl.lab_paths(args.workspace)
    out = Path(args.out) if args.out else paths["dataset"]
    examples = build_examples()
    write_dataset(out, examples)
    print(f"scritti {len(examples)} esempi in {out}")
    return 0


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
