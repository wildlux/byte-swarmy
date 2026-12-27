#!/usr/bin/env python3
"""Solver deterministico per piccoli circuiti elettrici (DC, serie).

Nessuna rete. Matematica applicata (Legge di Ohm / Kirchhoff):
- serie: I = V / R_tot, V_i = I * R_i
- interruttore aperto => circuito aperto (I=0)
- LED: tensione di soglia (default 2.0V) + resistenza interna (default 0)

Uso:
    .venv/bin/python tools/circuit_solver.py --demo
    .venv/bin/python tools/circuit_solver.py --json spec.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


DEFAULTS = {
    "resistor_ohm": 100.0,
    "lamp_ohm": 60.0,
    "led_forward_v": 2.0,
    "led_ohm": 0.0,
    "battery_v": 9.0,
    "wire_ohm": 0.0,
}


def _num(v, default: float) -> float:
    try:
        return float(v)
    except Exception:
        return float(default)


def solve_series(spec: dict) -> dict:
    """Risolvi un piccolo circuito DC (modello serie)."""
    components = list(spec.get("components", []))
    batteries = [c for c in components if c.get("type") == "battery"]
    switches = [c for c in components if c.get("type") == "switch"]
    loads = [c for c in components if c.get("type") in {
        "resistor", "led", "lamp", "capacitor"}]

    warnings: list[str] = []
    if not batteries:
        return {"ok": False, "error": "nessuna batteria nel circuito", "warnings": warnings}

    open_switches = [c for c in switches if str(c.get("state", "open")).lower() != "closed"]
    if open_switches:
        return {
            "ok": True,
            "closed": False,
            "current_a": 0.0,
            "total_voltage_v": sum(_num(b.get("voltage_v", b.get("label_v", DEFAULTS["battery_v"])), DEFAULTS["battery_v"]) for b in batteries),
            "total_resistance_ohm": None,
            "components": [],
            "warnings": warnings + ["interruttore aperto: circuito aperto, corrente 0 A"],
        }

    total_v = 0.0
    for b in batteries:
        # allow label "9V" or voltage_v
        v = b.get("voltage_v")
        if v is None:
            label = str(b.get("label", ""))
            import re
            m = re.search(r"(-?\d+(?:[.,]\d+)?)\s*v", label.lower())
            v = float(m.group(1).replace(",", ".")) if m else DEFAULTS["battery_v"]
        total_v += _num(v, DEFAULTS["battery_v"])

    total_r = 0.0
    led_drop = 0.0
    details = []
    for c in loads:
        typ = c.get("type")
        label = str(c.get("label", typ))
        if typ == "resistor":
            r = _num(c.get("ohm", c.get("resistance_ohm")), _parse_ohm_label(c.get("label"), DEFAULTS["resistor_ohm"]))
            total_r += r
            details.append({"type": typ, "label": label, "ohm": r})
        elif typ == "lamp":
            r = _num(c.get("ohm", c.get("resistance_ohm")), _parse_ohm_label(c.get("label"), DEFAULTS["lamp_ohm"]))
            total_r += r
            details.append({"type": typ, "label": label, "ohm": r})
        elif typ == "led":
            vf = _num(c.get("forward_v"), DEFAULTS["led_forward_v"])
            r = _num(c.get("ohm", c.get("resistance_ohm")), DEFAULTS["led_ohm"])
            led_drop += vf
            total_r += r
            details.append({"type": typ, "label": label, "forward_v": vf, "ohm": r})
        elif typ == "capacitor":
            warnings.append(f"condensatore {label}: modellato come aperto in DC stazionario")
            return {
                "ok": True,
                "closed": False,
                "current_a": 0.0,
                "total_voltage_v": total_v,
                "total_resistance_ohm": None,
                "components": details,
                "warnings": warnings,
            }

    effective_v = total_v - led_drop
    if total_r <= 0:
        if effective_v <= 0:
            return {"ok": True, "closed": True, "current_a": 0.0, "total_voltage_v": total_v,
                    "total_resistance_ohm": 0.0, "components": details,
                    "warnings": warnings + ["tensione efficace <= 0, corrente 0 A"]}
        return {"ok": False, "error": "resistenza totale 0 con tensione positiva (cortocircuito)", "warnings": warnings}

    if effective_v < 0:
        return {"ok": True, "closed": True, "current_a": 0.0, "total_voltage_v": total_v,
                "total_resistance_ohm": total_r, "components": details,
                "warnings": warnings + ["tensione batteria insufficiente per la soglia LED"]}

    current = effective_v / total_r
    for d in details:
        if d["type"] == "led":
            d["voltage_drop_v"] = d.get("forward_v", 0.0) + current * d.get("ohm", 0.0)
            d["power_w"] = current * d["voltage_drop_v"]
        else:
            d["voltage_drop_v"] = current * d.get("ohm", 0.0)
            d["power_w"] = current * d["voltage_drop_v"]

    return {
        "ok": True,
        "closed": True,
        "current_a": current,
        "current_ma": current * 1000.0,
        "total_voltage_v": total_v,
        "effective_voltage_v": effective_v,
        "total_resistance_ohm": total_r,
        "components": details,
        "warnings": warnings,
    }


def _parse_ohm_label(label: object, default: float) -> float:
    import re
    s = str(label or "").lower().replace(",", ".")
    m = re.search(r"(\d+(?:\.\d+)?)\s*k\s*ohm|\bk(\d+(?:\.\d+)?)\b|(\d+(?:\.\d+)?)\s*kω|(\d+(?:\.\d+)?)\s*ω|(\d+(?:\.\d+)?)\s*ohm", s)
    if not m:
        # 330Ω or 1k
        m2 = re.search(r"(\d+(?:\.\d+)?)\s*([k]?)\s*(?:ohm|ω)", s)
        if m2:
            val = float(m2.group(1))
            if m2.group(2) == "k":
                val *= 1000.0
            return val
        return default
    # handle groups
    for i, g in enumerate(m.groups(), 1):
        if g is None:
            continue
        val = float(g)
        # groups that indicate kilo
        if i in (1, 2, 3):
            # check if original matched k
            pass
    # simpler fallback
    m3 = re.search(r"(\d+(?:\.\d+)?)\s*([km]?)\s*(?:ohm|ω)", s)
    if m3:
        val = float(m3.group(1))
        mult = {"k": 1000.0, "m": 0.001, "": 1.0}.get(m3.group(2), 1.0)
        return val * mult
    return default


def format_report(result: dict) -> str:
    if not result.get("ok"):
        return f"ERRORE: {result.get('error', 'sconosciuto')}"
    lines = []
    lines.append(f"Circuito chiuso: {'sì' if result.get('closed') else 'no'}")
    lines.append(f"Tensione totale: {result.get('total_voltage_v', 0):.3g} V")
    if result.get("total_resistance_ohm") is not None:
        lines.append(f"Resistenza totale: {result.get('total_resistance_ohm', 0):.3g} Ω")
    lines.append(f"Corrente: {result.get('current_a', 0):.6g} A ({result.get('current_ma', result.get('current_a', 0)*1000):.3g} mA)")
    for c in result.get("components", []):
        extra = ""
        if "voltage_drop_v" in c:
            extra = f" | Vdrop={c['voltage_drop_v']:.3g}V | P={c.get('power_w',0):.3g}W"
        lines.append(f"- {c.get('type')}: {c.get('label','')} ({c.get('ohm',0):.3g}Ω){extra}")
    for w in result.get("warnings", []):
        lines.append(f"⚠ {w}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", help="spec JSON circuito")
    ap.add_argument("--demo", action="store_true")
    args = ap.parse_args(argv)
    if args.json:
        spec = json.loads(Path(args.json).read_text(encoding="utf-8"))
    else:
        from tools.circuit_svg import demo_spec
        spec = demo_spec()
    res = solve_series(spec)
    print(format_report(res))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
