---
name: circuit-lab
description: Skill per creare piccoli circuiti elettrici funzionanti e stamparli in SVG, con matematica applicata (Ohm/Kirchhoff). Usa quando l'utente chiede circuiti elettrici, LED, resistenze, batterie, simulazione o schemi elettrici in SVG.
---

# Circuit Lab — circuiti elettrici piccoli (funzionanti) + SVG

## Scopo
- Progettare piccoli circuiti DC (serie) funzionanti.
- Calcolare corrente/tensioni/potenze con matematica applicata (Legge di Ohm, Kirchhoff).
- Generare SVG stampabile/apribile (Inkscape/Krita).

## Tool / script
- `tools/circuit_svg.py` — genera SVG da spec JSON.
- `tools/circuit_solver.py` — risolve circuito DC serie (corrente, cadute di tensione, potenza).

## Workflow
1. Definisci spec JSON (battery, resistor, led, switch, ground, wires).
2. Risolvi con il solver (verifica che il circuito sia funzionante).
3. Genera SVG.

## Comandi
```bash
.venv/bin/python tools/circuit_solver.py --demo
.venv/bin/python tools/circuit_svg.py --demo --out /tmp/circuit.svg
.venv/bin/python tools/circuit_solver.py --json spec.json
.venv/bin/python tools/circuit_svg.py --json spec.json --out /tmp/circuit.svg
```

## Regole
- Se l'interruttore è aperto il circuito non è chiuso: corrente = 0.
- LED ha tensione di soglia (`forward_v`, default 2V).
- Usare resistenza per limitare corrente LED (es. 330Ω con 9V).
- Risultati numerici devono venire dal solver (non inventare).
