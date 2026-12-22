"""test_memory_ab_live.py — runner C3/P2-4: retriever reale + gate termico live.

Nessun LLM, rete o GPU: solver finto, sensori finti via sample_fn.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import tools.memory_ab as ab  # noqa: E402
import tools.run_memory_ab_live as live  # noqa: E402


def _sample(temp_c: float, temp_max: float | None = None) -> dict:
    m = temp_c if temp_max is None else temp_max
    return {"temp_c": temp_c, "temp_max_c": m,
            "temp_samples": [temp_c, m],
            "temp_policy": "media_con_picco_le_60"}


class _FakeClock:
    def __init__(self) -> None:
        self.t = 0.0
        self.sleeps: list[float] = []

    def now(self) -> float:
        return self.t

    def sleep(self, s: float) -> None:
        self.sleeps.append(s)
        self.t += s


def test_retriever_reale_trova_documenti_e_non_usa_expected(tmp_path):
    docs = tmp_path / "RAG" / "DOCS"
    docs.mkdir(parents=True)
    (docs / "alpha.md").write_text(
        "# Alpha\n\nIl comando unico_e_speciale serve per alpha.\n",
        encoding="utf-8")
    (docs / "beta.md").write_text("# Beta\n\nAltro contenuto.\n",
                                  encoding="utf-8")
    r = live.RepoDocsRetriever(
        root=tmp_path, patterns=("RAG/DOCS/*.md",), top_k=2)
    task = {"id": "t1", "prompt": "Che fa unico_e_speciale?",
            "expected": "ZZZ_MAI_PRESENTE"}
    ctx = r.context_for(task)
    assert "unico_e_speciale" in ctx
    assert "ZZZ_MAI_PRESENTE" not in ctx
    assert ctx == r.context_for(task)  # deterministico


def test_check_retriever_reale_sul_task_set_congelato():
    r = live.RepoDocsRetriever(top_k=3)
    assert len(r.docs) > 100
    hits = 0
    for task in ab.TASK_SET:
        ctx = r.context_for(task)
        assert ctx
        assert len(ctx) <= 3 * 900 + 200
        hits += int(task["expected"].lower() in ctx.lower())
    # misura diagnostica del retriever, non del modello
    assert hits >= 6


def test_preflight_blocca_se_temperatura_non_sotto_56():
    m = live.LiveThermalMonitor(sample_fn=lambda: _sample(57.0, 57.0))
    called = []

    def solver(prompt, context):
        called.append(prompt)
        return "x"

    with pytest.raises(live.ThermalAbort, match="preflight"):
        live.run_live_ab(solver, live.RepoDocsRetriever(), monitor=m,
                         model_key="worker_coder")
    assert called == []
    assert m.summary()["fresh_gate_file_used"] is False


def test_wait_preflight_attende_un_campione_fresco_sotto_56():
    clock = _FakeClock()
    samples = iter([_sample(83.0, 83.0), _sample(50.0, 50.0)])
    m = live.LiveThermalMonitor(
        sample_fn=lambda: next(samples), sleep_fn=clock.sleep,
        now_fn=clock.now, max_wait_s=30.0, poll_s=10.0)
    sample = m.wait_preflight()
    assert sample["temp_c"] == 50.0
    assert clock.sleeps == [10.0]
    s = m.summary()
    assert s["temp_before_c"] == 50.0
    assert s["temp_max_observed_c"] == 83.0
    assert [o["temp_c"] for o in s["observations"]] == [83.0, 50.0]


def test_wait_preflight_scaduto_abortisce_senza_bypass():
    clock = _FakeClock()
    m = live.LiveThermalMonitor(
        sample_fn=lambda: _sample(57.0, 57.0), sleep_fn=clock.sleep,
        now_fn=clock.now, max_wait_s=20.0, poll_s=10.0)
    with pytest.raises(live.ThermalAbort, match="preflight"):
        m.wait_preflight()
    assert clock.sleeps == [10.0, 10.0]


def test_abort_per_pericolo_oltre_90_durante_il_run():
    samples = iter([_sample(50.0, 50.0), _sample(50.0, 50.0),
                    _sample(90.0, 90.0)])
    m = live.LiveThermalMonitor(sample_fn=lambda: next(samples))
    calls = []

    def solver(prompt, context):
        calls.append((prompt, context))
        m.wait_for_call("before_call")
        m.after_call_sample("after_call")
        return "risposta"

    with pytest.raises(live.ThermalAbort, match="pericolo"):
        live.run_live_ab(solver, live.RepoDocsRetriever(), monitor=m,
                         model_key="worker_coder")
    assert len(calls) == 1
    assert m.summary()["temp_max_observed_c"] == 90.0


def test_cooldown_tra_chiamate_se_tocca_70():
    clock = _FakeClock()
    samples = iter([_sample(70.0, 70.0), _sample(53.0, 53.0)])
    m = live.LiveThermalMonitor(
        sample_fn=lambda: next(samples), sleep_fn=clock.sleep,
        now_fn=clock.now, max_wait_s=30.0, poll_s=10.0)
    out = m.wait_for_call("before_call")
    assert out["temp_c"] == 53.0
    assert clock.sleeps == [10.0]
    assert m.summary()["temp_max_observed_c"] == 70.0


def test_cooldown_esaurito_abortisce():
    clock = _FakeClock()
    m = live.LiveThermalMonitor(
        sample_fn=lambda: _sample(57.0, 57.0), sleep_fn=clock.sleep,
        now_fn=clock.now, max_wait_s=20.0, poll_s=10.0)
    with pytest.raises(live.ThermalAbort, match="cooldown"):
        m.wait_for_call("before_call")
    assert clock.sleeps == [10.0, 10.0]


def test_picco_transitorio_post_call_registrato_senza_abort():
    m = live.LiveThermalMonitor(sample_fn=lambda: _sample(70.0, 70.0))
    out = m.after_call_sample("after_call")
    assert out["temp_c"] == 70.0
    assert m.summary()["temp_after_c"] == 70.0
    assert m.summary()["temp_max_observed_c"] == 70.0
    assert m.summary()["observations"][-1]["phase"] == "after_call"


def test_run_live_ab_usa_soglie_e_verdetto_di_memory_ab():
    tasks = [
        {"id": "t1", "prompt": "dimmi alfa", "expected": "alfa", "aided": True},
        {"id": "t2", "prompt": "dimmi beta", "expected": "beta", "aided": True},
    ]

    class R:
        def context_for(self, task):
            return f"RISPOSTA: {task['expected']}"

    def solver(prompt, context):
        if "RISPOSTA:" in context:
            return context.split("RISPOSTA:", 1)[1].strip()
        return "non lo so"

    m = live.LiveThermalMonitor(sample_fn=lambda: _sample(50.0, 50.0))
    res = live.run_live_ab(solver, R(), monitor=m, tasks=tasks,
                           model_key="worker_coder")
    assert res["source"] == "live"
    assert res["live"] is True
    assert res["task_set_id"] == ab.TASK_SET_ID
    assert res["arms"]["with_context"].passed == 2
    assert res["arms"]["without_context"].passed == 0
    assert res["delta"] == 1.0
    assert res["verdict"] == "GO"
    assert len(res["tasks"]) == 4
    assert all("answer_preview" in t for t in res["tasks"])
    data = live._result_to_json(res)
    assert data["retriever"]["docs_chunks"] == 0
    assert data["thermal"]["fresh_gate_file_used"] is False
    assert data["thermal"]["temp_before_c"] == 50.0
    json.dumps(data)


def test_checkpoint_dopo_ogni_chiamata_e_resume_non_ripete(tmp_path):
    tasks = [
        {"id": "t1", "prompt": "dimmi alfa", "expected": "alfa", "aided": True},
        {"id": "t2", "prompt": "dimmi beta", "expected": "beta", "aided": True},
    ]

    class R:
        def context_for(self, task):
            return f"RISPOSTA: {task['expected']}"

    class Interrupt(Exception):
        pass

    state = tmp_path / "state.json"
    calls1 = []

    def solver1(prompt, context):
        calls1.append(context)
        if len(calls1) == 3:
            raise Interrupt("stop simulato")
        if "RISPOSTA:" in context:
            return context.split("RISPOSTA:", 1)[1].strip()
        return "non lo so"

    m1 = live.LiveThermalMonitor(sample_fn=lambda: _sample(50.0, 50.0))
    with pytest.raises(Interrupt):
        live.run_live_ab(solver1, R(), monitor=m1, tasks=tasks,
                         model_key="worker_coder", state_path=state,
                         resume=False)
    partial = json.loads(state.read_text(encoding="utf-8"))
    assert partial["partial"] is True
    assert partial["complete"] is False
    assert partial["in_progress"] is True
    assert partial["completed_calls"] == 2
    assert len(partial["tasks"]) == 2
    assert all(t["arm"] == "with_context" for t in partial["tasks"])
    assert partial["sessions"][-1]["in_progress"] is True

    calls2 = []

    def solver2(prompt, context):
        calls2.append(context)
        if "RISPOSTA:" in context:
            return context.split("RISPOSTA:", 1)[1].strip()
        return "non lo so"

    m2 = live.LiveThermalMonitor(sample_fn=lambda: _sample(48.0, 48.0))
    res = live.run_live_ab(
        solver2, R(), monitor=m2, tasks=tasks, model_key="worker_coder",
        state_path=state, resume=True)
    assert len(calls2) == 2
    assert all(c == "" for c in calls2)  # restano solo le chiamate senza contesto
    assert res["complete"] is True
    assert res["partial"] is False
    assert res["completed_calls"] == 4
    assert res["total_calls"] == 4
    assert res["arms"]["with_context"].passed == 2
    assert res["arms"]["without_context"].passed == 0
    assert res["delta"] == 1.0
    assert res["verdict"] == "GO"
    data = json.loads(state.read_text(encoding="utf-8"))
    assert data["complete"] is True
    assert data["partial"] is False
    assert len(data["tasks"]) == 4
    assert [(t["arm"], t["id"]) for t in data["tasks"]] == [
        ("with_context", "t1"), ("with_context", "t2"),
        ("without_context", "t1"), ("without_context", "t2"),
    ]
    assert len(data["sessions"]) == 2
    assert data["sessions"][0].get("interrupted") is True
    assert data["sessions"][1]["in_progress"] is False
    assert data["sessions"][1]["new_calls"] == 2


def test_resume_rifiuta_checkpoint_incompatibile(tmp_path):
    state = tmp_path / "state.json"
    state.write_text(json.dumps({
        "source": "live", "live": True, "task_set_id": "altro-id",
        "model_key": "worker_coder", "tasks": [],
    }), encoding="utf-8")
    tasks = [{"id": "t1", "prompt": "x", "expected": "x", "aided": True}]

    class R:
        def context_for(self, task):
            return ""

    m = live.LiveThermalMonitor(sample_fn=lambda: _sample(50.0, 50.0))
    with pytest.raises(live.CheckpointError, match="incompatibile"):
        live.run_live_ab(lambda p, c: "", R(), monitor=m, tasks=tasks,
                         model_key="worker_coder", state_path=state,
                         resume=True)


def test_abort_termico_salva_progresso_e_resume(tmp_path):
    tasks = [
        {"id": "t1", "prompt": "dimmi alfa", "expected": "alfa", "aided": True},
        {"id": "t2", "prompt": "dimmi beta", "expected": "beta", "aided": True},
    ]

    class R:
        def context_for(self, task):
            return f"RISPOSTA: {task['expected']}"

    state = tmp_path / "state.json"
    temp = {"v": 50.0}
    m = live.LiveThermalMonitor(
        sample_fn=lambda: _sample(temp["v"], temp["v"]))
    calls = 0

    def solver(prompt, context):
        nonlocal calls
        calls += 1
        m.wait_for_call("before_call")
        if calls == 2:
            temp["v"] = 90.0
        answer = (context.split("RISPOSTA:", 1)[1].strip()
                  if "RISPOSTA:" in context else "non lo so")
        m.after_call_sample("after_call")
        return answer

    with pytest.raises(live.ThermalAbort, match="pericolo") as exc_info:
        live.run_live_ab(solver, R(), monitor=m, tasks=tasks,
                         model_key="worker_coder", state_path=state,
                         resume=False)
    assert exc_info.value.state_saved is True
    partial = json.loads(state.read_text(encoding="utf-8"))
    assert partial["aborted"] is True
    assert partial["partial"] is True
    assert partial["completed_calls"] == 1
    assert len(partial["tasks"]) == 1
    assert partial["sessions"][-1]["aborted"] is True

    temp["v"] = 50.0
    m2 = live.LiveThermalMonitor(
        sample_fn=lambda: _sample(temp["v"], temp["v"]))
    calls2 = []

    def solver2(prompt, context):
        calls2.append(context)
        if "RISPOSTA:" in context:
            return context.split("RISPOSTA:", 1)[1].strip()
        return "non lo so"

    res = live.run_live_ab(
        solver2, R(), monitor=m2, tasks=tasks, model_key="worker_coder",
        state_path=state, resume=True)
    assert len(calls2) == 3
    assert res["complete"] is True
    assert res["aborted"] is False
    assert res["completed_calls"] == 4
    data = json.loads(state.read_text(encoding="utf-8"))
    assert data["complete"] is True
    assert data["aborted"] is False
    assert len(data["sessions"]) == 2
    assert data["sessions"][0]["aborted"] is True


def test_write_aborted_con_resume_preserva_task(tmp_path):
    state = tmp_path / "state.json"
    state.write_text(json.dumps({
        "source": "live", "live": True, "started_at": "2026-12-22T00:00:00+00:00",
        "task_set_id": ab.TASK_SET_ID, "model_key": "worker_coder",
        "tasks": [{"id": "t1", "arm": "with_context", "context_chars": 1,
                   "pass": True, "answer_preview": "x"}],
        "sessions": [{"started_at": "2026-12-22T00:00:00+00:00",
                      "in_progress": True}],
        "complete": False, "partial": True,
    }), encoding="utf-8")
    m = live.LiveThermalMonitor(sample_fn=lambda: _sample(50.0, 50.0))
    live._write_aborted(state, m, "worker_coder",
                        "preflight termico fallito", resume=True)
    data = json.loads(state.read_text(encoding="utf-8"))
    assert len(data["tasks"]) == 1
    assert data["aborted"] is True
    assert data["complete"] is False
    assert data["partial"] is True
    assert data["sessions"][0].get("interrupted") is True
    assert data["sessions"][-1]["aborted"] is True


def test_prompt_uguale_nei_due_bracci_tranne_contesto():
    a = live.build_solver_prompt("Domanda?", "")
    b = live.build_solver_prompt("Domanda?", "CONTESTO X")
    assert a == live.build_solver_prompt("Domanda?", "")
    assert "Domanda?" in a and "Domanda?" in b
    assert "CONTESTO X" in b and "CONTESTO X" not in a


def test_modulo_live_non_importa_ollama_a_import_time():
    # Il runner deve poter fare --check-retriever senza Ollama/rete.
    src = (ROOT / "tools" / "run_memory_ab_live.py").read_text(encoding="utf-8")
    top = src.split("class ThermalAbort", 1)[0]
    assert "ollama_client" not in top
    assert "urllib" not in top
