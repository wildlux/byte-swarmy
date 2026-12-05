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


def test_parse_rifiuta_non_json_e_liste():
    assert tc.parse_action("nessun json qui") is None
    assert tc.parse_action('["non","un","oggetto"]') is None


def test_validate_schema_minimo():
    assert tc.validate_action({"done": True, "action": "none"}) == (True, "")
    ok, err = tc.validate_action({"done": False, "action": "", "args": []})
    assert not ok and "action" in err
    ok, err = tc.validate_action({"done": False, "action": "read_file",
                                  "args": "a.py"})
    assert not ok and "lista" in err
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
