"""Tests for tools.gui_runtime_probe — offscreen Qt screenshots + SVG + JSON.
Offline/deterministico: nessun LLM, nessuna rete, nessun renderer esterno
richiesto tranne test OCR mockato. Utile per verificare runtime GUI in
secondo momento senza visioni modello.
"""
from __future__ import annotations
import base64
import json
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tools.gui_runtime_probe as grp  # noqa: E402


def _app():
    app = grp._app()
    app.processEvents()
    return app


def test_capture_state_writes_png_svg_json_and_metrics(tmp_path: Path):
    from PyQt6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget
    app = _app()
    root = QWidget(); root.setObjectName("sample_root")
    lay = QVBoxLayout(root)
    label = QLabel("Esempio GUI"); label.setObjectName("example_label")
    button = QPushButton("Conferma"); button.setObjectName("confirm_button")
    lay.addWidget(label); lay.addWidget(button)
    result = grp.capture_state(root, tmp_path, name="sample",
                               width=800, height=600)
    png_path = tmp_path / "sample.png"
    svg_layout_path = tmp_path / "sample.layout.svg"
    svg_bitmap_path = tmp_path / "sample.svg"
    json_path = tmp_path / "sample.json"
    assert png_path.exists()
    assert svg_layout_path.exists()
    assert svg_bitmap_path.exists()
    assert json_path.exists()
    png = png_path.read_bytes()
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(png) > 100
    layout_svg = svg_layout_path.read_text(encoding="utf-8")
    bitmap_svg = svg_bitmap_path.read_text(encoding="utf-8")
    assert ET.fromstring(layout_svg).tag.endswith("svg")
    assert ET.fromstring(bitmap_svg).tag.endswith("svg")
    assert "Esempio GUI" in layout_svg
    assert "Conferma" in layout_svg
    assert base64.b64encode(png).decode("ascii") in bitmap_svg
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload == result
    assert payload["actual"] == {"width": 800, "height": 600}
    assert payload["widget_count"] >= 3
    assert payload["checks"]["minimum_violations"] == []
    assert payload["checks"]["minimumWidth_lte_maximumWidth"] is True
    assert isinstance(payload["checks"]["size_hint_overflows"], list)
    assert payload["checks"]["size_hint_overflow_count"] == len(
        payload["checks"]["size_hint_overflows"])
    assert isinstance(payload["checks"]["size_hint_overflow_count"], int)
    assert payload["artifacts"]["png"] == str(png_path)
    assert payload["artifacts"]["svg_layout"] == str(svg_layout_path)
    assert payload["artifacts"]["svg_bitmap"] == str(svg_bitmap_path)
    assert payload["artifacts"]["json"] == str(json_path)
    widget_paths = {w["path"] for w in payload["widgets"]}
    assert any(p.endswith("example_label") for p in widget_paths)
    assert any(p.endswith("confirm_button") for p in widget_paths)
    assert all(w["minimumWidth_lte_maximumWidth"] for w in payload["widgets"])
    root.close()
    app.processEvents()


def test_svg_layout_is_xml_and_escapes_text_and_title():
    svg = grp._svg_layout([
        {
            "path": "root/a", "type": "QLabel", "objectName": "a&b",
            "text": "A < B & C > D", "visible": True, "enabled": True,
            "rect": {"x": 1, "y": 2, "width": 30, "height": 12},
            "minimumWidth": 0, "maximumWidth": 100,
            "sizeHint": [30, 12], "sizePolicy": {}, "wordWrap": False,
            "scrollbars": {}, "layout": None,
        }
    ], width=800, height=600, title="A < B & C")
    root = ET.fromstring(svg)
    chunks = list(root.itertext())
    assert root.attrib["width"] == "800"
    assert root.attrib["height"] == "600"
    assert any("A < B & C > D" in chunk for chunk in chunks)
    assert any("A < B & C" in chunk for chunk in chunks)


