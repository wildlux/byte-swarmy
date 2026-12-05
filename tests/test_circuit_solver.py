"""test_circuit_solver.py — solver DC serie per piccoli circuiti.

Offline, deterministico.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import tools.circuit_solver as cs  # noqa: E402


def test_serie_resistore_legge_ohm():
    spec = {
        "components": [
            {"type": "battery", "voltage_v": 9},
            {"type": "resistor", "ohm": 330},
        ]
    }
    r = cs.solve_series(spec)
    assert r["ok"] is True
    assert r["closed"] is True
    assert abs(r["current_a"] - (9/330)) < 1e-9
    assert abs(r["current_ma"] - (9000/330)) < 1e-6


def test_switch_aperto_corrente_zero():
    spec = {
        "components": [
            {"type": "battery", "voltage_v": 9},
            {"type": "resistor", "ohm": 100},
            {"type": "switch", "state": "open"},
        ]
    }
    r = cs.solve_series(spec)
    assert r["ok"] is True
    assert r["closed"] is False
    assert r["current_a"] == 0.0


def test_led_con_soglia():
    spec = {
        "components": [
            {"type": "battery", "voltage_v": 9},
            {"type": "resistor", "ohm": 330},
            {"type": "led", "forward_v": 2.0},
        ]
    }
    r = cs.solve_series(spec)
    assert r["ok"] is True
    assert abs(r["current_a"] - ((9-2)/330)) < 1e-9
    assert abs(r["components"][-1]["voltage_drop_v"] - 2.0) < 1e-9


def test_demo_spec_risolvibile():
    from tools.circuit_svg import demo_spec
    r = cs.solve_series(demo_spec())
    assert r["ok"] is True
    assert r["closed"] is True
    assert r["current_ma"] > 0


def test_batteria_mancante_errore():
    r = cs.solve_series({"components": [{"type": "resistor", "ohm": 10}]})
    assert r["ok"] is False
