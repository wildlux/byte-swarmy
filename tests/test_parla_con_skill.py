"""Test skill parla-con + lookup sessioni OpenCode (offline, sola lettura)."""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import tools.session_lookup as lookup  # noqa: E402
from CORE.auto_skill import detect as detect_skill, keywords_for  # noqa: E402


def _mk_db(path: Path) -> None:
    con = sqlite3.connect(path)
    con.execute("""CREATE TABLE session_v2 (
        id TEXT PRIMARY KEY, title TEXT, directory TEXT, agent TEXT,
        model TEXT, time_updated INTEGER)""")
    con.executemany(
        "INSERT INTO session_v2 VALUES (?,?,?,?,?,?)",
        [
            ("ses_iceman_old", "vecchia", "/repo", "general",
             json.dumps({"id": "iceman-free", "providerID": "opencode"}), 10),
            ("ses_iceman_new", "byteswamy", "/repo", "build",
             json.dumps({"id": "iceman-free", "providerID": "opencode"}), 30),
            ("ses_deep_other", "altro repo", "/altro", "build",
             json.dumps({"id": "deepseek-v4.1-flash-free",
                         "providerID": "opencode"}), 50),
            ("ses_deep_here", "analisi", "/repo", "build",
             json.dumps({"id": "deepseek-v4.1-flash-free",
                         "providerID": "opencode"}), 20),
        ],
    )
    con.commit()
    con.close()


def test_skill_parla_con_esiste_e_ha_trigger():
    path = ROOT / ".opencode" / "skill" / "parla-con" / "SKILL.md"
    text = path.read_text(encoding="utf-8")
    assert "tools.opencode.session.prompt" in text
    assert "generalizza" in text.lower()
    assert "tools/session_lookup.py" in text
    assert "parla con" in " ".join(keywords_for("parla-con"))


def test_auto_skill_riconosce_parla_con(tmp_path, monkeypatch):
    # Evita override esterni che cambierebbero il test.
    monkeypatch.setattr("CORE.auto_skill._load_overrides", lambda: {})
    avail = [{"name": "parla-con", "description": "invia task ad altra sessione"}]
    got = [m["name"] for m in detect_skill("parla con Iceman", available=avail)]
    assert "parla-con" in got


def test_lookup_match_modello_e_preferisce_stessa_directory(tmp_path):
    db = tmp_path / "opencode.db"
    _mk_db(db)
    hits = lookup.find_sessions(db, "iceman", directory="/repo")
    assert hits[0]["id"] == "ses_iceman_new"
    assert hits[1]["id"] == "ses_iceman_old"
    hits = lookup.find_sessions(db, "deepseek", directory="/repo")
    assert [h["id"] for h in hits] == ["ses_deep_here", "ses_deep_other"]
    assert lookup.find_sessions(db, "ses_iceman_old", directory="/repo")[0]["id"] == "ses_iceman_old"
    assert lookup.find_sessions(db, "inesistente", directory="/repo") == []
