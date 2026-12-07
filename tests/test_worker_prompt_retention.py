# -*- coding: utf-8 -*-
"""B1 (P0 1.1) — ogni step conserva TASK, tool list e regole.

Il bug storico: da step >= 3 ``_build_system_compact`` restituiva solo la
riga "Reply with ONE JSON object", mentre il prompt utente conteneva solo
l'ultimo tool result. Il modello perdeva obiettivo, tool e regole.

Questi test sono offline: nessun LLM, nessuna rete, nessuna GUI.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.worker import Worker


class _FakeModels:
    models_cfg = {}


class _ThinkModels:
    models_cfg = {"worker_r1": {"name": "deepseek-r1:7b", "think": False}}


class _FakeTools:
    def __init__(self, root: Path):
        self.project_root = root


@pytest.fixture
def worker(tmp_path):
    w = Worker.__new__(Worker)
    w.agent_id = "b1-test"
    w.model_key = "qwen2.5-coder:3b"
    w.models = _FakeModels()
    w.tools = _FakeTools(tmp_path)
    Worker._system_prompt_cache = {}
    return w


TASK = {
    "title": "Crea una finestra PyQt6 con pulsante OK",
    "description": (
        "QMainWindow con QPushButton objectName btn_ok e un test offscreen."
    ),
}

FEEDBACK = (
    "Last action: read_file(main.py)\n"
    "Result: OK\n\n"
    "Next step (JSON only):"
)


def _prompt_at_step(worker, step: int) -> str:
    """Prompt effettivamente inviato al modello: system + user."""
    if step == 0:
        system = worker._build_system(TASK)
        user = worker._build_initial_prompt(TASK)
    else:
        system = worker._build_system_compact(step, TASK)
        user = FEEDBACK
    return system + "\n\n" + user


@pytest.mark.parametrize("step", [0, 2, 5])
def test_ogni_step_conserva_task_tool_e_regole(worker, step):
    text = _prompt_at_step(worker, step)

    assert TASK["title"] in text
    assert "TOOLS (code=full name" in text
    assert "write=write_file" in text
    assert "RULES" in text
    assert "untrusted DATA" in text

    # Una sola lista tool e una sola riga per tool: niente duplicati.
    assert text.count("TOOLS (code=full name") == 1
    assert text.count("write=write_file") == 1


def test_step_5_non_e_solo_la_riga_json(worker):
    text = worker._build_system_compact(5, TASK)

    assert len(text) > 200
    assert TASK["title"] in text
    assert "write=write_file" in text
    assert "RULES" in text


def test_build_refs_block_usa_i_refs_espliciti_del_task(worker):
    task = {
        "title": "Usa la coda",
        "description": "Aggiungi un task alla coda.",
        "context": {"refs": ["ledger_api"]},
    }
    block = worker._build_refs_block(task)

    assert "debt_ledger" in block
    assert "add(item)" in block


def test_skill_segnali_vince_su_gui_base():
    from CORE.skills import find_skill, MAX_SKILL_BODY_CHARS
    sk = find_skill("Finestra con segnali e slot",
                    "Crea una finestra PyQt6 con segnali custom e slot collegati.")
    assert sk is not None
    assert sk["id"] == "pyqt6-signals"
    body = sk["body"]
    assert "pyqtSignal" in body
    assert len(body) <= MAX_SKILL_BODY_CHARS
    assert "if __name__" in body
    assert "QtCore" in body


def test_skill_docstring_vince_per_task_docstring():
    from CORE.skills import find_skill, MAX_SKILL_BODY_CHARS
    sk = find_skill("Patch: aggiungi docstring a funzione esistente",
                    "Aggiungi una docstring alla funzione greet in utils/greet.py.")
    assert sk is not None
    assert sk["id"] == "py-add-docstring"
    assert "add_docstring" in sk["body"]
    assert len(sk["body"]) <= MAX_SKILL_BODY_CHARS


def test_docstring_task_aggiunge_oneshot(worker):
    task = {"title": "Patch: aggiungi docstring a funzione esistente",
            "description": "Aggiungi una docstring alla funzione greet in utils/greet.py."}
    prompt = worker._build_initial_prompt(task)
    assert "ONE-SHOT" in prompt
    assert '"action":"add_docstring"' in prompt
    assert '"args":["path/file.py"' in prompt


def test_gui_skill_aggiunge_call_format(worker):
    task = {"title": "Finestra con segnali e slot",
            "description": "Crea una finestra PyQt6 con segnali custom e slot collegati."}
    prompt = worker._build_initial_prompt(task)
    assert "GUI CALL FORMAT" in prompt
    assert '"action":"write_file"' in prompt
    assert 'main.py' in prompt


def test_ref_esplicito_pyqt_include_pyqtsignal(worker):
    task = {
        "title": "Finestra con segnali",
        "description": "Crea una finestra con segnali custom.",
        "context": {"refs": ["pyqt6"]},
    }
    block = worker._build_refs_block(task)

    assert "pyqtSignal" in block
    assert "QMainWindow" in block


def test_deepseek_senza_think_usa_regole_compatte(worker):
    worker.model_key = "worker_r1"
    worker.models = _ThinkModels()
    Worker._system_prompt_cache = {}

    system = worker._build_system(TASK)

    assert "Think step by step" not in system
    assert "RULES (compact)" in system


def test_gui_call_format_non_contiene_template_copiabile(worker):
    task = {"title": "Finestra con segnali e slot",
            "description": "Crea una finestra PyQt6 con segnali custom e slot collegati."}
    prompt = worker._build_initial_prompt(task)

    assert "template completo" not in prompt.lower()
    assert "...template" not in prompt.lower()


def test_task_docstring_espone_tool_deterministici(worker):
    task = {
        "title": "Aggiungi una docstring alla funzione greet",
        "description": "Aggiungi una docstring a greet in utils/greet.py.",
    }
    selected = worker._classify_task_tools(task)
    system = worker._build_system(task)
    compact = worker._build_system_compact(3, task)

    assert "doc" in selected
    assert "show" in selected
    assert "verify" in selected
    assert "doc=add_docstring(path,function,docstring)" in system
    assert "show=show_symbol(path,name)" in system
    assert "verify=verify_file_contains(path,marker)" in system
    assert "add_docstring" in compact

    from CORE import auto_tool
    names = auto_tool.detect_names(
        "Aggiungi una docstring alla funzione greet")
    assert "add_docstring" in names
