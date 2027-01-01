# -*- coding: utf-8 -*-
from CORE.mcp_client import MCPClient


def test_valid_public_https_requires_allowlist():
    assert MCPClient._valid_url("https://example.com/mcp") is False
    assert MCPClient._valid_url("https://example.com/mcp", allow_hosts={"example.com"}) is True


def test_reject_public_http_by_default():
    assert MCPClient._valid_url("http://example.com/mcp") is False


def test_reject_file_scheme():
    assert MCPClient._valid_url("file:///etc/passwd") is False


def test_reject_localhost():
    assert MCPClient._valid_url("http://localhost:8080/sse") is False


def test_reject_loopback_ip():
    assert MCPClient._valid_url("http://127.0.0.1:9000/sse") is False


def test_reject_metadata_ip():
    assert MCPClient._valid_url("http://169.254.169.254/latest/meta-data") is False


def test_reject_private_ip():
    assert MCPClient._valid_url("http://192.168.1.10:8080/sse") is False
