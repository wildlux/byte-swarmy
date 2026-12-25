"""Test Miglioramenti Reality Check SVG — generatore deterministico.
Offline, nessun LLM/GUI/rete. La vecchia scheda Cycle 85 A–G con claim
"0 warning", Middle Senior e radar voti è intenzionalmente sostituita:
richiesta utente = rifare la scheda con informazioni verificabili, brutale
honesty + impacto accattivante. I test verificano il nuovo contratto.
"""
from __future__ import annotations
import sys
import xml.dom.minidom
import xml.etree.ElementTree as ET
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tools import gen_grafici as g  # noqa: E402


def test_build_svg_well_formed_responsive_and_no_external_bitmap():
    svg = g.build_svg()
    xml.dom.minidom.parseString(svg)
    assert svg.startswith('<svg xmlns="http://www.w3.org/2000/svg"')
    assert 'width="1200"' in svg
    assert 'viewBox="0 0 1200 ' in svg
    assert 'role="img"' in svg
    assert 'aria-labelledby="title desc"' in svg
    assert "<image" not in svg
    assert "data:image" not in svg
    assert 'height="' in svg


def test_brutal_honesty_verdict_not_fake_senior():
    svg = g.build_svg()
    assert "Verdetto brutale" in svg
    for marker in (
        "Miglioramenti",
        "D2/D4 verde",
        "3/3",
        "10/11",
        "GUI 3/3x3",
        "C5",
        "S6 sysadmin: 9/10",
        "sys-fix-02",
        "Full suite green",
    ):
        assert marker in svg, marker
    forbidden = [
        "Cycle 70 →",
        "Cycle 75",
        "Cycle 85",
        "A. Audit robustezza Cycle 85",
        "0 warning",
        "tutti corretti",
        "Middle Senior sì",
        "GOAL: almeno middle senior",
        "GOAL 4/4",
        "★ GOAL",
        "888 test + 1055 subtest, 0 warning",
        "D2 0/3",
        "NOT SENIOR",
    ]
    for marker in forbidden:
        assert marker not in svg, marker


def test_radar_section_poligoni_assi_punti():
    svg, _y = g.radar_section(
        ["Task GUI", "Mobile", "Gate"], [1, 2, 3], [3, 3, 3],
        470, 297, 130, 92, "E. Radar", None, senior=[4, 4, 4])
    assert svg.count("<polygon") == 7  # 4 anelli + current + goal + senior
    assert svg.count("<circle") == 3
    assert "Task GUI" in svg
    assert "Junior" in svg
    assert "Middle" in svg
    assert "Senior" in svg


def test_radar_capacita_completo_cms_linguaggi_framework_mobile_django():
    svg = g.build_svg()
    rendered = " ".join(" ".join(ET.fromstring(svg).itertext()).split())

    for marker in (
        "Radar capacità — nucleo (indicativo)",
        "Radar CMS completo",
        "Radar JavaScript web completo",
        "Radar JavaScript desktop",
        "Radar Django completo",
        "Radar mobile / cross-platform completo",
        "Radar linguaggi / piattaforme",
    ):
        assert marker in rendered, marker

    for name in g.CMS_NAMES + g.JS_FRAMEWORKS + g.JS_DESKTOP + g.MOBILE_PLATFORMS + g.LANGUAGES + g.DJANGO_COMPONENTS:
        assert name in rendered, name

    for cms in (
        "WordPress", "Drupal", "Joomla", "TYPO3", "Magento", "PrestaShop",
        "Shopware", "Laravel", "Filament", "Livewire", "Inertia", "Symfony",
        "Slim", "Statamic", "Craft", "October",
    ):
        assert cms in rendered, cms

    for language in (
        "Python", "JavaScript", "TypeScript", "PHP", "SQL", "Kotlin",
        "Swift", "Dart", "HTML", "CSS",
    ):
        assert language in rendered, language

    for platform in (
        "Electron", "Tauri", "NW.js", "React Native", "Flutter", "Capacitor",
        "Ionic", "Tauri Mobile", "PWA", "Android", "iOS",
        "Kotlin + Jetpack Compose", "Swift + SwiftUI",
    ):
        assert platform in rendered, platform

    for django in ("Django", "Django ORM", "Django Admin", "DRF", "Django Forms", "Django Templates"):
        assert django in rendered, django

    assert "checklist" in rendered
    assert "no runtime" in rendered
    assert "no scaffold runtime" in rendered
    assert "no promotion" in rendered


