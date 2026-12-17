import json
from pathlib import Path

from tools.bench_report import load_series, summarize, wilson


def _write_series(tmp: Path, name: str, runs: list[list[dict]], d2=True, d4=True):
    sdir = tmp / name
    sdir.mkdir()
    verdict = {
        "series_id": name,
        "commit": "abc1234",
        "profile": "power-saver",
        "model": "worker_coder",
        "source": "live",
        "full_suite_green": True,
        "D2": d2,
        "D4": d4,
        "violations": {},
        "d4_violations": {"invented_api": 0 if d4 else 1},
        "runs": [],
    }
    for i, records in enumerate(runs, 1):
        rd = {
            "source": "live",
            "model_key": "worker_coder",
            "aborted": False,
            "thermal": {"temp_c": 55.0, "temp_max_c": 59.0},
            "records": records,
            "excluded_cases": [],
        }
        (sdir / f"run{i}.json").write_text(json.dumps(rd), encoding="utf-8")
        verdict["runs"].append({
            "path": str(sdir / f"run{i}.json"),
            "passed": sum(1 for r in records if r["passed"]),
            "total": len(records),
            "gui_passed": sum(1 for r in records if r["passed"] and r.get("slot_kind") == "widget"),
            "gui_total": sum(1 for r in records if r.get("slot_kind") == "widget"),
            "failed": [r["case_id"] for r in records if not r["passed"]],
            "aborted": False,
            "source": "live",
            "model_key": "worker_coder",
            "temp_c": 55.0,
            "temp_max_c": 59.0,
        })
    (sdir / "verdict.json").write_text(json.dumps(verdict), encoding="utf-8")
    return sdir


def test_wilson_bounds():
    ph, lo, hi = wilson(0, 0)
    assert (ph, lo, hi) == (0.0, 0.0, 0.0)
    ph, lo, hi = wilson(3, 3)
    assert ph == 1.0
    assert 0.29 < lo < 1.0
    assert hi == 1.0


def test_summarize_series(tmp_path: Path):
    recs = [
        {"case_id": "a", "slot_kind": "function", "passed": True, "elapsed_s": 10.0, "attempts": 1},
        {"case_id": "b", "slot_kind": "widget", "passed": False, "elapsed_s": 30.0, "attempts": 1},
    ]
    sdir = _write_series(tmp_path, "full_d2_test", [recs, recs, recs], d2=True, d4=False)
    s = load_series(sdir)
    assert s is not None
    data = summarize([s])
    assert data["totals"]["passed"] == 3
    assert data["totals"]["total"] == 6
    cases = {c["case_id"]: c for c in data["cases"]}
    assert cases["a"]["rate"] == 1.0
    assert cases["b"]["rate"] == 0.0
    assert data["series"][0]["D4"] is False
    assert data["series"][0]["violations"] == {"invented_api": 1}
