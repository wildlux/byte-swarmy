# -*- coding: utf-8 -*-
from CORE.mcp_client import MCPClient, McpServerConfig


def test_auth_headers_from_env(monkeypatch):
    monkeypatch.setenv("MCP_TOKEN", "secret123")
    c = MCPClient.__new__(MCPClient)
    srv = McpServerConfig(name="x", url="https://example.com/sse", auth_token_env="MCP_TOKEN")
    h = MCPClient._auth_headers(c, srv)
    assert h == {"Authorization": "Bearer secret123"}


def test_auth_headers_empty_when_missing_env(monkeypatch):
    monkeypatch.delenv("MCP_TOKEN", raising=False)
    c = MCPClient.__new__(MCPClient)
    srv = McpServerConfig(name="x", url="https://example.com/sse", auth_token_env="MCP_TOKEN")
    assert MCPClient._auth_headers(c, srv) == {}
