# -*- coding: utf-8 -*-
from CORE.mcp_client import MCPClient


def test_normalize_mcp_task_accepts_valid_dict():
    t = MCPClient.normalize_task("srv", {"title": "Do thing", "description": "details"})
    assert t["title"] == "Do thing"
    assert t["description"] == "details"
    assert t["source"] == "mcp:srv"
    assert t["status"] == "awaiting_human_approval"


def test_normalize_mcp_task_rejects_non_dict():
    assert MCPClient.normalize_task("srv", "hello") is None


def test_normalize_mcp_task_rejects_missing_title():
    assert MCPClient.normalize_task("srv", {"description": "x"}) is None


def test_normalize_mcp_task_caps_size_and_strips_fields():
    big = "x" * 20000
    t = MCPClient.normalize_task("srv", {"title": "t", "description": big, "status": "done", "id": "hack"})
    assert t is not None
    assert len(t["description"]) <= 4000
    assert t["status"] == "awaiting_human_approval"
    assert "id" not in t
