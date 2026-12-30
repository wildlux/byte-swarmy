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
