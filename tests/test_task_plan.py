# -*- coding: utf-8 -*-
"""C1/C3 — checklist, observe, verify e replan del planner unico."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.task_plan import (  # noqa: E402
    TaskPlan, build_task_plan, is_code_task,
)


class _Tools:
    def __init__(self, names):
        self.names = set(names)

    def allowed_tools(self):
        return set(self.names)


def test_is_code_task_distingue_produzione_e_analisi():
    assert is_code_task({"title": "crea un modulo", "description": "GUI"})
    assert is_code_task({"title": "fix bug", "description": ""})
    assert is_code_task({"title": "x", "type": "code"})
    assert not is_code_task({"title": "analizza il modulo",
                             "description": "spiega cosa fa"})
    assert not is_code_task({"title": "riassumi il report"})
    # Sola lettura (IT/EN): il sostantivo "file" non basta a imporre write.
    assert not is_code_task({"title": "leggi il file main.py"})
    assert not is_code_task({"title": "read file main.py"})
    # analisi + verbo forte → è produzione
    assert is_code_task({"title": "analizza il bug e correggi"})


def test_plan_code_task_ha_produce_obbligatorio():
    plan = build_task_plan(
        {"id": "t1", "title": "crea una funzione"},
        _Tools({"write_file", "patch_code", "run_test_suite"}))
    assert not plan.is_complete()
    missing = plan.missing()
    assert [i.kind for i in missing] == ["produce"]
    assert any(i.kind == "verify" for i in plan.items)
    assert "CHECKLIST" in plan.to_prompt()
    assert "produrre la modifica" in plan.to_prompt()


def test_plan_analisi_non_blocca_il_done():
    plan = build_task_plan({"id": "t2", "title": "analizza il progetto"})
    assert plan.is_complete()
    assert plan.missing() == []


def test_observe_write_completa_produce():
    plan = build_task_plan({"id": "t3", "title": "crea main.py"})
    plan.observe_tool("write_file", ["main.py", "x = 1"], "OK: scritto")
    assert plan.is_complete()
    item = next(i for i in plan.items if i.kind == "produce")
    assert item.status == "done"
    assert "main.py" in item.evidence


def test_observe_test_fallito_e_verde():
    plan = build_task_plan(
        {"id": "t4", "title": "crea main.py"},
        _Tools({"write_file", "run_test_suite"}))
    plan.observe_tool("run_test_suite", [], "1 failed\nFAIL test_x")
    verify = next(i for i in plan.items if i.kind == "verify")
    assert verify.status == "failed"
    plan.observe_tool("run_test_suite", [], "TUTTO OK (3 test)")
    assert verify.status == "done"


def test_replan_dedup_per_classe_errore():
    plan = build_task_plan({"id": "t5", "title": "crea main.py"})
    revision = plan.revision
    assert plan.observe_error("api", "unknown tool 'foo'") is True
    assert plan.revision == revision + 1
    assert plan.observe_error("api", "unknown tool 'bar'") is False
    assert plan.revision == revision + 1
    assert plan.observe_error("syntax", "SyntaxError") is True
    assert plan.revision == revision + 2

    recover = [i for i in plan.items if i.kind.startswith("recover:")]
    assert len(recover) == 2
    assert "recuperare errore api" in plan.to_prompt()
    # gli item di recupero non sono obbligatori: non bloccano il done
    assert all(not i.required for i in recover)


def test_to_dict_espone_stato_e_recovery():
    plan = TaskPlan(task_id="t6")
    plan.add("fare", kind="produce", required=True)
    plan.observe_error("gate", "blocked")
    data = plan.to_dict()
    assert data["task_id"] == "t6"
    assert data["recovery_kinds"] == ["gate"]
    assert data["items"][0]["status"] == "pending"
