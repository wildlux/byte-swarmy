"""Test deterministici per CORE/preferences_db.py (temp dir, no LLM)."""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from CORE import preferences_db as pdb


def test_set_get_and_occurrences(tmp_path):
    rec = pdb.set_pref(tmp_path, "risposta", "italiano", "lingua")
    assert rec["occurrences"] == 1
    assert rec["value"] == "italiano"
    assert rec["category"] == "lingua"
    rec2 = pdb.set_pref(tmp_path, "risposta", "italiano", "lingua")
    assert rec2["occurrences"] == 2
    assert pdb.get_pref(tmp_path, "risposta")["occurrences"] == 2


def test_list_filter_and_delete(tmp_path):
    pdb.set_pref(tmp_path, "a", "1", "x")
    pdb.set_pref(tmp_path, "a", "1", "x")
    pdb.set_pref(tmp_path, "b", "2", "y")
    assert len(pdb.list_prefs(tmp_path)) == 2
    assert [r["key"] for r in pdb.list_prefs(tmp_path, category="x")] == ["a"]
    assert len(pdb.list_prefs(tmp_path, min_occurrences=2)) == 1
    assert pdb.delete_pref(tmp_path, "a") is True
    assert pdb.delete_pref(tmp_path, "a") is False
    assert pdb.get_pref(tmp_path, "a") is None


def test_format_context_block_only_recurring(tmp_path):
    pdb.set_pref(tmp_path, "lingua", "italiano", "lingua")
    assert pdb.format_context_block(tmp_path) == ""
    pdb.set_pref(tmp_path, "lingua", "italiano", "lingua")
    block = pdb.format_context_block(tmp_path)
    assert "USER PREFERENCES (recurring)" in block
    assert "lingua (x2): italiano" in block


def test_legacy_five_column_schema_migration(tmp_path):
    (tmp_path / "state").mkdir()
    conn = sqlite3.connect(str(tmp_path / "state" / "preferences.db"))
    conn.execute("""CREATE TABLE user_preferences (
        key TEXT PRIMARY KEY, value TEXT, category TEXT,
        created_at REAL, updated_at REAL)""")
    conn.commit()
    conn.close()
    rec = pdb.set_pref(tmp_path, "lingua", "123", "general")
    assert rec["occurrences"] == 1
    assert rec["value"] == "123"  # stringa non viene convertita in int
    assert pdb.set_pref(tmp_path, "lingua", "123", "general")["occurrences"] == 2


def test_import_from_persistent_memory(tmp_path):
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / "persistent_memory.json").write_text(json.dumps({
        "user_profile": {"clarification_preferences": {"stile": "conciso"}}
    }))
    assert pdb.import_from_persistent_memory(tmp_path) == 1
    assert pdb.import_from_persistent_memory(tmp_path) == 0  # idempotente
    assert pdb.get_pref(tmp_path, "stile")["value"] == "conciso"
