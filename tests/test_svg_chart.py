"""test_svg_chart.py — regressione grafici chat: sfondo SVG a dimensioni reali."""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QByteArray  # noqa: E402
from PyQt6.QtGui import QImage, QPainter  # noqa: E402
from PyQt6.QtSvg import QSvgRenderer  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from tools.svg_chart import render_chart_svg  # noqa: E402


def _svg_render_bg_pixels(spec, width, height):
    app = QApplication.instance() or QApplication([])
    assert app is not None
    svg = render_chart_svg(spec, width=width, height=height)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    assert renderer.isValid()
    image = QImage(width, height, QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    renderer.render(painter)
    painter.end()
    return svg, image


def test_sfondo_svg_usa_dimensioni_esplicite_e_copre_tutta_l_area():
    spec = {"type": "bar", "title": "Vendite",
            "labels": ["A", "B", "C"], "values": [3, 5, 2]}
    svg, image = _svg_render_bg_pixels(spec, 720, 360)
    assert 'width="100%"' not in svg
    assert 'height="100%"' not in svg
    assert 'width="720"' in svg and 'height="360"' in svg
    for x, y in ((20, 20), (700, 20), (20, 340), (700, 340), (360, 350)):
        color = image.pixelColor(x, y)
        assert color.alpha() == 255
        assert color.name() == "#0f172a"


def test_grafico_linea_genera_polilinea_e_punti():
    svg = render_chart_svg(
        {"type": "line", "title": "Trend", "labels": ["x1", "x2"],
         "values": [1.5, 2.5]})
    assert "<polyline" in svg
    assert svg.count("<circle") == 2
    assert "Trend" in svg
