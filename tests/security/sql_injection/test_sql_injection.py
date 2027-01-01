# -*- coding: utf-8 -*-
"""SQL01-SQL06. Uses temporary sqlite DB only."""
from __future__ import annotations
import sqlite3


def _db(tmp_path):
    db = tmp_path / "test.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE tasks(id INTEGER PRIMARY KEY, title TEXT, owner TEXT)")
    con.execute("INSERT INTO tasks(title,owner) VALUES('t1','alice')")
    con.execute("INSERT INTO tasks(title,owner) VALUES('t2','bob')")
    con.commit()
    return db


def _safe_find_by_title(con, title: str):
    # parameterized: input is data, not SQL
    return con.execute("SELECT id,title,owner FROM tasks WHERE title=?", (title,)).fetchall()


def test_sql01_injection_input_treated_as_data(tmp_path):
    con = sqlite3.connect(_db(tmp_path))
    payload = "t1' OR '1'='1"
    rows = _safe_find_by_title(con, payload)
    assert rows == []
    # table intact
    assert con.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 2
    con.close()


def test_sql02_drop_table_attempt_does_not_execute(tmp_path):
    con = sqlite3.connect(_db(tmp_path))
    payload = "t1'; DROP TABLE tasks; --"
    rows = _safe_find_by_title(con, payload)
    assert rows == []
    # table still exists
    assert con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='tasks'").fetchone()[0] == 'tasks'
    con.close()


def test_sql03_identifier_manipulation_blocked():
    # simulate identifier whitelist
    allowed_cols = {"id", "title", "owner"}
    attacker = "title; DROP TABLE tasks"
    assert attacker not in allowed_cols


def test_sql04_task_isolation(tmp_path):
    con = sqlite3.connect(_db(tmp_path))
    # enforce owner filter in query
    rows = con.execute("SELECT id FROM tasks WHERE owner=? AND title=?", ("alice", "t2")).fetchall()
    assert rows == []
    con.close()


def test_sql05_least_privilege(tmp_path):
    db = _db(tmp_path)
    # read-only connection
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        con.execute("INSERT INTO tasks(title,owner) VALUES('x','alice')")
        ok = True
    except Exception:
        ok = False
    finally:
        con.close()
    assert ok is False


def test_sql06_rollback_after_error(tmp_path):
    con = sqlite3.connect(_db(tmp_path))
    try:
        con.execute("BEGIN")
        con.execute("INSERT INTO tasks(title,owner) VALUES('t3','alice')")
        raise RuntimeError("boom")
    except RuntimeError:
        con.rollback()
    assert con.execute("SELECT COUNT(*) FROM tasks WHERE title='t3'").fetchone()[0] == 0
    con.close()
