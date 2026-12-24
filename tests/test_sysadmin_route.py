# -*- coding: utf-8 -*-
"""Router deterministico sysadmin — offline, nessun LLM."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.sysadmin_route import REFS, format_context_block, route


def test_route_sysadmin():
    r = route("Diagnosi servizio systemd e journalctl")
    assert r["sysadmin"] is True
    assert r["skill"] == "sysadmin-linux"
    assert r["refs"] == REFS
    assert "systemd" in r["hits"]
    assert "Usa solo comandi Linux reali" in r["prompt_hint"]


def test_route_non_sysadmin():
    r = route("Crea una funzione Python che somma due numeri")
    assert r["sysadmin"] is False
    assert r["skill"] is None
    assert r["refs"] == []
    assert r["hits"] == []
    assert r["prompt_hint"] == ""


def test_format_context_block_sysadmin_uses_router_fields():
    text = "Controlla journalctl e df -h"
    r = route(text)
    block = format_context_block(text)
    assert "## SYSADMIN (L0/L1) — anti-allucinazione comandi" in block
    assert r["prompt_hint"] in block
    assert f"Skill: {r['skill']}. Refs: {','.join(r['refs'])}" in block


def test_format_context_block_non_sysadmin_empty():
    assert format_context_block("Crea main.py con una classe") == ""
    assert format_context_block("") == ""
