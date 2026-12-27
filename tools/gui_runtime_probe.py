#!/usr/bin/env python3
"""Runtime GUI probe: screenshot PNG + SVG layout + widget metrics + OCR.
Uso offscreen per testare schermate senza vederne pixel in chat. Produce,
per ogni stato:
- `<name>.png`         bitmap reale da `QWidget.grab()`
- `<name>.layout.svg`  schema SVG vettoriale ricostruito da geometrie/widget Qt
- `<name>.svg`         SVG con bitmap embedded (base64; non è tracing vettoriale)
- `<name>.json`        metriche complete: sizeHint/min/max, layout, scroll...
- `<name>.ocr.txt`     OCR opzionale con `tesseract`, se installato
Scenari: `simple`, `plancia`, `control-center`, `clarification`.
Zero LLM; non modifica file repo. Utile per test runtime dopo modifiche GUI.
Per renderizzare SVG serve `inkscape` o renderer esterno. Conversione
bitmap→SVG automatica non inclusa: non preserva affidabilmente testo/leggibilità;
il layout SVG invece è vettoriale nativo.
"""
from __future__ import annotations
import argparse
import base64
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as _xml_escape
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _margins(obj) -> list[int]:
    try:
        m = obj.contentsMargins()
        return [m.left(), m.top(), m.right(), m.bottom()]
    except Exception:
        return []


def _size_policy(obj) -> dict:
    try:
        policy = obj.sizePolicy()
        return {
            "horizontal": getattr(policy.horizontalPolicy(), "name", None)
            or str(policy.horizontalPolicy()),
            "vertical": getattr(policy.verticalPolicy(), "name", None)
            or str(policy.verticalPolicy()),
            "horizontal_stretch": policy.horizontalStretch(),
            "vertical_stretch": policy.verticalStretch(),
            "height_for_width": policy.hasHeightForWidth(),
        }
    except Exception:
        return {}


def _rect_for(root, widget) -> list[int]:
    try:
        from PyQt6.QtCore import QPoint
        point = widget.mapTo(root, QPoint(0, 0))
        rect = widget.rect()
        return [int(point.x()), int(point.y()), int(rect.width()), int(rect.height())]
    except Exception:
        return [0, 0, 0, 0]


def _widget_text(widget) -> str:
    for attr in ("text", "title", "windowTitle", "placeholderText", "toolTip"):
        try:
            value = getattr(widget, attr)
            value = value() if callable(value) else value
            if value:
                return str(value)
        except Exception:
            pass
    try:
        if hasattr(widget, "currentText") and widget.currentText():
            return str(widget.currentText())
    except Exception:
        pass
    return ""


def _layout_info(layout) -> dict | None:
    if layout is None:
        return None
    info: dict[str, Any] = {
        "type": type(layout).__name__,
        "spacing": layout.spacing(),
        "margins": _margins(layout),
    }
    for name in ("rowCount", "columnCount", "count"):
        try:
            value = getattr(layout, name)
            info[name] = value() if callable(value) else value
        except Exception:
            pass
    for name in ("orientation",):
        try:
            value = getattr(layout, name)()
            info[name] = getattr(value, "name", None) or str(value)
        except Exception:
            pass
    try:
        if type(layout).__name__ == "QGridLayout":
            info["column_stretch"] = [
                layout.columnStretch(i) for i in range(layout.columnCount())]
            info["row_stretch"] = [
                layout.rowStretch(i) for i in range(layout.rowCount())]
    except Exception:
        pass
    return info


