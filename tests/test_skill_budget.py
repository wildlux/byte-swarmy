# -*- coding: utf-8 -*-
"""Gate del budget delle skill operative (SKILLS/*.md).

Il Worker inietta il corpo della skill (frontmatter escluso) nel prompt:
sopra `MAX_SKILL_BODY_CHARS` il template viene tagliato a metà. Questo test
blocca il repo se una skill supera il cap e verifica che il tool di audit
`tools/skill_budget.py` sia coerente. Zero LLM, zero rete.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import tools.skill_budget as sb  # noqa: E402


def test_budget_righe_coerenti():
    rows = sb.budget_rows()
    assert rows, "nessuna skill caricata"
    cap = sb.skills_module.MAX_SKILL_BODY_CHARS
    for row in rows:
        assert row["cap"] == cap
        assert row["truncated"] == (row["chars"] > cap)
        assert row["over"] == max(0, row["chars"] - cap)
    assert rows == sorted(rows, key=lambda r: (-r["chars"], r["id"]))


def test_skill_repo_entro_il_cap():
    over = [r for r in sb.budget_rows() if r["truncated"]]
    assert not over, "\n".join(
        f"{r['id']}: {r['chars']} > {r['cap']}" for r in over)


def test_check_fallisce_con_skill_oltre_cap(monkeypatch):
    monkeypatch.setattr(sb, "budget_rows", lambda: [{
        "id": "fake", "file": "fake.md", "chars": 1600, "cap": 1500,
        "over": 100, "truncated": True}])
    assert sb.main(["--check", "--json"]) == 1


def test_check_verde_con_skill_entro_cap(monkeypatch):
    monkeypatch.setattr(sb, "budget_rows", lambda: [{
        "id": "fake", "file": "fake.md", "chars": 900, "cap": 1500,
        "over": 0, "truncated": False}])
    assert sb.main(["--check", "--json"]) == 0
