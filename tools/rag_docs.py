#!/usr/bin/env python3
"""CLI per RAG documenti (ingest/list/search/read).

Uso:
  .venv/bin/python tools/rag_docs.py ingest /path/file.pdf
  .venv/bin/python tools/rag_docs.py list
  .venv/bin/python tools/rag_docs.py search "query" -k 5
  .venv/bin/python tools/rag_docs.py read <doc_id>
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.rag_store import ingest, list_docs, search, read_doc  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_ing = sub.add_parser("ingest")
    p_ing.add_argument("path")
    p_ing.add_argument("--name")
    sub.add_parser("list")
    p_s = sub.add_parser("search")
    p_s.add_argument("query")
    p_s.add_argument("-k", type=int, default=5)
    p_r = sub.add_parser("read")
    p_r.add_argument("doc_id")
    args = ap.parse_args(argv)

    if args.cmd == "ingest":
        m = ingest(args.path, name=args.name)
        print(json.dumps(m.__dict__, ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "list":
        print(json.dumps([m.__dict__ for m in list_docs()], ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "search":
        print(json.dumps(search(args.query, k=args.k), ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "read":
        print(read_doc(args.doc_id))
        return 0
    return 1


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
