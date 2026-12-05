"""test_circuit_svg.py — generatori SVG per piccoli circuiti elettrici.

Offline, deterministico: nessun LLM, nessuna rete.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import tools.circuit_svg as cs  # noqa: E402


def test_demo_svg_ben_formato_e_contenuti():
    svg = cs.render_circuit(cs.demo_spec())
    assert svg.startswith('<svg ')
    assert 'viewBox="0 0 700 360"' in svg
    assert 'Circuito LED con interruttore' in svg
    assert svg.count('<polyline') >= 4  # wires + resistor
    assert 'LED rosso' in svg
    assert '330Ω' in svg
    assert '</svg>' in svg


def test_tutti_i_componenti_supportati_renderizzano():
    spec = {
        "width": 900, "height": 300, "title": "tutti",
        "components": [
            {"type": "battery", "x": 80, "y": 150, "label": "B"},
            {"type": "resistor", "x": 200, "y": 150, "label": "R"},
            {"type": "led", "x": 320, "y": 150, "label": "D"},
            {"type": "switch", "x": 440, "y": 150, "label": "S", "state": "open"},
            {"type": "capacitor", "x": 560, "y": 150, "label": "C"},
            {"type": "ground", "x": 680, "y": 150, "label": "G"},
            {"type": "lamp", "x": 800, "y": 150, "label": "L"},
        ],
        "wires": [{"points": [[40, 150], [760, 150]]}],
    }
    svg = cs.render_circuit(spec)
    for label in ["B", "R", "D", "S", "C", "G", "L"]:
        assert label in svg
    assert '<circle' in svg  # terminali/lamp
    assert 'polygon' in svg.lower() or '<polygon' in svg  # led


def test_tipo_sconosciuto_ignorato_senza_crash():
    spec = {"components": [{"type": "alien", "x": 1, "y": 2}], "wires": []}
    svg = cs.render_circuit(spec)
    assert '<svg ' in svg
    assert '</svg>' in svg


def test_switch_aperto_e_chiuso_diversi():
    base = {"width": 200, "height": 100, "components": [], "wires": []}
    a = dict(base, components=[{"type": "switch", "x": 100, "y": 50, "state": "open"}])
    b = dict(base, components=[{"type": "switch", "x": 100, "y": 50, "state": "closed"}])
    assert cs.render_circuit(a) != cs.render_circuit(b)


def test_cli_scrive_file(tmp_path):
    out = tmp_path / "c.svg"
    rc = cs.main(["--demo", "--out", str(out)])
    assert rc == 0
    text = out.read_text(encoding="utf-8")
    assert "<svg" in text
    assert out.exists()


def test_cli_da_json(tmp_path):
    spec = {"title": "da json", "width": 300, "height": 200, "components": [
        {"type": "resistor", "x": 150, "y": 100, "label": "R1"}], "wires": []}
    spec_path = tmp_path / "spec.json"
    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    out = tmp_path / "out.svg"
    rc = cs.main(["--json", str(spec_path), "--out", str(out)])
    assert rc == 0
    assert "da json" in out.read_text(encoding="utf-8")
