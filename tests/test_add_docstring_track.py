from CORE.tools import ToolSet
import logging

def test_add_docstring_tracks_touched(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    (project / "utils").mkdir()
    (project / "utils" / "greet.py").write_text("def greet(name):\n    return f'Hi {name}'\n", encoding="utf-8")
    cfg = {
        "paths": {"project_root": str(project), "state_dir": str(tmp_path/"state")},
        "routing": {"max_file_size_readable": 50000, "timeout_bash": 5},
        "security": {"enabled": True, "max_output_chars": 5000, "max_file_size_write": 200000, "max_file_size_bytes": 2000000, "max_memory_mb": 256},
    }
    tools = ToolSet(cfg, logging.getLogger("t"))
    res = tools.add_docstring("utils/greet.py", "greet", "Saluta per nome.")
    assert res.startswith("OK")
    assert "utils/greet.py" in tools.touched_python
    text = (project / "utils" / "greet.py").read_text()
    assert "Saluta per nome." in text


def test_add_docstring_rifiuta_codice_al_posto_della_docstring(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    (project / "utils").mkdir()
    src = "def greet(name):\n    return f'Hi {name}'\n"
    (project / "utils" / "greet.py").write_text(src, encoding="utf-8")
    cfg = {
        "paths": {"project_root": str(project), "state_dir": str(tmp_path/"state")},
        "routing": {"max_file_size_readable": 50000, "timeout_bash": 5},
        "security": {"enabled": True, "max_output_chars": 5000, "max_file_size_write": 200000, "max_file_size_bytes": 2000000, "max_memory_mb": 256},
    }
    tools = ToolSet(cfg, logging.getLogger("t"))
    bad = "def greet(name):\n    '''Saluta.'''\n    return f'Hi {name}'"
    res = tools.add_docstring("utils/greet.py", "greet", bad)
    assert res.startswith("ERROR")
    assert (project / "utils" / "greet.py").read_text(encoding="utf-8") == src
    # Una docstring multi-riga di solo testo resta valida.
    ok = tools.add_docstring("utils/greet.py", "greet",
                             "Saluta per nome.\n\nUsa il nome ricevuto.")
    assert ok.startswith("OK")