def widget_snapshot(root, widget, *, depth: int = 0,
                    max_depth: int = 30, parent_path: str = "") -> list[dict]:
    """Albero widget con geometrie/min/max/sizeHint/layout/scrollbars."""
    name = widget.objectName() or type(widget).__name__
    path = f"{parent_path}/{name}" if parent_path else name
    x, y, w, h = _rect_for(root, widget)
    min_w = widget.minimumWidth()
    max_w = widget.maximumWidth()
    min_h = widget.minimumHeight()
    max_h = widget.maximumHeight()
    hint = widget.sizeHint()
    try:
        minimum_hint = widget.minimumSizeHint()
        minimum_hint_size = [minimum_hint.width(), minimum_hint.height()]
    except Exception:
        minimum_hint_size = []
    scrollbars = {}
    for attr in ("horizontalScrollBarPolicy", "verticalScrollBarPolicy"):
        try:
            value = getattr(widget, attr)()
            scrollbars[attr] = getattr(value, "name", None) or str(value)
        except Exception:
            pass
    word_wrap = None
    try:
        if hasattr(widget, "wordWrap"):
            word_wrap = bool(widget.wordWrap())
    except Exception:
        pass
    node = {
        "path": path,
        "type": type(widget).__name__,
        "class": type(widget).__name__,
        "objectName": widget.objectName(),
        "text": _widget_text(widget),
        "visible": bool(widget.isVisible()),
        "enabled": bool(widget.isEnabled()),
        "rect": {"x": x, "y": y, "width": w, "height": h},
        "width": w,
        "height": h,
        "minimumWidth": min_w,
        "maximumWidth": max_w,
        "minimumHeight": min_h,
        "maximumHeight": max_h,
        "minimumWidth_lte_maximumWidth": min_w <= max_w,
        "minimumHeight_lte_maximumHeight": min_h <= max_h,
        "sizeHint": [hint.width(), hint.height()],
        "minimumSizeHint": minimum_hint_size,
        "sizePolicy": _size_policy(widget),
        "wordWrap": word_wrap,
        "scrollbars": scrollbars,
        "layout": _layout_info(widget.layout()) if hasattr(widget, "layout") else None,
    }
    rows: list[dict] = [node]
    if depth >= max_depth:
        return rows
    try:
        children = [c for c in widget.children()
                    if hasattr(c, "isVisible")]
    except Exception:
        children = []
    for child in children:
        rows.extend(widget_snapshot(root, child, depth=depth + 1,
                                    max_depth=max_depth, parent_path=path))
    return rows


def _svg_layout(widgets: list[dict], *, width: int, height: int,
                title: str = "GUI layout") -> str:
    """SVG ricostruito da geometrie Qt (non è screenshot bitmap)."""
    safe_title = _xml_escape(title)
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        f"<title>{safe_title}</title>",
        '<rect width="100%" height="100%" fill="white"/>',
    ]
    visible = [w for w in widgets if w.get("visible") and w["rect"]["width"] > 0 and w["rect"]["height"] > 0]
    palette = ["#dbeafe", "#dcfce7", "#fef3c7", "#f3e8ff", "#ffe4e6", "#e0f2fe"]
    for i, widget in enumerate(visible):
        rect = widget["rect"]
        x, y, w, h = (rect["x"], rect["y"], rect["width"], rect["height"])
        label = widget.get("objectName") or widget.get("type") or "widget"
        text = widget.get("text") or ""
        kind = widget.get("type") or ""
        short = (f"{kind} {label}" + (f" — {text[:48]}" if text else ""))[:90]
        color = palette[i % len(palette)]
        lines.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" '
            f'fill="none" stroke="#334155" stroke-width="0.5" '
            f'data-type="{_xml_escape(kind)}" data-name="{_xml_escape(str(label))}"/>'
        )
        lines.append(
            f'<rect x="{x + 1}" y="{y + 1}" width="{max(0, w - 2)}" '
            f'height="11" fill="{color}" opacity="0.85"/>'
        )
        lines.append(
            f'<text x="{x + 4}" y="{y + 9}" font-size="8" '
            f'font-family="monospace" fill="#0f172a">{_xml_escape(short)}</text>'
        )
    lines.append("</svg>")
    return "\n".join(lines)


def _svg_embedded_bitmap(png_path: Path, *, width: int, height: int,
                         title: str = "GUI screenshot") -> str:
    data = base64.b64encode(png_path.read_bytes()).decode("ascii")
    safe_title = _xml_escape(title)
    return "\n".join([
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        f"<title>{safe_title}</title>",
        f'<image width="{width}" height="{height}" preserveAspectRatio="none" href="data:image/png;base64,{data}"/>',
        "</svg>",
    ])


