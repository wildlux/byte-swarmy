# -*- coding: utf-8 -*-
"""Regressione sicurezza: web_fetch deve bloccare SSRF.

web_fetch/web_ingest accettavano URL verso host privati/loopback/link-local
(127.0.0.1, 169.254.169.254, 10.x, .internal) e seguivano i redirect senza
ri-validarli: un worker con web_fetch_enabled=true poteva sondare servizi
interni (Ollama stesso, metadata cloud) leggendone la risposta.
Questi test verificano solo il blocking (nessuna rete richiesta).
"""
from __future__ import annotations

import logging
import sys
import urllib.error
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.tools import ToolSet  # noqa: E402

logger = logging.getLogger("test-web-ssrf")
logger.addHandler(logging.NullHandler())


def _make_tools(tmp_path: Path) -> ToolSet:
    project = tmp_path / "project"
    state = tmp_path / "state"
    project.mkdir()
    state.mkdir()
    cfg = {
        "paths": {"project_root": str(project), "state_dir": str(state)},
        "routing": {"max_file_size_readable": 50_000, "timeout_bash": 2},
        "security": {
            "enabled": True,
            "web_fetch_enabled": True,
            "max_output_chars": 1000,
            "max_file_size_write": 10_000,
            "max_file_size_bytes": 1_000_000,
            "max_memory_mb": 256,
        },
    }
    tools = ToolSet(cfg, logger)
    tools.set_worker("test-worker")
    return tools


BLOCKED_HOSTS = [
    "127.0.0.1", "0.0.0.0", "::1",
    "10.0.0.1", "192.168.1.1", "172.16.0.1", "169.254.169.254",
    "localhost", "ollama.internal", "metadata.google.internal", "api.local",
]


@pytest.mark.parametrize("host", BLOCKED_HOSTS)
def test_ssrf_host_ok_blocca_host_privati(host):
    from CORE.tool_web import ToolWebMixin
    ok, why = ToolWebMixin._ssrf_host_ok(host)
    assert not ok, f"host {host} deve essere bloccato: {why}"


@pytest.mark.parametrize("host", BLOCKED_HOSTS)
def test_web_fetch_rifiuta_url_ssrf(tmp_path, host):
    tools = _make_tools(tmp_path)
    out = tools.web_fetch(f"http://{host}/api/tags")
    assert out.startswith("ERROR: web_fetch blocked"), out


def test_redirect_validator_blocca_newurl_privata():
    """Il redirect handler deve rifiutare target verso host privati."""
    from CORE.tool_web import _SSRFRedirectValidator
    handler = _SSRFRedirectValidator()
    with pytest.raises(urllib.error.URLError):
        handler.redirect_request(
            None, None, 302, "Found", None, "http://127.0.0.1/x")
    with pytest.raises(urllib.error.URLError):
        handler.redirect_request(
            None, None, 302, "Found", None, "http://169.254.169.254/latest/meta-data/")


def test_web_fetch_solo_http_https(tmp_path):
    tools = _make_tools(tmp_path)
    assert tools.web_fetch("ftp://example.com/x").startswith("ERROR")
    assert tools.web_fetch("file:///etc/passwd").startswith("ERROR")


def test_web_fetch_disabilitato_di_default(tmp_path):
    tools = _make_tools(tmp_path)
    tools.cfg["security"]["web_fetch_enabled"] = False
    out = tools.web_fetch("https://example.com/")
    assert "disabled" in out