def test_probe_simple_outputs_unique_names_per_width_and_height(tmp_path: Path):
    first = grp.probe_simple(tmp_path, width=800, height=600)
    second = grp.probe_simple(tmp_path, width=1100, height=600)
    third = grp.probe_simple(tmp_path, width=800, height=700)
    assert first["name"] == "simple_w800_h600"
    assert second["name"] == "simple_w1100_h600"
    assert third["name"] == "simple_w800_h700"
    for result in (first, second, third):
        for key in ("png", "svg_layout", "svg_bitmap", "json"):
            assert Path(result["artifacts"][key]).exists()


def test_probe_plancia_runtime_widths_svg_json_and_checks(tmp_path: Path):
    widths = [800, 1100, 1450, 1920]
    results = [grp.probe_plancia(tmp_path, width=w, height=900)
               for w in widths]
    assert len(results) == len(widths)
    assert len({r["name"] for r in results}) == len(widths)
    for result, width in zip(results, widths):
        assert result["actual"] == {"width": width, "height": 900}
        assert result["widget_count"] > 0
        assert result["checks"]["minimum_violations"] == []
        assert isinstance(result["checks"]["size_hint_overflows"], list)
        assert result["checks"]["size_hint_overflow_count"] == len(
            result["checks"]["size_hint_overflows"])
        svg_layout = Path(result["artifacts"]["svg_layout"]).read_text(encoding="utf-8")
        assert "plancia_tabs" in svg_layout
        assert Path(result["artifacts"]["png"]).exists()
        assert Path(result["artifacts"]["svg_bitmap"]).exists()


def test_probe_plancia_zoom_outputs_checks(tmp_path: Path):
    result = grp.probe_plancia(tmp_path, width=1450, height=900, zoom=170)
    assert result["name"].endswith("_z170")
    checks = result["checks"]
    assert checks["minimum_violations"] == []
    assert checks["minimumWidth_lte_maximumWidth"] is True
    assert checks["size_hint_overflow_count"] == len(checks["size_hint_overflows"])
    assert Path(result["artifacts"]["json"]).exists()


def test_probe_clarification_runtime_and_unique_names(tmp_path: Path):
    first = grp.probe_clarification(tmp_path, width=500, height=500)
    second = grp.probe_clarification(tmp_path, width=800, height=500)
    assert first["name"] == "clarification_w500_h500"
    assert second["name"] == "clarification_w800_h500"
    assert first["widget_count"] >= 1
    for result in (first, second):
        assert Path(result["artifacts"]["png"]).exists()
        assert Path(result["artifacts"]["svg_layout"]).exists()
        assert Path(result["artifacts"]["svg_bitmap"]).exists()


def test_probe_control_center_runtime_and_zoom_metrics(tmp_path: Path):
    result = grp.probe_control_center(tmp_path, width=1450, height=900, zoom=170)
    checks = result["checks"]
    assert result["component"] == "control_center"
    assert result["requested"]["zoom"] == 170
    assert result["widget_count"] > 0
    assert isinstance(checks["minimum_violations"], list)
    assert isinstance(checks["size_hint_overflows"], list)
    assert checks["size_hint_overflow_count"] == len(checks["size_hint_overflows"])
    assert checks["minimumWidth_lte_maximumWidth"] is True
    # Regression: il conflitto sidebar (min 510 > max 500 a zoom 170%) è
    # stato rimosso da 70b9988 (formula drawer 300→260). Il probe deve
    # confermare che NON torna, invece di pretendere la violazione.
    assert not any(
        v["kind"] == "width"
        and v["path"].endswith("file_tree_drawer")
        for v in checks["minimum_violations"]
    ), "conflitto min/max file_tree_drawer tornato (vedi 70b9988)"