def _ocr(png_path: Path, out_path: Path) -> str | None:
    exe = shutil.which("tesseract")
    if not exe:
        return None
    try:
        proc = subprocess.run(
            [exe, str(png_path), "stdout"],
            check=False, capture_output=True, text=True, timeout=30,
        )
        text = proc.stdout or ""
    except Exception as exc:
        text = f"OCR error: {exc}"
    out_path.write_text(text, encoding="utf-8")
    return str(out_path)


def capture_state(root, out_dir: Path, *, name: str = "state",
                  width: int | None = None, height: int | None = None,
                  zoom: int | None = None, max_depth: int = 30,
                  ocr: bool = False, process_events: bool = True) -> dict:
    """Cattura screenshot + SVG + albero Qt di `root`."""
    app = _app()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if width is not None and height is not None:
        root.resize(int(width), int(height))
    root.show()
    if process_events:
        # Stabilizza layout + ridisegno: un singolo processEvents non
        # basta (i QLabel dentro le scroll area venivano grabati con il
        # testo non ancora ridisegnato → screenshot incoerente col JSON).
        for _ in range(10):
            app.processEvents()
        root.repaint()
        for _ in range(3):
            app.processEvents()
    if zoom is not None and hasattr(root, "_apply_zoom"):
        root._apply_zoom(int(zoom))
        app.processEvents()
    width = int(width or root.width() or 1450)
    height = int(height or root.height() or 900)
    safe_name = name.replace("/", "_").replace(" ", "_")
    pixmap = root.grab()
    png_path = out_dir / f"{safe_name}.png"
    svg_layout_path = out_dir / f"{safe_name}.layout.svg"
    svg_bitmap_path = out_dir / f"{safe_name}.svg"
    json_path = out_dir / f"{safe_name}.json"
    if not pixmap.save(str(png_path), "PNG"):
        raise RuntimeError(f"QPixmap.save failed: {png_path}")
    widgets = widget_snapshot(root, root, max_depth=max_depth)
    actual_width = int(root.width())
    actual_height = int(root.height())
    root_name = root.objectName() or type(root).__name__
    title = f"{root_name} {actual_width}x{actual_height} zoom={zoom or 100}"
    svg_layout_path.write_text(
        _svg_layout(widgets, width=actual_width, height=actual_height, title=title),
        encoding="utf-8",
    )
    svg_bitmap_path.write_text(
        _svg_embedded_bitmap(png_path, width=actual_width, height=actual_height, title=title),
        encoding="utf-8",
    )
    minimum_violations = [
        {"path": w["path"], "kind": "width",
         "minimum": w["minimumWidth"], "maximum": w["maximumWidth"]}
        for w in widgets if not w["minimumWidth_lte_maximumWidth"]
    ] + [
        {"path": w["path"], "kind": "height",
         "minimum": w["minimumHeight"], "maximum": w["maximumHeight"]}
        for w in widgets if not w["minimumHeight_lte_maximumHeight"]
    ]
    size_hint_overflows = [
        {"path": w["path"], "axis": "width", "allocated": w["width"],
         "sizeHint": w["sizeHint"][0]}
        for w in widgets if w["visible"] and w["width"] > 0 and w["sizeHint"][0] > w["width"]
    ] + [
        {"path": w["path"], "axis": "height", "allocated": w["height"],
         "sizeHint": w["sizeHint"][1]}
        for w in widgets if w["visible"] and w["height"] > 0 and w["sizeHint"][1] > w["height"]
    ]
    payload = {
        "name": safe_name,
        "component": root_name,
        "requested": {"width": width, "height": height, "zoom": zoom},
        "actual": {"width": actual_width, "height": actual_height},
        "widget_count": len(widgets),
        "widgets": widgets,
        "window_metrics": {
            "minimumWidth": root.minimumWidth(),
            "maximumWidth": root.maximumWidth(),
            "minimumHeight": root.minimumHeight(),
            "maximumHeight": root.maximumHeight(),
            "sizeHint": [root.sizeHint().width(), root.sizeHint().height()],
            "minimumSizeHint": [root.minimumSizeHint().width(), root.minimumSizeHint().height()],
        },
        "checks": {
            "minimumWidth_lte_maximumWidth": root.minimumWidth() <= root.maximumWidth(),
            "minimumHeight_lte_maximumHeight": root.minimumHeight() <= root.maximumHeight(),
            "minimum_violations": minimum_violations,
            "size_hint_overflows": size_hint_overflows,
            "size_hint_overflow_count": len(size_hint_overflows),
        },
        "artifacts": {
            "png": str(png_path),
            "svg_layout": str(svg_layout_path),
            "svg_bitmap": str(svg_bitmap_path),
            "json": str(json_path),
        },
    }
    ocr_path = None
    if ocr:
        ocr_path = _ocr(png_path, out_dir / f"{safe_name}.ocr.txt")
        payload["artifacts"]["ocr"] = ocr_path
        payload["ocr_available"] = shutil.which("tesseract") is not None
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload
_QT_APP = None


