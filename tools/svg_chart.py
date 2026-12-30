#!/usr/bin/env python3
"""Genera grafici SVG semplici da dati JSON (bar/line)."""
from __future__ import annotations

import json
from pathlib import Path


def render_chart_svg(spec: dict, width: int = 720, height: int = 360) -> str:
    kind = str(spec.get("type", "bar")).lower()
    title = str(spec.get("title", "Chart"))
    labels = [str(x) for x in (spec.get("labels") or [])]
    values = spec.get("values") or []
    try:
        vals = [float(v) for v in values]
    except Exception:
        vals = []
    if not labels or not vals:
        labels = labels or ["A", "B", "C"]
        vals = vals or [1, 2, 3]
    n = min(len(labels), len(vals))
    labels, vals = labels[:n], vals[:n]
    vmax = max(vals) or 1.0
    vmin = min(0.0, min(vals))
    span = (vmax - vmin) or 1.0

    pad_l, pad_r, pad_t, pad_b = 60, 30, 50, 60
    iw, ih = width - pad_l - pad_r, height - pad_t - pad_b
    def x(i):
        return pad_l + (i + 0.5) * (iw / max(1, n))
    def y(v):
        return pad_t + ih - ((v - vmin) / span) * ih

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        f'<rect x="0" y="0" width="{width}" height="{height}" fill="#0f172a" rx="12"/>',
        f'<text x="{width/2}" y="30" text-anchor="middle" fill="#e5eefb" font-size="18" font-family="Arial">{_esc(title)}</text>',
        f'<line x1="{pad_l}" y1="{pad_t}" x2="{pad_l}" y2="{pad_t+ih}" stroke="#64748b"/>',
        f'<line x1="{pad_l}" y1="{pad_t+ih}" x2="{pad_l+iw}" y2="{pad_t+ih}" stroke="#64748b"/>',
    ]

    if kind == "line":
        pts = " ".join(f"{x(i):.1f},{y(vals[i]):.1f}" for i in range(n))
        parts.append(f'<polyline fill="none" stroke="#60a5fa" stroke-width="3" points="{pts}"/>')
        for i in range(n):
            parts.append(f'<circle cx="{x(i):.1f}" cy="{y(vals[i]):.1f}" r="4" fill="#93c5fd"/>')
        for i in range(n):
            parts.append(f'<text x="{x(i):.1f}" y="{pad_t+ih+22}" text-anchor="middle" fill="#cbd5e1" font-size="11" font-family="Arial">{_esc(labels[i][:12])}</text>')
    elif kind == "pie":
        import math
        cx, cy, r = width*0.38, pad_t + ih/2 + 10, min(iw, ih)*0.42
        total = sum(v for v in vals if v > 0) or 1.0
        colors = ["#60a5fa","#34d399","#fbbf24","#f87171","#a78bfa","#22d3ee","#fb7185","#94a3b8"]
        ang = -math.pi/2
        for i in range(n):
            v = max(0.0, vals[i])
            a2 = ang + 2*math.pi*(v/total)
            x1,y1 = cx + r*math.cos(ang), cy + r*math.sin(ang)
            x2,y2 = cx + r*math.cos(a2), cy + r*math.sin(a2)
            large = 1 if (a2-ang) > math.pi else 0
            if n == 1:
                parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{colors[i%len(colors)]}"/>')
            else:
                parts.append(f'<path d="M {cx:.1f},{cy:.1f} L {x1:.1f},{y1:.1f} A {r:.1f},{r:.1f} 0 {large} 1 {x2:.1f},{y2:.1f} Z" fill="{colors[i%len(colors)]}" stroke="#0f172a" stroke-width="2"/>')
            lx = width*0.68; ly = pad_t + 20 + i*22
            parts.append(f'<rect x="{lx:.0f}" y="{ly-10:.0f}" width="12" height="12" fill="{colors[i%len(colors)]}" rx="2"/>')
            pct = (v/total*100)
            parts.append(f'<text x="{lx+18:.0f}" y="{ly:.0f}" fill="#e5eefb" font-size="12" font-family="Arial">{_esc(labels[i][:14])}: {v:g} ({pct:.1f}%)</text>')
            ang = a2
    elif kind in {"hist", "histogram"}:
        bins = int(spec.get("bins") or min(10, max(3, n)))
        data = vals[:]
        lo, hi = min(data), max(data)
        if hi == lo: hi = lo + 1.0
        step = (hi-lo)/bins
        counts = [0]*bins
        for v in data:
            idx = min(bins-1, int((v-lo)/step))
            counts[idx] += 1
        labels = [f"{lo+i*step:g}-{lo+(i+1)*step:g}" for i in range(bins)]
        vals = [float(c) for c in counts]
        n = bins; vmax=max(vals) or 1.0; vmin=0.0; span=vmax or 1.0
        def xh(i): return pad_l + (i + 0.5) * (iw / max(1, n))
        def yh(v): return pad_t + ih - ((v - vmin) / span) * ih
        bw = (iw / max(1, n)) * 0.85
        for i in range(n):
            xv = xh(i) - bw/2
            yv = yh(vals[i]); y0 = yh(0); h = abs(y0-yv)
            parts.append(f'<rect x="{xv:.1f}" y="{min(yv,y0):.1f}" width="{bw:.1f}" height="{h:.1f}" fill="#f59e0b" rx="2"/>')
            parts.append(f'<text x="{xh(i):.1f}" y="{min(yv,y0)-6:.1f}" text-anchor="middle" fill="#e5eefb" font-size="10" font-family="Arial">{int(vals[i])}</text>')
            parts.append(f'<text x="{xh(i):.1f}" y="{pad_t+ih+22}" text-anchor="middle" fill="#cbd5e1" font-size="9" font-family="Arial">{_esc(labels[i][:10])}</text>')
    else:
        bw = (iw / max(1, n)) * 0.6
        for i in range(n):
            xv = x(i) - bw/2
            yv = y(max(0, vals[i]))
            y0 = y(min(0, vals[i]))
            h = abs(y0 - yv)
            parts.append(f'<rect x="{xv:.1f}" y="{min(yv,y0):.1f}" width="{bw:.1f}" height="{h:.1f}" fill="#34d399" rx="4"/>')
            parts.append(f'<text x="{x(i):.1f}" y="{min(yv,y0)-6:.1f}" text-anchor="middle" fill="#e5eefb" font-size="11" font-family="Arial">{vals[i]:g}</text>')
        for i in range(n):
            parts.append(f'<text x="{x(i):.1f}" y="{pad_t+ih+22}" text-anchor="middle" fill="#cbd5e1" font-size="11" font-family="Arial">{_esc(labels[i][:12])}</text>')

    parts.append('</svg>')
    return "\n".join(parts)


def _esc(s: str) -> str:
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True, help="JSON spec or @file.json")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    raw = args.spec
    if raw.startswith("@"):
        raw = Path(raw[1:]).read_text(encoding="utf-8")
    spec = json.loads(raw)
    out = Path(args.out)
    out.write_text(render_chart_svg(spec), encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
