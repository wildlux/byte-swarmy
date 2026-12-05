"""test_rag_store.py — ingest/list/search/read per RAG documenti.

Offline, deterministico.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import CORE.rag_store as rs  # noqa: E402


def test_ingest_list_search_read(tmp_path):
    base = tmp_path / "ingested"
    doc = tmp_path / "note.md"
    doc.write_text("# Titolo\n\nIl circuito LED usa una resistenza da 330 ohm.\n\n"
                   "La batteria è da 9V.", encoding="utf-8")
    meta = rs.ingest(doc, base=base)
    assert meta.doc_id
    assert meta.chars > 10

    docs = rs.list_docs(base=base)
    assert len(docs) == 1
    assert docs[0].name == "note.md"

    text = rs.read_doc(meta.doc_id, base=base)
    assert "330 ohm" in text

    hits = rs.search("resistenza led circuito", k=3, base=base)
    assert hits
    assert hits[0]["doc_id"] == meta.doc_id
    assert "resistenza" in hits[0]["text"].lower() or "led" in hits[0]["text"].lower()


def test_ingest_dedup_stesso_contenuto(tmp_path):
    base = tmp_path / "ingested"
    doc = tmp_path / "a.txt"
    doc.write_text("ciao mondo", encoding="utf-8")
    rs.ingest(doc, base=base)
    rs.ingest(doc, base=base)
    docs = rs.list_docs(base=base)
    assert len(docs) == 1


def test_search_query_vuota(tmp_path):
    base = tmp_path / "ingested"
    assert rs.search("", k=3, base=base) == []