def _app():
    global _QT_APP
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtWidgets import QApplication
    if _QT_APP is None:
        _QT_APP = QApplication.instance() or QApplication([])
        _QT_APP.setStyle("Fusion")
    return _QT_APP


def probe_simple(out_dir: Path, *, width: int = 1450, height: int = 900,
                 ocr: bool = False) -> dict:
    from PyQt6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget
    _app()
    root = QWidget(); root.setObjectName("simple_root")
    lay = QVBoxLayout(root)
    label = QLabel("Esempio GUI"); label.setObjectName("example_label"); lay.addWidget(label)
    button = QPushButton("Conferma"); button.setObjectName("confirm_button"); lay.addWidget(button)
    name = f"simple_w{width}_h{height}"
    return capture_state(root, out_dir, name=name, width=width, height=height, ocr=ocr)


def probe_plancia(out_dir: Path, *, width: int = 1450, height: int = 900,
                  zoom: int | None = None, ocr: bool = False) -> dict:
    from PyQt6.QtWidgets import QVBoxLayout, QWidget
    from GUI.panels import build_plancia_categories
    _app()
    root = QWidget(); root.setObjectName("plancia_root")
    lay = QVBoxLayout(root); lay.setContentsMargins(0, 0, 0, 0)
    tabs, _cards, _cats = build_plancia_categories(lambda _key: None)
    tabs.setObjectName("plancia_tabs"); lay.addWidget(tabs)
    name = (f"plancia_w{width}_h{height}" +
            (f"_z{zoom}" if zoom else ""))
    return capture_state(root, out_dir, name=name, width=width, height=height,
                         zoom=zoom, ocr=ocr)


_APP_STATE_MISSING = object()


def _snapshot_app_state(app) -> dict:
    """Salva lo stato globale QApplication toccato da ControlCenter/zoom."""
    widget_styles = []
    try:
        for widget in app.allWidgets():
            try:
                widget_styles.append((widget, widget.styleSheet()))
            except Exception:
                pass
    except Exception:
        pass
    # Il probe usa stato zoom proprio: non mutare flag/cache del chiamante.
    app_attrs = {}
    for name in ("_zoom_base_styles", "_bsw_zoom_active"):
        value = getattr(app, name, _APP_STATE_MISSING)
        app_attrs[name] = value
        if value is not _APP_STATE_MISSING:
            try:
                delattr(app, name)
            except Exception:
                pass
    return {
        "font": app.font(),
        "style_sheet": app.styleSheet(),
        "palette": app.palette(),
        "app_attrs": app_attrs,
        "widget_styles": widget_styles,
    }


def _restore_app_state(app, state: dict) -> None:
    """Ripristina font, QSS, palette, cache zoom e stili dei widget esistenti."""
    for widget, ss in state.get("widget_styles", []):
        try:
            if widget.styleSheet() != ss:
                widget.setStyleSheet(ss)
        except Exception:
            pass
    try:
        app.setFont(state["font"])
    except Exception:
        pass
    try:
        app.setStyleSheet(state["style_sheet"])
    except Exception:
        pass
    try:
        app.setPalette(state["palette"])
    except Exception:
        pass
    for name, value in state.get("app_attrs", {}).items():
        if value is _APP_STATE_MISSING:
            try:
                delattr(app, name)
            except Exception:
                pass
        else:
            try:
                setattr(app, name, value)
            except Exception:
                pass


