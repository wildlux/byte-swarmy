from CORE.worker_support import _tests_passed, _is_test_tool_result


def test_tests_passed_recognizes_pytest_ok():
    out = "PYTEST REPORT\nexit_code=0\n3 passed in 0.10s"
    assert _tests_passed(out) is True


def test_tests_passed_rejects_failures():
    out = "PYTEST REPORT\nexit_code=1\n1 failed, 2 passed"
    assert _tests_passed(out) is False


def test_is_test_tool_result_accepts_alias():
    assert _is_test_tool_result({"type": "tool_result", "content": "test([]) -> ok"}) is True
    assert _is_test_tool_result({"type": "tool_result", "content": "run_test_suite([]) -> ok"}) is True
    assert _is_test_tool_result({"type": "tool_result", "content": "read_file(['a.py']) -> ok"}) is False
