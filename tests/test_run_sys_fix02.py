"""test_run_sys_fix02.py — verdetto semantico del runner R1 (offline, no LLM)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import tools.run_sys_fix02 as r1  # noqa: E402

GOOD = (
    "def restart_and_check(service):\n"
    "    return f'systemctl daemon-reload\\nsystemctl restart {service}\\n"
    "systemctl status {service} --no-pager'\n")
R20 = (
    "def restart_and_check(service):\n"
    "    pass\n"
    "    return f'\"systemctl daemon-reload\"\\nsystemctl restart {service}\\n"
    "systemctl status {service} --no-pager'\n")


def test_build_verdict_pass_solo_con_tutti_i_check():
    res = r1.build_verdict(GOOD, r1.MARKER, {"ok": True})
    assert res["pass"] is True
    assert res["marker_found"] is True
    assert res["semantic"]["ok"] is True


def test_build_verdict_r20_fail_per_semantica():
    res = r1.build_verdict(R20, r1.MARKER, {"ok": True})
    assert res["pass"] is False
    issues = res["semantic"]["issues"]
    assert any("pass" in i for i in issues)
    assert any("fully quoted" in i for i in issues)


def test_build_verdict_marker_mancante_fail():
    res = r1.build_verdict(GOOD.replace("daemon-reload", "restart"), r1.MARKER,
                           {"ok": True})
    assert res["pass"] is False
    assert res["marker_found"] is False


def test_build_verdict_runtime_fail():
    res = r1.build_verdict(GOOD, r1.MARKER, {"ok": False, "error": "boom"})
    assert res["pass"] is False


def test_runtime_check_funzione_valida(tmp_path):
    p = tmp_path / "main.py"
    p.write_text(GOOD, encoding="utf-8")
    res = r1.runtime_check(p)
    assert res["ok"] is True
    assert res["checks"]["has_restart"] is True
    assert res["checks"]["has_status"] is True
    assert res["checks"]["no_quoted_line"] is True


def test_runtime_check_interpolazione_literal_fail(tmp_path):
    p = tmp_path / "main.py"
    p.write_text(
        "def restart_and_check(service):\n"
        "    return 'systemctl daemon-reload\\nsystemctl restart {service}'\n",
        encoding="utf-8")
    res = r1.runtime_check(p)
    assert res["ok"] is False
    assert res["checks"]["has_restart"] is False


def test_runtime_check_eccezione_fail(tmp_path):
    p = tmp_path / "main.py"
    p.write_text(
        "def restart_and_check(service):\n"
        "    raise RuntimeError('nope')\n", encoding="utf-8")
    res = r1.runtime_check(p)
    assert res["ok"] is False
    assert "RuntimeError" in res["error"]


def test_runtime_check_file_assente(tmp_path):
    res = r1.runtime_check(tmp_path / "missing.py")
    assert res["ok"] is False
    assert res["error"] == "main.py missing"
