"""test_semantic_check.py — controlli semantici deterministici (no LLM)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import tools.semantic_check as sc  # noqa: E402

TASK = ("Crea in main.py una funzione restart_and_check(service) che ritorna "
        "una stringa con comandi: systemctl daemon-reload, systemctl restart "
        "<service>, systemctl status <service> --no-pager.")


def _check(tmp_path, source, markers=("daemon-reload",)):
    path = tmp_path / "main.py"
    path.write_text(source, encoding="utf-8")
    return sc.check_file(path, TASK, list(markers))


def test_fstring_valida_ok(tmp_path):
    res = _check(tmp_path, (
        "def restart_and_check(service):\n"
        "    return f'systemctl daemon-reload\\nsystemctl restart {service}\\n"
        "systemctl status {service} --no-pager'\n"))
    assert res["ok"], res["issues"]


def test_format_valido_ok(tmp_path):
    res = _check(tmp_path, (
        "def restart_and_check(service):\n"
        "    return ('systemctl daemon-reload\\n'\n"
        "            'systemctl restart {service}\\n'\n"
        "            'systemctl status {service} --no-pager').format(service=service)\n"))
    assert res["ok"], res["issues"]


def test_parametro_non_interpolato_fail(tmp_path):
    res = _check(tmp_path, (
        "def restart_and_check(service):\n"
        "    return 'systemctl daemon-reload\\nsystemctl restart {service}\\n"
        "systemctl status {service} --no-pager'\n"))
    assert not res["ok"]
    assert any("missing interpolation" in i for i in res["issues"])


def test_r20_pass_e_comando_quotato_fail(tmp_path):
    res = _check(tmp_path, (
        "def restart_and_check(service):\n"
        "    pass\n"
        "    return f'\"systemctl daemon-reload\"\\nsystemctl restart {service}\\n"
        "systemctl status {service} --no-pager'\n"))
    assert not res["ok"]
    assert any("pass" in i for i in res["issues"])
    assert any("fully quoted command line" in i for i in res["issues"])


def test_nome_funzione_sbagliato_fail(tmp_path):
    res = _check(tmp_path, (
        "def main(service):\n"
        "    return f'systemctl daemon-reload\\nsystemctl restart {service}'\n"))
    assert not res["ok"]
    assert any("missing function restart_and_check" in i for i in res["issues"])


def test_print_senza_return_fail(tmp_path):
    res = _check(tmp_path, (
        "def restart_and_check(service):\n"
        "    print('systemctl daemon-reload')\n"))
    assert not res["ok"]
    assert any("no return value" in i for i in res["issues"])


def test_return_none_stub_fail(tmp_path):
    res = _check(tmp_path, (
        "def restart_and_check(service):\n"
        "    return None\n"))
    assert not res["ok"]
    assert any("return None" in i for i in res["issues"])


def test_marker_mancante_fail(tmp_path):
    res = _check(tmp_path, (
        "def restart_and_check(service):\n"
        "    return f'systemctl restart {service}'\n"))
    assert not res["ok"]
    assert any("missing marker" in i for i in res["issues"])


def test_file_vuoto_fail(tmp_path):
    res = _check(tmp_path, "")
    assert not res["ok"]
    assert any("missing or empty" in i for i in res["issues"])
