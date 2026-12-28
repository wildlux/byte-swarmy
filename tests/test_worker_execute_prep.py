from pathlib import Path

from CORE.worker_execute_prep import WorkerExecutePrepMixin


class Dummy(WorkerExecutePrepMixin):
    pass


def test_looks_like_stub_py_true_for_pass(tmp_path: Path):
    p = tmp_path / "a.py"
    p.write_text("def foo():\n    pass\n", encoding="utf-8")
    d = Dummy()
    assert d._looks_like_stub_py(p) is True


def test_looks_like_stub_py_false_for_real_code(tmp_path: Path):
    p = tmp_path / "a.py"
    p.write_text("def foo():\n    return 1\n", encoding="utf-8")
    d = Dummy()
    assert d._looks_like_stub_py(p) is False
