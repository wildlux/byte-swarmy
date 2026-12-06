{
  "live": true,
  "summary": {
    "by_slot": {
      "class": {
        "passed": 0,
        "total": 1,
        "rate": 0.0
      },
      "function": {
        "passed": 0,
        "total": 5,
        "rate": 0.0
      },
      "statement": {
        "passed": 1,
        "total": 2,
        "rate": 0.5
      },
      "widget": {
        "passed": 1,
        "total": 3,
        "rate": 0.3333
      }
    },
    "by_size": {
      "small": {
        "passed": 2,
        "total": 11,
        "rate": 0.1818
      }
    },
    "by_plugin": {
      "core": {
        "passed": 2,
        "total": 11,
        "rate": 0.1818
      }
    },
    "total": 11
  },
  "source": "live",
  "thermal": {
    "fan_rpm": 2400,
    "temp_c": 51.8,
    "temp_max_c": 59.0,
    "temp_samples": [
      40.0,
      40.0,
      40.0,
      40.0,
      40.0
    ],
    "temp_policy": "media_con_picco_le_60",
    "gate_measured_at": "2026-11-23T00:08:25+00:00",
    "gate_sources": {},
    "gate_file": "/home/wildlux/Desktop/byte-swarmy/data/state/fan_verified.json",
    "cooldown_waited_s": 80.0,
    "cooldown_max_s": 900.0
  },
  "records": [
    {
      "case_id": "eval-gui-01",
      "slot_kind": "widget",
      "axis": "Task GUI (creazione)",
      "granularity": "medium",
      "passed": true,
      "output_lines": 8,
      "marker": "QApplication",
      "marker_found": true,
      "attempts": 1,
      "error": null
    },
    {
      "case_id": "eval-gui-02",
      "slot_kind": "widget",
      "axis": "Task GUI (creazione)",
      "granularity": "medium",
      "passed": false,
      "output_lines": 0,
      "marker": "QVBoxLayout",
      "marker_found": false,
      "attempts": 1,
      "error": "ERROR: max steps reached without completion"
    },
    {
      "case_id": "eval-minimal-01",
      "slot_kind": "function",
      "axis": "Modifiche minime",
      "granularity": "small",
      "passed": false,
      "output_lines": 1,
      "marker": "def add",
      "marker_found": false,
      "attempts": 1,
      "error": null
    },
    {
      "case_id": "eval-minimal-02",
      "slot_kind": "function",
      "axis": "Modifiche minime",
      "granularity": "small",
      "passed": false,
      "output_lines": 1,
      "marker": "def greet",
      "marker_found": false,
      "attempts": 1,
      "error": null
    },
    {
      "case_id": "eval-refactor-01",
      "slot_kind": "function",
      "axis": "Refactoring mecc.",
      "granularity": "medium",
      "passed": false,
      "output_lines": 0,
      "marker": "def validate_input",
      "marker_found": false,
      "attempts": 1,
      "error": null
    },
    {
      "case_id": "eval-api-01",
      "slot_kind": "statement",
      "axis": "Fedeltà API",
      "granularity": "medium",
      "passed": false,
      "output_lines": 2,
      "marker": "TaskQueue",
      "marker_found": false,
      "attempts": 1,
      "error": null
    },
    {
      "case_id": "eval-api-02",
      "slot_kind": "statement",
      "axis": "Fedeltà API",
      "granularity": "medium",
      "passed": true,
      "output_lines": 1,
      "marker": "add",
      "marker_found": true,
      "attempts": 1,
      "error": null
    },
    {
      "case_id": "eval-arch-01",
      "slot_kind": "class",
      "axis": "Architettura",
      "granularity": "medium",
      "passed": false,
      "output_lines": 0,
      "marker": "class ",
      "marker_found": false,
      "attempts": 1,
      "error": null
    },
    {
      "case_id": "eval-memory-01",
      "slot_kind": "function",
      "axis": "Memoria / contesto",
      "granularity": "medium",
      "passed": false,
      "output_lines": 4,
      "marker": "def ",
      "marker_found": true,
      "attempts": 1,
      "error": "ERROR: circuit breaker: patch_code bloccato dopo 3 tentativi; il cambio di approccio richiesto non e' stato rispettato"
    },
    {
      "case_id": "eval-gui-03",
      "slot_kind": "widget",
      "axis": "Task GUI (creazione)",
      "granularity": "large",
      "passed": false,
      "output_lines": 29,
      "marker": "pyqtSignal",
      "marker_found": false,
      "attempts": 1,
      "error": null
    },
    {
      "case_id": "eval-slot-01",
      "slot_kind": "function",
      "axis": "Architettura",
      "granularity": "small",
      "passed": false,
      "output_lines": 0,
      "marker": "def greet",
      "marker_found": false,
      "attempts": 1,
      "error": "ERROR: max steps reached without completion"
    }
  ],
  "excluded_cases": [
    {
      "case_id": "eval-gate-01",
      "reason": "nessun expected_marker: pass@1 non applicabile"
    },
    {
      "case_id": "eval-clarify-01",
      "reason": "nessun expected_marker: pass@1 non applicabile"
    }
  ],
  "aborted": false,
  "abort_reason": null,
  "abort_thermal": null,
  "total_cases": 13,
  "executed_cases": 11
}
