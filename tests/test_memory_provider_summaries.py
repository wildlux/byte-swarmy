# -*- coding: utf-8 -*-
from pathlib import Path
from CORE.memory_provider import JSONMemoryProvider, SQLiteMemoryProvider


def test_sqlite_get_summaries(tmp_path):
    p = SQLiteMemoryProvider(tmp_path)
    p.save_event("a", {"type": "note", "content": "x", "ts": 1.0})
    p.compact_memory("a", "sum1")
    p.save_event("a", {"type": "note", "content": "y", "ts": 2.0})
    p.compact_memory("a", "sum2")
    got = p.get_summaries("a", limit=10)
    assert [g["summary"] for g in got] == ["sum2", "sum1"]


def test_json_get_summaries(tmp_path):
    p = JSONMemoryProvider(tmp_path)
    p.save_event("a", {"type": "note", "content": "x"})
    p.compact_memory("a", "sum1")
    p.save_event("a", {"type": "note", "content": "y"})
    p.compact_memory("a", "sum2")
    got = p.get_summaries("a", limit=10)
    assert [g["summary"] for g in got] == ["sum2", "sum1"]
