from CORE.worker_guards import task_file_hint, task_write_action, source_excerpt


def test_task_file_hint_default():
    assert task_file_hint({}) == "main.py"
    assert task_file_hint({"title": "fix utils.py"}) == "utils.py"


def test_task_write_action_patch_for_refactor():
    assert task_write_action({"title": "refactor main.py"}) == "patch_code"
    assert task_write_action({"title": "create hello.py"}) == "write_file"


def test_source_excerpt_strips_line_numbers():
    out = "1\tdef f():\n2\t    return 1"
    assert source_excerpt(out) == "def f():\n    return 1"
