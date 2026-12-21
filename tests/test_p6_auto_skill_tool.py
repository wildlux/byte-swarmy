import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from CORE.auto_skill import detect as detect_skill, keywords_for
from CORE.auto_tool import detect_names as detect_tool_names


def _skills():
    # minimal available entries
    names = [
        "opencode", "sysadmin-linux", "update-baseline", "code-review",
        "browser", "report", "add-model", "eval-slice", "gui-smoke", "hf-cli",
        "json-guard", "pinokio", "rag-docs", "skill-compressor", "circuit-lab",
        "linux-essentials", "git-expert",
    ]
    return [{"name": n, "description": n} for n in names]


def test_p6_skill_queries_select_expected_skill():
    avail = _skills()
    cases = {
        "configura opencode": "opencode",
        "permessi linux systemd": "sysadmin-linux",
        "aggiorna baseline eval": "update-baseline",
        "code review commit": "code-review",
    }
    for query, expected in cases.items():
        got = [m["name"] for m in detect_skill(query, available=avail)]
        assert expected in got, (query, got)


def test_p6_browser_report_case_insensitive_canonical():
    avail = [{"name": "browser", "description": ""}, {"name": "report", "description": ""}]
    assert "browser" in [m["name"] for m in detect_skill("apri browser e screenshot", available=avail)]
    assert "report" in [m["name"] for m in detect_skill("crea report bug issue", available=avail)]
    # canonical lookup accepts different case
    kws = keywords_for("Browser", "")
    assert any("browser" in k.lower() for k in kws)


def test_p6_run_macro_keyword_detected():
    names = detect_tool_names("esegui macro di sequenza comandi", available=["run_macro", "read_file"])
    assert "run_macro" in names
