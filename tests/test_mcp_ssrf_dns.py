# -*- coding: utf-8 -*-
import socket
from CORE.mcp_client import MCPClient


def test_reject_hostname_resolving_to_private(monkeypatch):
    def fake_getaddrinfo(host, *a, **k):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('127.0.0.1', 0))]
    monkeypatch.setattr(socket, 'getaddrinfo', fake_getaddrinfo)
    # allowlist esplicita: deve fallire comunque per DNS->IP privato
    assert MCPClient._valid_url('https://evil.example.com/sse', allow_hosts={'evil.example.com'}) is False


def test_allow_private_when_explicit():
    assert MCPClient._valid_url('http://127.0.0.1:8080/sse', allow_private=True) is True


def test_allowlist_blocks_nonlisted_host():
    assert MCPClient._valid_url('https://example.com/sse', allow_hosts={'api.safe.test'}) is False


def test_allowlist_allows_listed_host(monkeypatch):
    def fake_getaddrinfo(host, *a, **k):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))]
    monkeypatch.setattr(socket, 'getaddrinfo', fake_getaddrinfo)
    assert MCPClient._valid_url('https://api.safe.test/sse', allow_hosts={'api.safe.test'}) is True
