# -*- coding: utf-8 -*-
"""Gate del budget delle skill operative (SKILLS/ e .opencode/skill).

Il Worker inietta il corpo della skill (frontmatter escluso) nel prompt:
sopra il cap il template viene tagliato. Questo test blocca il repo se una
skill supera il cap reale e verifica che il tool di audit
`tools/skill_budget.py` copra entrambi i root. Zero LLM, zero rete.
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
    worker_cap = sb.skills_module.MAX_SKILL_BODY_CHARS
    opencode_cap = sb.chat_context.MAX_SKILL_CHARS
    seen_roots = set()
    for row in rows:
        seen_roots.add(row["root"])
        expected_cap = worker_cap if row["root"] == "worker" else opencode_cap
        assert row["cap"] == expected_cap
        assert row["truncated"] == (row["chars"] > row["cap"])
        assert row["over"] == max(0, row["chars"] - row["cap"])
        assert row["chars"] >= 0
        assert row["id"]
        assert row["file"]
    assert seen_roots == {"worker", "opencode"}
    # ordinamento stabile per ciascun gruppo
    worker = [r for r in rows if r["root"] == "worker"]
    opencode = [r for r in rows if r["root"] == "opencode"]
    assert worker == sorted(worker, key=lambda r: (-r["chars"], r["id"]))
    assert opencode == sorted(opencode, key=lambda r: (-r["chars"], r["id"]))


def test_worker_skills_entro_il_cap():
    over = [r for r in sb.worker_rows() if r["truncated"]]
    assert not over, "\n".join(
        f"{r['id']}: {r['chars']} > {r['cap']}" for r in over)


def test_opencode_rows_usano_cap_reale():
    rows = sb.opencode_rows()
    assert rows, "nessuna skill opencode caricata"
    cap = sb.chat_context.MAX_SKILL_CHARS
    assert cap == 2500
    for row in rows:
        assert row["root"] == "opencode"
        assert row["cap"] == cap
        # il body misurato deve corrispondere al frontmatter-stripped reale
        p = ROOT / row["file"]
        text = p.read_text(encoding="utf-8")
        _meta, body = sb.chat_context._parse_frontmatter(text)
        assert row["chars"] == len(body.strip())


def test_opencode_overflow_rilevato():
    # Il repo ha skill opencode sopra il cap reale (2500): l'audit deve
    # rilevarle (nessun troncamento silenzioso non rilevato).
    over = [r for r in sb.opencode_rows() if r["truncated"]]
    assert over, "atteso almeno un overflow opencode rilevato"
    assert {r["id"] for r in over} == {
        "debt-ledger", "project-radiography", "research-report"}
    for r in over:
        assert r["chars"] > r["cap"] == 2500
        assert r["over"] == r["chars"] - 2500


def test_check_fallisce_con_skill_oltre_cap(monkeypatch):
    monkeypatch.setattr(sb, "worker_rows", lambda: [{
        "id": "fake", "file": "fake.md", "root": "worker",
        "chars": 1600, "cap": 1500, "over": 100, "truncated": True}])
    monkeypatch.setattr(sb, "opencode_rows", lambda: [])
    assert sb.main(["--check", "--json"]) == 1


def test_check_verde_con_skill_entro_cap(monkeypatch):
    monkeypatch.setattr(sb, "worker_rows", lambda: [{
        "id": "fake", "file": "fake.md", "root": "worker",
        "chars": 900, "cap": 1500, "over": 0, "truncated": False}])
    monkeypatch.setattr(sb, "opencode_rows", lambda: [])
    assert sb.main(["--check", "--json"]) == 0


def test_check_rileva_overflow_opencode(monkeypatch):
    monkeypatch.setattr(sb, "worker_rows", lambda: [{
        "id": "ok", "file": "ok.md", "root": "worker",
        "chars": 100, "cap": 1500, "over": 0, "truncated": False}])
    monkeypatch.setattr(sb, "opencode_rows", lambda: [{
        "id": "big", "file": ".opencode/skill/big/SKILL.md", "root": "opencode",
        "chars": 2600, "cap": 2500, "over": 100, "truncated": True}])
    assert sb.main(["--check"]) == 1
