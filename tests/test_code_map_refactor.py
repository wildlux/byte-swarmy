from pathlib import Path

from CORE.code_map import rebuild, relevant_symbols, dependency_order, render_map_section


def _write(p: Path, text: str):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def test_relevant_symbols_and_order(tmp_path: Path):
    proj = tmp_path / "proj"
    _write(proj / "a.py", "def foo():\n    return 1\n")
    _write(proj / "b.py", "from a import foo\n\ndef bar():\n    return foo()\n")
    rebuild(proj, force=True)

    syms = relevant_symbols(proj, "b.py")
    names = {s.get("name") for s in syms}
    assert "bar" in names
    assert "foo" in names

    order = dependency_order(proj)
    assert "a.py" in order and "b.py" in order

    section = render_map_section(proj, "b.py")
    assert isinstance(section, str)
    assert "bar" in section or "b.py" in section

def test_rebuild_uses_cache(tmp_path: Path):
    proj = tmp_path / "proj2"
    _write(proj / "a.py", "def foo():\n    return 1\n")
    r1 = rebuild(proj, force=True)
    r2 = rebuild(proj, force=False)
    assert r1["files"] == r2["files"] == 1
