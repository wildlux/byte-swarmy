# -*- coding: utf-8 -*-
from CORE.mcp_client import MCPClient, McpServerConfig


def test_discover_tools_rejects_invalid_url(monkeypatch):
    c = MCPClient()
    c.servers['x'] = McpServerConfig(name='x', url='http://127.0.0.1:8080/sse', allow_private=False)
    called = {'n': 0}
    monkeypatch.setattr(c, '_do_list_tools', lambda srv: called.__setitem__('n', called['n']+1) or ['t'])
    assert c.discover_tools('x') == []
    assert called['n'] == 0


def test_update_server_disables_invalid_url():
    c = MCPClient()
    c.servers['x'] = McpServerConfig(name='x', url='https://example.com/sse', allow_private=False, allowed_hosts=['example.com'])
    c.update_server('x', url='http://169.254.169.254/latest')
    assert c.servers['x'].enabled is False
    assert c.servers['x'].last_status == 'error'
