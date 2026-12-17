import json
from pathlib import Path

from tools.ab_prompt_eval import compare, load_result, render_md


def _res(path: Path, records, aborted=False):
    d = {
        "source": "live",
        "model_key": "worker_coder",
        "aborted": aborted,
        "records": records,
    }
    path.write_text(json.dumps(d), encoding="utf-8")
    return path


def test_promote_when_delta_big_and_no_regressions(tmp_path: Path):
    base = load_result(_res(tmp_path / "a.json", [
        {"case_id": "c1", "passed": True, "slot_kind": "function"},
        {"case_id": "c2", "passed": False, "slot_kind": "function"},
        {"case_id": "c3", "passed": False, "slot_kind": "widget"},
        {"case_id": "c4", "passed": False, "slot_kind": "function"},
    ]))
    cand = load_result(_res(tmp_path / "b.json", [
        {"case_id": "c1", "passed": True, "slot_kind": "function"},
        {"case_id": "c2", "passed": True, "slot_kind": "function"},
        {"case_id": "c3", "passed": True, "slot_kind": "widget"},
        {"case_id": "c4", "passed": False, "slot_kind": "function"},
    ]))
    comp = compare(base, cand, min_delta=0.10)
    assert comp["promote"] is True
    assert comp["delta_pp"] == 50.0
    assert comp["regressions"] == []
    assert "PROMUOVI" in render_md(comp)


def test_no_promote_on_regression(tmp_path: Path):
    base = load_result(_res(tmp_path / "a.json", [
        {"case_id": "c1", "passed": True, "slot_kind": "function"},
        {"case_id": "c2", "passed": True, "slot_kind": "widget"},
    ]))
    cand = load_result(_res(tmp_path / "b.json", [
        {"case_id": "c1", "passed": False, "slot_kind": "function"},
        {"case_id": "c2", "passed": True, "slot_kind": "widget"},
    ]))
    comp = compare(base, cand)
    assert comp["promote"] is False
    assert comp["regressions"] == ["c1"]


def test_no_promote_on_gui_regression(tmp_path: Path):
    base = load_result(_res(tmp_path / "a.json", [
        {"case_id": "g1", "passed": True, "slot_kind": "widget"},
        {"case_id": "c1", "passed": True, "slot_kind": "function"},
    ]))
    cand = load_result(_res(tmp_path / "b.json", [
        {"case_id": "g1", "passed": False, "slot_kind": "widget"},
        {"case_id": "c1", "passed": True, "slot_kind": "function"},
    ]))
    comp = compare(base, cand)
    assert comp["promote"] is False
    assert comp["gui_regression"] is True
