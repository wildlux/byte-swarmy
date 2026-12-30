# -*- coding: utf-8 -*-
"""C2/C3 — contratto tool e tassonomia errori (funzioni pure, zero LLM)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE import tool_contract as tc  # noqa: E402


def test_parse_json_puro_e_code_fence():
    a = tc.parse_action('{"thought":"x","action":"read_file",'
                        '"args":["a.py"],"done":false}')
    assert a["action"] == "read_file" and a["args"] == ["a.py"]
    b = tc.parse_action('```json\n{"action":"run_test_suite","args":[]}\n```')
    assert b["action"] == "run_test_suite"


def test_parse_dict_python_style_e_chiavi_corte():
    a = tc.parse_action("{'t':'leggo','a':'read_file','args':['a.py'],'d':False}")
    assert a["thought"] == "leggo"
    assert a["action"] == "read_file"
    assert a["done"] is False


def test_parse_args_inlineati_nell_action():
    a = tc.parse_action("{'action':\"write_file('a.py','x = 1')\","
                        "'args':[],'done':False}")
    assert a["action"] == "write_file"
    assert a["args"] == ["a.py", "x = 1"]

    b = tc.parse_action("{'action':\"tool(['analyze_project'])\","
                        "'args':[],'done':False}")
    assert b["action"] == "analyze_project"
    assert b["args"] == []


def test_parse_firma_tool_con_args_separati():
    """Il modello copia la firma dal prompt: patch_code(path,old,new)."""
    a = tc.parse_action('{"action":"patch_code(path,old,new)",'
                        '"args":["a.py","x","y"],"done":false}')
    assert a["action"] == "patch_code"
    assert a["args"] == ["a.py", "x", "y"]

    b = tc.parse_action('{"action":"write_file(path, content)",'
                        '"args":["a.py","x = 1"]}')
    assert b["action"] == "write_file"
    assert b["args"] == ["a.py", "x = 1"]


def test_parse_firma_tool_senza_args_non_inventa_argomenti():
    a = tc.parse_action('{"action":"patch_code(path,old,new)",'
                        '"done":false}')
    assert a["action"] == "patch_code"
    assert a["args"] == []


def test_parse_rifiuta_non_json_e_liste():
    assert tc.parse_action("nessun json qui") is None
    assert tc.parse_action('["non","un","oggetto"]') is None


def test_parse_newline_letterale_dentro_args():
    """I modelli 1.5B mettono newline veri dentro le stringhe JSON."""
    raw = ('{"thought":"x","action":"write_file","args":'
           '["utils/math.py","def add(a, b):\n    return a + b\n"],'
           '"done":false}')
    a = tc.parse_action(raw)
    assert a is not None
    assert a["args"] == ["utils/math.py", "def add(a, b):\n    return a + b\n"]


def test_parse_args_lista_di_dict_e_prefisso_project():
    raw = ('{"action":"write_file","args":['
           '{"file_path":"project/utils/math.py"},'
           '{"code":"def add(a, b):\\n    return a + b\\n"}],'
           '"done":false}')
    a = tc.parse_action(raw)
    assert a is not None
    assert a["args"] == ["utils/math.py", "def add(a, b):\n    return a + b\n"]


def test_parse_args_dict_con_alias():
    raw = ('{"action":"write_file","args":'
           '{"path":"main.py","content":"x = 1\\n"},"done":false}')
    a = tc.parse_action(raw)
    assert a is not None
    assert a["args"] == ["main.py", "x = 1\n"]


def test_parse_args_lista_annidata():
    raw = '{"action":"write_file","args":[["main.py","x = 1\\n"]],"done":false}'
    a = tc.parse_action(raw)
    assert a is not None
    assert a["args"] == ["main.py", "x = 1\n"]


def test_parse_patch_alias_old_new():
    raw = ('{"action":"patch_code","args":{'
           '"file_path":"utils/greet.py",'
           '"old":"def greet(name):",'
           '"new":"def greet(name):\\n    \\"\\"\\"Doc.\\"\\"\\""},'
           '"done":false}')
    a = tc.parse_action(raw)
    assert a is not None
    assert a["args"][0] == "utils/greet.py"
    assert a["args"][1] == "def greet(name):"
    assert a["args"][2] == 'def greet(name):\n    """Doc."""'


def test_parse_primo_oggetto_bilanciato_tra_due():
    """Il regex greedy prendeva anche il secondo oggetto e falliva."""
    raw = ('{"action":"read_file","args":["a.py"],"done":false}\n'
           '{"thought":"altro oggetto"}')
    a = tc.parse_action(raw)
    assert a is not None
    assert a["action"] == "read_file"
    assert a["args"] == ["a.py"]


def test_parse_trailing_comma_tollerata():
    a = tc.parse_action('{"action":"read_file","args":["a.py",],"done":false}')
    assert a is not None
    assert a["args"] == ["a.py"]


def test_validate_schema_minimo():
    assert tc.validate_action({"done": True, "action": "none"}) == (True, "")
    ok, err = tc.validate_action({"done": False, "action": "", "args": []})
    assert not ok and "action" in err
    ok, err = tc.validate_action({"done": False, "action": "read_file",
                                  "args": "a.py"})
    assert not ok and '"args" field must be a list' in err
    assert tc.validate_action({"done": False, "action": "read_file",
                               "args": []}) == (True, "")
    assert tc.validate_action(None)[0] is False


def test_compact_observation_read_test_bash():
    src = "\n".join(f"riga {i}" for i in range(1, 31))
    src += "\ndef target():\n    pass\n"
    out = tc.compact_observation("read_file", src)
    assert len(out) <= 300
    assert "def target" in out

    test_out = ("... 20 passed\n2 failed\nERROR test_x\nFAIL test_y\n"
                "altra riga\n" * 3)
    compact = tc.compact_observation("run_test_suite", test_out)
    assert "failed" in compact.lower() or "error" in compact.lower()
    assert len(compact) <= 300

    bash_out = "\n".join(f"out {i}" for i in range(10))
    assert "out 9" in tc.compact_observation("run_bash", bash_out)
    assert len(tc.compact_observation("write_file", "x" * 1000)) == 300


def test_classify_error_e_hint():
    assert tc.classify_error("SyntaxError: invalid syntax") == "syntax"
    assert tc.classify_error("Traceback ... RuntimeError: boom") == "runtime"
    assert tc.classify_error("ERROR: unknown tool 'foo'") == "api"
    assert tc.classify_error("ERROR: permesso negato dal gate") == "gate"
    assert tc.classify_error("qualcosa") == "unknown"
    hints = {k: tc.recovery_hint(k) for k in tc.ERROR_KINDS}
    assert all(hints.values())
    assert len(set(hints.values())) == len(tc.ERROR_KINDS)


def test_parse_broken_python_string_concat_in_json():
    # Modello piccolo produce concatenazione Python dentro JSON (non valido).
    raw = '{"thought":"fix","action":"write_file","args":["main.py","def restart_and_check(service):\\n    systemctl daemon-reload\\n    systemctl restart "+service+"\\n    systemctl status "+service+" --no-pager\\n"],"done":false}'
    data = tc.parse_action(raw)
    assert data is not None
    assert data["action"] == "write_file"
    assert data["args"][0] == "main.py"
    assert "service" in data["args"][1]


def test_parse_action_non_solleva_su_escape_artifact():
    """Il vecchio crash-loop (backslash/quote nel JSON) ora è gestito.

    parse_action non deve mai propagare SyntaxError/ValueError: restituisce None
    o un dict valido, mai exception.
    """
    rotti = [
        '\\"ERRORE: la risposta non era JSON valido. \\"',
        '{"action":"read_file","args":["a.py\\',
        '{"action":"write_file","args":["main.py","systemctl daemon-reload\\n"]}',
    ]
    for raw in rotti:
        result = tc.parse_action(raw)
        # Non deve mai sollevare exception
        assert not isinstance(result, Exception), f"parse_action ha sollevato {result}"
        # Può restituire None (input non valido) oppure un dict parsato
        assert result is None or isinstance(result, dict)
