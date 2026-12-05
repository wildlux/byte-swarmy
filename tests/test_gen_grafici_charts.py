"""test_gen_grafici_charts — grafico "miglioramenti" (tools/gen_grafici.py).

Offline, deterministico: copre le sezioni chart (A–G), il build_svg e main.
Nessun LLM, nessuna GUI, nessuna rete.
"""
from __future__ import annotations

import sys
import xml.dom.minidom
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools import gen_grafici as g  # noqa: E402


X0 = 245
X1 = 870


def test_hbar_section_titolo_sottotitolo_valore_e_y():
    svg, y = g.hbar_section(
        [("skill planner", 3, g.C_PURPLE)], X0, X1, 92, "F. Skill",
        "sottotitolo", "unit")
    assert "F. Skill" in svg
    assert "sottotitolo" in svg
    assert "3 unit" in svg
    assert "<rect" in svg
    assert y > 92


def test_step_section_gradini_punti_e_griglia():
    svg, _y = g.step_section(
        [("v0.3.30", 16), ("v0.3.34", g.MECHANISMS)], X0, X1, 92,
        "B. Meccanismi", None, 16)
    assert "B. Meccanismi" in svg
    assert "<path" in svg
    assert svg.count("<circle") == 2
    assert "<line" in svg  # griglia orizzontale
    assert "v0.3.34" in svg


def test_grouped_section_legenda_cycle_75_e_85():
    svg, _y = g.grouped_section(
        [("Refactoring mecc.", 2, 8)], X0, X1, 92, "C. Crescita", None)
    assert "Cycle 75 (v0.3.22)" in svg
    assert "Cycle 85 (v0.3.30)" in svg
    assert "<rect" in svg


def test_ladder_section_stati_livelli():
    items = [
        ("Junior — baseline C72", 1, "done"),
        ("Junior+ — sistema v0.3.34", 2, "current"),
        ("Middle — GOAL", 3, "next"),
        ("Middle Senior — GOAL", 4, "goal"),
    ]
    svg, _y = g.ladder_section(items, X0 + 60, X1, 92, "D. Scala", None)
    assert "★ GOAL" in svg and "4/4" in svg
    assert "◀ siamo qui" in svg
    assert "target 3/4" in svg


def test_radar_section_poligoni_assi_e_punti():
    svg, _y = g.radar_section(
        ["Task GUI", "Mobile", "Gate"], [1, 2, 3], [3, 3, 3],
        470, 297, 130, 92, "E. Radar", None)
    # 4 anelli + poligono goal + poligono oggi
    assert svg.count("<polygon") == 6
    assert svg.count("<circle") == 3
    assert "Task GUI" in svg


def test_helper_counts_leggono_il_repo():
    assert g.latest_cycle() >= 94
    assert g.mechanism_count() >= 37
    assert g.skill_count() > 0
    assert g.auto_skill_count() > 0
    assert g.auto_tool_count() > 0
    assert g.tool_count() > 0
    assert g.label_count() > 0
    assert g.cloud_provider_count() > 0
    assert g.missing_docstring_count() == 0


def test_helper_counts_monkeypatchati_su_tmp_path(tmp_path, monkeypatch):
    skill_dir = tmp_path / "skill"
    for name in ("planner", "refs"):
        d = skill_dir / name
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text("# skill\n", encoding="utf-8")
    monkeypatch.setattr(g, "SKILLS_DIR", skill_dir)
    assert g.skill_count() == 2

    monkeypatch.setattr("CORE.auto_skill.KEYWORDS", {})
    assert g.auto_skill_count() == 0

    monkeypatch.setattr("CORE.tools.TOOL_SIGNATURES", {})
    assert g.tool_count() == 0

    monkeypatch.setattr(g, "ROOT", tmp_path)
    assert g.missing_docstring_count() == 0


def test_build_svg_contiene_tutte_le_sezioni_e_chart():
    svg = g.build_svg()
    for marker in (
        "<svg",
        "A. Audit",
        "B. Meccanismi",
        "C. Crescita",
        "D. Scala",
        "E. Radar",
        "F. Skill",
        "G. Novità",
        "<polygon",
        "<rect",
    ):
        assert marker in svg, f"manca marker atteso: {marker}"


def test_build_svg_well_formed_e_dimensioni():
    svg = g.build_svg()
    xml.dom.minidom.parseString(svg)  # fail-fast: deve essere XML valido
    assert 'height="' in svg


def test_main_scrittura_svg_in_tmp_path(tmp_path, monkeypatch):
    out = tmp_path / "miglioramenti.svg"
    monkeypatch.setattr(g, "OUT", out)
    g.main()
    assert out.exists()
    assert "<svg" in out.read_text(encoding="utf-8")
    xml.dom.minidom.parseString(out.read_text(encoding="utf-8"))