def test_measured_evidence_scope_and_history():
    svg = g.build_svg()
    for marker in (
        "Evidenza misurata",
        "D2/D4 consecutive (current)",
        "Sysadmin live (S6)",
        "Sysadmin D2-sys (3 run)",
        "C5 planner ON (harness)",
        "Full suite passed (2026-12-25)",
        "203337Z_6a7eba9",
        "1749 passed",
        "3 skipped",
        "1 xfailed",
        "1080 subtests",
        "S0 single live run (storico)",
        "S1 subset live (storico)",
        "documentati",
    ):
        assert marker in svg, marker
    assert "Full suite green" in svg
    rendered = " ".join(" ".join(ET.fromstring(svg).itertext()).split())
    assert "1749 passed" in rendered
    assert "1550 passed" not in svg


def test_real_improvements_and_known_gaps():
    svg = g.build_svg()
    rendered = " ".join(" ".join(ET.fromstring(svg).itertext()).split())
    proven = "\n".join(g.PROVEN)
    assert "D4 verde" in proven
    assert "C5" in proven
    assert "S6 sysadmin" in proven
    assert "Thermal evidence JSON" in proven
    assert "1749 passed" in proven
    assert "Guardrail verificati" in proven
    for marker in (
        "sys-fix-02",
        "Valori radar per-casistica",
        "Coverage verticale",
    ):
        assert marker in svg or marker in rendered, marker


def test_known_failures_and_roadmap_explicit():
    svg = g.build_svg()
    for marker in (
        "Residuo — limiti dichiarati",
        "Sysadmin live: 9/10 (post-B)",
        "sys-fix-02",
        "Roadmap ordinata",
        "3 consecutive valid runs",
        "same profile",
        "≥6/11",
        "evals/cases.json",
    ):
        assert marker in svg, marker
    assert "Fixed in S1 — storico" in svg
    assert "S1 subset — evidenza live (storico, non D2)" in svg


def test_repo_derived_counts_and_mechanisms_honest():
    svg = g.build_svg()
    mechanisms = g.mechanism_count()
    skills = g.skill_count()
    tools = g.tool_count()
    missing_docstrings = g.missing_docstring_count()
    assert mechanisms >= 37
    assert skills > 0
    assert tools > 0
    assert missing_docstrings == 0
    assert '<text x="' in svg
    assert f'>{mechanisms}</text>' in svg
    assert f'>{skills}</text>' in svg
    assert f'>{tools}</text>' in svg
    assert f'>{missing_docstrings}</text>' in svg
    assert g.MECHANISMS >= 37


def test_other_repo_counters_available():
    assert g.latest_cycle() >= 94
    assert g.auto_skill_count() >= 0
    assert g.auto_tool_count() >= 0
    assert g.label_count() > 0
    assert g.cloud_provider_count() > 0
    assert g.CURRENT_HEAD
    assert g.CURRENT_VERIFIED_DATE == "2026-12-25"


def test_radar_evidence_and_sysadmin_vertical():
    svg = g.build_svg()
    rendered = " ".join(" ".join(ET.fromstring(svg).itertext()).split())
    for marker in (
        "Evidenze radar per casistica",
        "Radar verticale sysadmin (L0/L1/L2)",
        "Diagnosi L0",
        "Fix L1 + verifica",
        "Guardrail L2",
        "Preflight/dry-run",
        "Audit log comandi",
        "Evidence pack",
        "Escalation modello",
    ):
        assert marker in rendered, marker
    assert len(g.CORE_RADAR_AXES) == len(g.CORE_RADAR_CURRENT)
    assert len(g.CORE_RADAR_AXES) == len(g.CORE_RADAR_GOAL)
    assert len(g.SYSADMIN_RADAR_AXES) == len(g.SYSADMIN_RADAR_CURRENT)
    assert len(g.SYSADMIN_RADAR_AXES) == len(g.SYSADMIN_RADAR_GOAL)
    assert all(0 <= v <= 4 for v in g.CORE_RADAR_CURRENT)
    assert all(0 <= v <= 4 for v in g.SYSADMIN_RADAR_CURRENT)
    evidence = " ".join(g.RADAR_EVIDENCE)
    for topic in ("GUI", "API", "Refactor", "Planner", "Sysadmin",
                  "Mobile", "Web/JS", "CMS", "Django", "Linguaggi"):
        assert topic in evidence, topic
    assert any("Pianificazione (C5)" == a for a in g.CORE_RADAR_AXES)


def test_deterministic_regeneration():
    assert g.build_svg() == g.build_svg()


def test_main_writes_valid_svg(tmp_path, monkeypatch):
    out = tmp_path / "miglioramenti.svg"
    monkeypatch.setattr(g, "OUT", out)
    g.main()
    assert out.exists()
    content = out.read_text(encoding="utf-8")
    assert "<svg" in content
    xml.dom.minidom.parseString(content)