def probe_control_center(out_dir: Path, *, width: int = 1450, height: int = 900,
                         zoom: int | None = None, ocr: bool = False) -> dict:
    from GUI.control_center import ControlCenter
    app = _app()
    state = _snapshot_app_state(app)
    window = None
    name = (f"control_center_w{width}_h{height}" +
            (f"_z{zoom}" if zoom else ""))
    try:
        window = ControlCenter()
        window.setObjectName("control_center")
        return capture_state(window, out_dir, name=name, width=width,
                             height=height, zoom=zoom, ocr=ocr)
    finally:
        guard = None
        if window is not None:
            try:
                guard = getattr(window, "wheel_guard", None)
            except Exception:
                guard = None
            try:
                window.close()
                app.processEvents()
            except Exception:
                pass
        if guard is not None:
            try:
                app.removeEventFilter(guard)
            except Exception:
                pass
        _restore_app_state(app, state)


def probe_clarification(out_dir: Path, *, width: int = 500, height: int = 500,
                        ocr: bool = False) -> dict:
    from CORE.clarifier import Question
    from GUI.clarification_dialog import ClarificationDialog
    _app()
    questions = [Question(
        id="Q1",
        text="Quale architettura/framework vuoi usare?",
        options=["Mantieni l'attuale", "MVC", "Microservizi", "Monolite modulare"],
    )]
    dlg = ClarificationDialog(questions)
    root = dlg._dialog
    root.setObjectName("clarification_dialog")
    name = f"clarification_w{width}_h{height}"
    return capture_state(root, out_dir, name=name, width=width,
                         height=height, ocr=ocr)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--component", choices=["simple", "plancia", "control-center", "clarification"], default="control-center")
    parser.add_argument("--out", type=Path, default=Path("/tmp/opencode/gui_runtime_probe"))
    parser.add_argument("--widths", default="800,1100,1450,1920", help="comma list")
    parser.add_argument("--height", type=int, default=900)
    parser.add_argument("--zooms", default="", help="comma list, e.g. 100,170,200 (control-center/plancia)")
    parser.add_argument("--ocr", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    _app()
    results: list[dict] = []
    widths = [int(x.strip()) for x in args.widths.split(",") if x.strip()]
    zooms = [int(x.strip()) for x in args.zooms.split(",") if x.strip()] or [None]
    for width in widths:
        if args.component == "simple":
            results.append(probe_simple(args.out, width=width, height=args.height, ocr=args.ocr))
        elif args.component == "plancia":
            for zoom in zooms:
                results.append(probe_plancia(args.out, width=width, height=args.height, zoom=zoom, ocr=args.ocr))
        elif args.component == "control-center":
            for zoom in zooms:
                results.append(probe_control_center(args.out, width=width, height=args.height, zoom=zoom, ocr=args.ocr))
        elif args.component == "clarification":
            results.append(probe_clarification(args.out, width=width, height=args.height, ocr=args.ocr))
    summary = {"count": len(results), "out": str(args.out), "results": results}
    if args.json:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    else:
        print(f"Catturati {len(results)} stati in {args.out}")
        for result in results:
            checks = result.get("checks", {})
            print(f"- {result['name']}: {result['actual']['width']}x{result['actual']['height']}; "
                  f"widgets={result['widget_count']}; "
                  f"min_violations={len(checks.get('minimum_violations', []))}; "
                  f"size_hint_overflow={checks.get('size_hint_overflow_count', 0)}")
            print(f"  png={result['artifacts']['png']}")
            print(f"  svg_layout={result['artifacts']['svg_layout']}")
            print(f"  svg_bitmap={result['artifacts']['svg_bitmap']}")
            print(f"  json={result['artifacts']['json']}")
    return 0
if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
