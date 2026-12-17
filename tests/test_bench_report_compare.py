import json
from pathlib import Path

from tools.bench_report import compare_summaries, summarize


def _series(records_runs):
    # build minimal structure like summarize expects
    return {
        "dir": "/tmp/s",
        "verdict": {"commit": "abc", "D2": True, "D4": True, "d4_violations": {}},
        "runs": [
            {
                "thermal": {"temp_c": 50, "temp_max_c": 55},
                "records": recs,
            }
            for recs in records_runs
        ],
    }


def test_compare_detects_regression_and_improvement():
    base = summarize([_series([[{"case_id": "a", "slot_kind": "function", "passed": True, "elapsed_s": 1},
                                 {"case_id": "b", "slot_kind": "function", "passed": True, "elapsed_s": 1}]])])
    cand = summarize([_series([[{"case_id": "a", "slot_kind": "function", "passed": False, "elapsed_s": 1},
                                 {"case_id": "b", "slot_kind": "function", "passed": True, "elapsed_s": 1},
                                 {"case_id": "c", "slot_kind": "function", "passed": True, "elapsed_s": 1}]])])
    comp = compare_summaries(base, cand)
    assert comp["regressions"] == ["a"]
    assert "c" in comp["improvements"]
    assert comp["delta_rate"] is not None
