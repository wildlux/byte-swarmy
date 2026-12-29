from tools.sysadmin_route import route, format_context_block


def test_route_detects_sysadmin_task():
    r = route("nginx service failed, check journalctl and systemctl")
    assert r["sysadmin"] is True
    assert r["skill"] == "sysadmin-linux"
    assert "systemd" in r["refs"] or "journalctl" in r["refs"]
    assert r["hits"]


def test_route_ignores_non_sysadmin_task():
    r = route("scrivi una funzione python che somma due numeri")
    assert r["sysadmin"] is False
    assert r["skill"] is None
    assert r["refs"] == []


def test_format_context_block_only_for_sysadmin():
    assert format_context_block("somma due numeri") == ""
    block = format_context_block("disk full df -h and mount issue")
    assert "SYSADMIN" in block
    assert "sysadmin-linux" in block
