"""test_gen_grafici_data — Reality Check data-driven + no stale claims."""
from __future__ import annotations
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tools import gen_grafici as g  # noqa: E402


def test_ciclo_meccanismi_skill_tool_derivano_dai_doc_e_repo():
    assert g.latest_cycle() >= 94
    assert g.mechanism_count() >= 37
    assert g.skill_count() > 0
    assert g.tool_count() > 0
    assert g.missing_docstring_count() == 0


def test_svg_contiene_i_valori_derivati():
    svg = g.build_svg()
    assert f">{g.mechanism_count()}</text>" in svg
    assert f">{g.skill_count()}</text>" in svg
    assert f">{g.tool_count()}</text>" in svg
    assert f">{g.missing_docstring_count()}</text>" in svg
    assert f"Cycle {g.latest_cycle()} historical" in svg
    assert "meccanismi documentati" in svg


def test_rigenerazione_deterministica():
    assert g.build_svg() == g.build_svg()


def test_no_false_senior_or_old_claims_in_generated_chart():
    svg = g.build_svg()
    assert "D2/D4 verde" in svg
    assert "sys-fix-02" in svg
    assert "Eval matematica verticale non esiste" in svg
    assert "0 warning" not in svg
    assert "Cycle 75" not in svg
    assert "Cycle 85" not in svg
    assert "Middle Senior sì" not in svg
    assert "D2 0/3" not in svg
    assert "NOT SENIOR" not in svg
    assert "Minimo prossimo: clarification + responsive Plancia" not in svg
    assert "1522 passed" not in svg
    assert "1522/0/0" not in svg
    assert "1550 passed" not in svg
