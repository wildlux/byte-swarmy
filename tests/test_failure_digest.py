import sqlite3
from pathlib import Path

from tools.failure_digest import digest_rows, render_md


def test_digest_counts_patterns():
    rows = [
        ("t1", "tool_result", "ERROR: identificatori non risolti: foo"),
        ("t2", "warn", "CIRCUIT BREAKER: read_file bloccato"),
        ("t3", "fallback_done", "file written but no explicit done"),
        ("t4", "thought", "writing test_report now"),
    ]
    d = digest_rows(rows)
    assert d["total_events"] == 4
    assert d["pattern_counts"]["unresolved_identifier"] == 1
    assert d["pattern_counts"]["circuit_breaker"] == 1
    assert d["pattern_counts"]["fallback_done"] == 1
    assert d["pattern_counts"]["test_report_loop"] == 1
    md = render_md(d, agent_id="x")
    assert "Failure digest" in md
