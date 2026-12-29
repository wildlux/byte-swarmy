from CORE.skill_executor import _missing_markers


def test_missing_markers_literal_and_variable():
    stdout = "SUM=3\nTENTATIVO=2\n"
    missing = _missing_markers([("SUM", "3"), ("TENTATIVO", "n"), ("X", "1")], stdout)
    assert missing == ["X=1"]
