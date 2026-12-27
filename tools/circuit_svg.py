#!/usr/bin/env python3
"""Generatore deterministico di piccoli circuiti elettrici in SVG.

Nessun LLM, nessuna rete. Produce SVG standard (viewBox, XML ben formato)
apribile in Inkscape/Krita.

Uso:
    .venv/bin/python tools/circuit_svg.py --demo --out /tmp/circuit.svg
    .venv/bin/python tools/circuit_svg.py --json spec.json --out /tmp/circuit.svg

Spec (JSON):
{
  "title": "LED semplice",
  "width": 800, "height": 400,
  "components": [
    {"type": "battery", "x": 80, "y": 200, "label": "9V"},
    {"type": "resistor", "x": 300, "y": 120, "label": "330Ω"},
    {"type": "led", "x": 520, "y": 120, "label": "LED"},
    {"type": "switch", "x": 300, "y": 280, "label": "S1", "state": "closed"},
    {"type": "ground", "x": 80, "y": 300}
  ],
  "wires": [
    {"points": [[80,120],[80,80],[520,80],[520,120]]},
    {"points": [[520,200],[520,280],[80,280],[80,200]]}
  ]
}
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from xml.sax.saxutils import escape


def _esc(s: object) -> str:
    return escape(str(s))


def _label(x: float, y: float, text: str, dy: float = 28) -> str:
    if not text:
        return ""
    return (f'<text x="{x}" y="{y + dy}" text-anchor="middle" '
            f'font-family="DejaVu Sans,sans-serif" font-size="14" '
            f'fill="#1e293b">{_esc(text)}</text>')


def _wire(points: list[list[float]]) -> str:
    if len(points) < 2:
        return ""
    pts = " ".join(f"{x},{y}" for x, y in points)
    return (f'<polyline points="{pts}" fill="none" stroke="#1e293b" '
            f'stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>')


def _terminal(x: float, y: float) -> str:
    return f'<circle cx="{x}" cy="{y}" r="3" fill="#1e293b"/>'


def draw_battery(x: float, y: float, label: str = "") -> str:
    # vertical battery centered at (x,y), terminals at top/bottom
    parts = [
        f'<line x1="{x}" y1="{y-40}" x2="{x}" y2="{y-12}" stroke="#1e293b" stroke-width="2.5"/>',
        f'<line x1="{x-18}" y1="{y-12}" x2="{x+18}" y2="{y-12}" stroke="#1e293b" stroke-width="3"/>',
        f'<line x1="{x-10}" y1="{y+2}" x2="{x+10}" y2="{y+2}" stroke="#1e293b" stroke-width="3"/>',
        f'<line x1="{x}" y1="{y+2}" x2="{x}" y2="{y+40}" stroke="#1e293b" stroke-width="2.5"/>',
        f'<text x="{x+24}" y="{y-6}" font-family="DejaVu Sans,sans-serif" font-size="14" fill="#dc2626">+</text>',
        f'<text x="{x+24}" y="{y+14}" font-family="DejaVu Sans,sans-serif" font-size="14" fill="#2563eb">−</text>',
        _terminal(x, y - 40),
        _terminal(x, y + 40),
        _label(x, y + 40, label, 22),
    ]
    return "\n".join(parts)


def draw_resistor(x: float, y: float, label: str = "") -> str:
    # horizontal resistor centered at (x,y), terminals left/right
    pts = []
    left = x - 40
    right = x + 40
    step = 10
    pts.append((left, y))
    pts.append((left + 10, y))
    zig_x = left + 15
    up = True
    for i in range(6):
        pts.append((zig_x + i * step, y + (-10 if up else 10)))
        up = not up
    pts.append((right - 10, y))
    pts.append((right, y))
    poly = " ".join(f"{px},{py}" for px, py in pts)
    parts = [
        f'<polyline points="{poly}" fill="none" stroke="#1e293b" stroke-width="2.5" stroke-linejoin="round"/>',
        _terminal(x - 40, y),
        _terminal(x + 40, y),
        _label(x, y, label, 28),
    ]
    return "\n".join(parts)


def draw_led(x: float, y: float, label: str = "") -> str:
    # horizontal LED (diode + arrows)
    parts = [
        f'<line x1="{x-40}" y1="{y}" x2="{x-10}" y2="{y}" stroke="#1e293b" stroke-width="2.5"/>',
        f'<line x1="{x+10}" y1="{y}" x2="{x+40}" y2="{y}" stroke="#1e293b" stroke-width="2.5"/>',
        f'<polygon points="{x-10},{y-12} {x-10},{y+12} {x+10},{y}" fill="#fde68a" stroke="#1e293b" stroke-width="2"/>',
        f'<line x1="{x+10}" y1="{y-12}" x2="{x+10}" y2="{y+12}" stroke="#1e293b" stroke-width="2.5"/>',
        # light arrows
        f'<line x1="{x+2}" y1="{y-14}" x2="{x+14}" y2="{y-26}" stroke="#dc2626" stroke-width="1.5"/>',
        f'<line x1="{x+10}" y1="{y-10}" x2="{x+22}" y2="{y-22}" stroke="#dc2626" stroke-width="1.5"/>',
        f'<polygon points="{x+14},{y-26} {x+8},{y-24} {x+12},{y-20}" fill="#dc2626"/>',
        f'<polygon points="{x+22},{y-22} {x+16},{y-20} {x+20},{y-16}" fill="#dc2626"/>',
        _terminal(x - 40, y),
        _terminal(x + 40, y),
        _label(x, y, label, 30),
    ]
    return "\n".join(parts)


def draw_switch(x: float, y: float, label: str = "", state: str = "open") -> str:
    closed = str(state).lower() == "closed"
    parts = [
        f'<line x1="{x-40}" y1="{y}" x2="{x-10}" y2="{y}" stroke="#1e293b" stroke-width="2.5"/>',
        f'<line x1="{x+10}" y1="{y}" x2="{x+40}" y2="{y}" stroke="#1e293b" stroke-width="2.5"/>',
        _terminal(x - 40, y),
        _terminal(x - 10, y),
        _terminal(x + 10, y),
        _terminal(x + 40, y),
    ]
    if closed:
        parts.append(f'<line x1="{x-10}" y1="{y}" x2="{x+10}" y2="{y}" stroke="#1e293b" stroke-width="2.5"/>')
    else:
        parts.append(f'<line x1="{x-10}" y1="{y}" x2="{x+8}" y2="{y-16}" stroke="#1e293b" stroke-width="2.5"/>')
    parts.append(_label(x, y, label, 28))
    return "\n".join(parts)


def draw_capacitor(x: float, y: float, label: str = "") -> str:
    parts = [
        f'<line x1="{x-40}" y1="{y}" x2="{x-5}" y2="{y}" stroke="#1e293b" stroke-width="2.5"/>',
        f'<line x1="{x+5}" y1="{y}" x2="{x+40}" y2="{y}" stroke="#1e293b" stroke-width="2.5"/>',
        f'<line x1="{x-5}" y1="{y-16}" x2="{x-5}" y2="{y+16}" stroke="#1e293b" stroke-width="3"/>',
        f'<line x1="{x+5}" y1="{y-16}" x2="{x+5}" y2="{y+16}" stroke="#1e293b" stroke-width="3"/>',
        _terminal(x - 40, y),
        _terminal(x + 40, y),
        _label(x, y, label, 30),
    ]
    return "\n".join(parts)


def draw_ground(x: float, y: float, label: str = "") -> str:
    parts = [
        f'<line x1="{x}" y1="{y-20}" x2="{x}" y2="{y}" stroke="#1e293b" stroke-width="2.5"/>',
        f'<line x1="{x-18}" y1="{y}" x2="{x+18}" y2="{y}" stroke="#1e293b" stroke-width="2.5"/>',
        f'<line x1="{x-10}" y1="{y+7}" x2="{x+10}" y2="{y+7}" stroke="#1e293b" stroke-width="2.5"/>',
        f'<line x1="{x-4}" y1="{y+14}" x2="{x+4}" y2="{y+14}" stroke="#1e293b" stroke-width="2.5"/>',
        _terminal(x, y - 20),
        _label(x, y + 14, label, 20),
    ]
    return "\n".join(parts)


def draw_lamp(x: float, y: float, label: str = "") -> str:
    r = 18
    parts = [
        f'<line x1="{x-40}" y1="{y}" x2="{x-r}" y2="{y}" stroke="#1e293b" stroke-width="2.5"/>',
        f'<line x1="{x+r}" y1="{y}" x2="{x+40}" y2="{y}" stroke="#1e293b" stroke-width="2.5"/>',
        f'<circle cx="{x}" cy="{y}" r="{r}" fill="#fef9c3" stroke="#1e293b" stroke-width="2.5"/>',
        f'<line x1="{x-10}" y1="{y-10}" x2="{x+10}" y2="{y+10}" stroke="#1e293b" stroke-width="1.5"/>',
        f'<line x1="{x-10}" y1="{y+10}" x2="{x+10}" y2="{y-10}" stroke="#1e293b" stroke-width="1.5"/>',
        _terminal(x - 40, y),
        _terminal(x + 40, y),
        _label(x, y, label, 30),
    ]
    return "\n".join(parts)


DRAWERS = {
    "battery": draw_battery,
    "resistor": draw_resistor,
    "led": draw_led,
    "switch": draw_switch,
    "capacitor": draw_capacitor,
    "ground": draw_ground,
    "lamp": draw_lamp,
}


def render_circuit(spec: dict) -> str:
    width = int(spec.get("width", 800))
    height = int(spec.get("height", 400))
    title = str(spec.get("title", "Circuito elettrico"))
    components = spec.get("components", [])
    wires = spec.get("wires", [])

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="{width/2}" y="32" text-anchor="middle" font-family="DejaVu Sans,sans-serif" font-size="20" font-weight="bold" fill="#0f172a">{_esc(title)}</text>',
        '<g id="wires">',
    ]
    for w in wires:
        pts = w.get("points", [])
        parts.append(_wire(pts))
    parts.append('</g>')
    parts.append('<g id="components">')
    for c in components:
        typ = str(c.get("type", "")).lower()
        drawer = DRAWERS.get(typ)
        if drawer is None:
            continue
        x = float(c.get("x", 0))
        y = float(c.get("y", 0))
        label = str(c.get("label", ""))
        if typ == "switch":
            parts.append(drawer(x, y, label, c.get("state", "open")))
        else:
            parts.append(drawer(x, y, label))
    parts.append('</g>')
    parts.append('</svg>')
    return "\n".join(parts) + "\n"


def demo_spec() -> dict:
    return {
        "title": "Circuito LED con interruttore",
        "width": 700,
        "height": 360,
        "components": [
            {"type": "battery", "x": 100, "y": 190, "label": "9V"},
            {"type": "switch", "x": 300, "y": 100, "label": "S1", "state": "closed"},
            {"type": "resistor", "x": 500, "y": 100, "label": "330Ω"},
            {"type": "led", "x": 500, "y": 280, "label": "LED rosso"},
            {"type": "ground", "x": 100, "y": 290, "label": "GND"},
        ],
        "wires": [
            {"points": [[100, 150], [100, 100], [260, 100]]},
            {"points": [[340, 100], [460, 100]]},
            {"points": [[540, 100], [600, 100], [600, 280], [540, 280]]},
            {"points": [[460, 280], [100, 280], [100, 230]]},
        ],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Genera SVG di piccoli circuiti elettrici")
    ap.add_argument("--json", help="file JSON con la specifica circuito")
    ap.add_argument("--out", default="/tmp/circuit.svg", help="file SVG di output")
    ap.add_argument("--demo", action="store_true", help="genera circuito demo")
    args = ap.parse_args(argv)

    if args.json:
        spec = json.loads(Path(args.json).read_text(encoding="utf-8"))
    else:
        spec = demo_spec()

    svg = render_circuit(spec)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(svg, encoding="utf-8")
    print(f"scritto {out} ({len(svg)} byte)")
    return 0


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
