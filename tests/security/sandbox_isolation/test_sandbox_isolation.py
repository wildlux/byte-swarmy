# -*- coding: utf-8 -*-
"""Sandbox isolation checks (safe)."""
from __future__ import annotations
from pathlib import Path

from CORE import sandbox


def test_sandbox_reports_availability_or_fail_closed():
    # Either available or explicitly unavailable; no silent 'unknown success'
    avail = sandbox.is_available()
    assert isinstance(avail, bool)


def test_sandbox_selftest_runs_in_temp_project(tmp_path):
    proj = tmp_path / "project"
    proj.mkdir()
    (proj / "x.txt").write_text("ok", encoding="utf-8")
    res = sandbox.run_selftest(proj)
    assert isinstance(res, dict)
    assert "ok" in res
    # if unavailable, must be fail-closed
    if not sandbox.is_available():
        assert res["ok"] is False


def test_no_host_home_access_check_present():
    # ensure selftest includes host_home_hidden when run
    # (do not claim PASS unless executed)
    src = Path('CORE/sandbox_selftest.py').read_text(encoding='utf-8')
    assert 'host_home_hidden' in src
