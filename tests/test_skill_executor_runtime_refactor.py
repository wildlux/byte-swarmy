from CORE.skill_executor import _clean_ansi


def test_clean_ansi_removes_escape_codes():
    s = "\x1b[31mTraceback\x1b[0m: boom"
    assert _clean_ansi(s) == "Traceback: boom"
