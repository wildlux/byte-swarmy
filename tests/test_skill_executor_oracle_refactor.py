from CORE.skill_executor import _missing_oracle_check


def test_missing_oracle_check():
    assert _missing_oracle_check(["hello", "world"], "hello there") == "world"
    assert _missing_oracle_check(["hello"], "hello there") is None
