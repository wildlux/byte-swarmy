from CORE.escalation_router import decide_route


def test_direct_when_known_procedure():
    r = decide_route("fai backup", known_procedure=True)
    assert r["route"] == "direct"
    assert "known_procedure_or_tool_hint" in r["evidence"]


def test_direct_when_tool_hint():
    r = decide_route("esegui list_files", has_tool_hint=True)
    assert r["route"] == "direct"


def test_llm_small_for_ambiguous():
    r = decide_route("non chiaro cosa vuoi fare")
    assert r["route"] == "llm_small"
    assert any(e.startswith("ambiguous:") for e in r["evidence"])


def test_llm_large_for_hard_task():
    r = decide_route("refactor architettura multi-file con race condition")
    assert r["route"] == "llm_large"
    assert any(e.startswith("hard:") for e in r["evidence"])


def test_hard_overrides_direct_hint_when_not_known():
    r = decide_route("fai refactor con list_files", has_tool_hint=False)
    assert r["route"] == "llm_large"

def test_known_procedure_registry_direct():
    r = decide_route("git status")
    assert r["route"] == "direct"
    assert any(e.startswith("known_procedure:") for e in r["evidence"])
def test_known_procedure_registry_git_log():
    r = decide_route("git log")
    assert r["route"] == "direct"
    assert any("git log" in e for e in r["evidence"])

def test_known_procedure_registry_date():
    r = decide_route("date")
    assert r["route"] == "direct"
    assert any("known_procedure:date" in e for e in r["evidence"])

def test_known_procedure_registry_hostname():
    r = decide_route("hostname")
    assert r["route"] == "direct"
    assert any("known_procedure:hostname" in e for e in r["evidence"])