def test_probe_control_center_restores_global_app_state(tmp_path: Path):
    """Il probe non deve lasciare zoom/font/QSS/cache al chiamante.

    Regression: dopo probe_control_center(zoom=170) i test GUI successivi
    ereditavano font e cache zoom (zone bianche in test_user_workflow).
    """
    from PyQt6.QtWidgets import QLabel

    app = _app()
    other = QLabel("widget persistente")
    other.setObjectName("probe_state_sentinel")
    other.setStyleSheet("QLabel { font-size: 12px; color: #123456; }")
    other.show()
    app.processEvents()
    missing = object()
    before = {
        "font": app.font().pointSize(),
        "style_sheet": app.styleSheet(),
        "palette": app.palette().color(app.palette().ColorRole.Window),
        "zoom_flag": getattr(app, "_bsw_zoom_active", missing),
    }
    try:
        grp.probe_control_center(tmp_path, width=1450, height=900, zoom=170)
        assert app.font().pointSize() == before["font"]
        assert app.styleSheet() == before["style_sheet"]
        assert app.palette().color(app.palette().ColorRole.Window) == before["palette"]
        if before["zoom_flag"] is missing:
            assert not hasattr(app, "_bsw_zoom_active")
        else:
            assert getattr(app, "_bsw_zoom_active") is before["zoom_flag"]
        assert other.styleSheet() == "QLabel { font-size: 12px; color: #123456; }"
    finally:
        other.close()
        app.processEvents()


def test_ocr_optional_uses_tesseract_stdout_and_writes_file(tmp_path: Path, monkeypatch):
    png_path = tmp_path / "shot.png"; png_path.write_bytes(b"png")
    out_path = tmp_path / "shot.ocr.txt"
    called = {}

    def fake_run(cmd, check, capture_output, text, timeout):
        called["cmd"] = cmd
        called["check"] = check
        called["capture_output"] = capture_output
        called["text"] = text
        called["timeout"] = timeout
        return SimpleNamespace(stdout="Esempio GUI\nConferma\n", stderr="")
    monkeypatch.setattr(grp.shutil, "which", lambda exe: "/usr/bin/tesseract" if exe == "tesseract" else None)
    monkeypatch.setattr(grp.subprocess, "run", fake_run)
    written = grp._ocr(png_path, out_path)
    assert written == str(out_path)
    assert out_path.read_text(encoding="utf-8") == "Esempio GUI\nConferma\n"
    assert called["cmd"] == ["/usr/bin/tesseract", str(png_path), "stdout"]
    assert called["check"] is False
    assert called["capture_output"] is True
    assert called["text"] is True
    assert called["timeout"] == 30


def test_capture_state_ocr_artifact_and_availability(tmp_path: Path, monkeypatch):
    from PyQt6.QtWidgets import QWidget
    _app()
    monkeypatch.setattr(grp.shutil, "which", lambda exe: "/usr/bin/tesseract")

    def _fake_ocr(png, out):
        out.write_text("OCR", encoding="utf-8")
        return str(out)
    monkeypatch.setattr(grp, "_ocr", _fake_ocr)
    root = QWidget(); root.setObjectName("ocr_root")
    result = grp.capture_state(root, tmp_path, name="ocr", width=100, height=100, ocr=True)
    assert result["artifacts"]["ocr"] == str(tmp_path / "ocr.ocr.txt")
    assert result["ocr_available"] is True
    assert (tmp_path / "ocr.ocr.txt").read_text(encoding="utf-8") == "OCR"
    root.close()


def test_cli_simple_multiple_widths_and_height(tmp_path: Path, capsys):
    rc = grp.main([
        "--component", "simple",
        "--widths", "800,1100",
        "--height", "600",
        "--out", str(tmp_path),
    ])
    assert rc == 0
    assert (tmp_path / "simple_w800_h600.png").exists()
    assert (tmp_path / "simple_w1100_h600.png").exists()
    assert (tmp_path / "simple_w800_h600.layout.svg").exists()
    assert (tmp_path / "simple_w800_h600.svg").exists()
    assert (tmp_path / "simple_w800_h600.json").exists()
    output = capsys.readouterr().out
    assert "Catturati 2 stati" in output
    assert "simple_w800_h600" in output
