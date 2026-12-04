# -*- coding: utf-8 -*-
"""Test WheelGuard: la rotellina scorre la pagina e non cambia i controlli (KDE)."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import MagicMock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PyQt6.QtGui import QWheelEvent  # noqa: E402
from PyQt6.QtWidgets import (  # noqa: E402
    QApplication, QComboBox, QDoubleSpinBox, QLabel, QPushButton,
    QScrollArea, QSlider, QSpinBox, QVBoxLayout, QWidget,
)

from GUI.wheel_guard import WheelGuard, install_wheel_guard  # noqa: E402

_app = QApplication.instance() or QApplication(sys.argv[:1] + ["test_wheel_guard"])


def _wheel_event() -> MagicMock:
    e = MagicMock()
    e.type.return_value = QEvent.Type.Wheel
    return e


def _non_wheel_event() -> MagicMock:
    e = MagicMock()
    e.type.return_value = QEvent.Type.MouseMove
    return e


def _widget_with_children():
    host = QWidget()
    host.setLayout(QVBoxLayout())
    return host


def _clear_focus():
    """In offscreen Qt il primo controllo focusabile prende il focus da solo."""
    w = QApplication.focusWidget()
    if w is not None:
        w.clearFocus()
    _app.processEvents()


class TestWheelGuard:
    def _guard(self) -> WheelGuard:
        return WheelGuard(QApplication.instance())

    def test_ignores_wheel_on_unfocused_combo(self):
        host = _widget_with_children()
        combo = QComboBox(host)
        combo.addItem("a")
        combo.addItem("b")
        host.show()
        _app.processEvents()
        _clear_focus()
        assert not combo.hasFocus()
        assert self._guard().eventFilter(combo, _wheel_event()) is True

    def test_ignores_wheel_on_unfocused_spin(self):
        host = _widget_with_children()
        spin = QSpinBox(host)
        spin.setRange(0, 100)
        host.show()
        _app.processEvents()
        _clear_focus()
        assert not spin.hasFocus()
        assert self._guard().eventFilter(spin, _wheel_event()) is True

    def test_ignores_wheel_on_unfocused_double_spin(self):
        host = _widget_with_children()
        spin = QDoubleSpinBox(host)
        host.show()
        _app.processEvents()
        _clear_focus()
        assert self._guard().eventFilter(spin, _wheel_event()) is True

    def test_ignores_wheel_on_unfocused_slider(self):
        host = _widget_with_children()
        slider = QSlider(Qt.Orientation.Horizontal, host)
        host.show()
        _app.processEvents()
        _clear_focus()
        assert self._guard().eventFilter(slider, _wheel_event()) is True

    def test_focused_control_inside_scroll_area_scrolls_page(self):
        scroll = QScrollArea()
        scroll.resize(320, 200)
        content = QWidget()
        lay = QVBoxLayout(content)
        spin = QSpinBox(content)
        spin.setRange(0, 100)
        lay.addWidget(spin)
        content.setMinimumHeight(2000)
        scroll.setWidget(content)
        scroll.setWidgetResizable(True)
        scroll.show()
        _app.processEvents()
        spin.setFocus()
        _app.processEvents()
        assert spin.hasFocus()
        bar = scroll.verticalScrollBar()
        bar.setValue(0)
        consumed = self._guard().eventFilter(spin, _real_wheel_event())
        _app.processEvents()
        assert consumed is True
        assert bar.value() > 0
        scroll.close()

    def test_ignores_non_wheel_events(self):
        host = _widget_with_children()
        spin = QSpinBox(host)
        host.show()
        _app.processEvents()
        assert self._guard().eventFilter(spin, _non_wheel_event()) is False

    def test_ignores_non_sensitive_widgets(self):
        host = _widget_with_children()
        label = QLabel("x", host)
        btn = QPushButton("y", host)
        host.show()
        _app.processEvents()
        assert self._guard().eventFilter(label, _wheel_event()) is False
        assert self._guard().eventFilter(btn, _wheel_event()) is False

    def test_install_wheel_guard(self):
        guard = install_wheel_guard(QApplication.instance())
        assert isinstance(guard, WheelGuard)


def _real_wheel_event() -> QWheelEvent:
    return QWheelEvent(
        QPointF(10, 10), QPointF(10, 10), QPoint(0, 0), QPoint(0, -120),
        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase, False,
    )


def test_wheel_su_combo_senza_focus_scorre_la_pagina():
    """Il cursore sopra un combo non deve bloccare lo scroll della pagina."""
    scroll = QScrollArea()
    scroll.resize(320, 200)
    content = QWidget()
    lay = QVBoxLayout(content)
    combo = QComboBox(content)
    combo.addItem("modello-a")
    combo.addItem("modello-b")
    lay.addWidget(combo)
    content.setMinimumHeight(2000)
    scroll.setWidget(content)
    scroll.setWidgetResizable(True)
    scroll.show()
    _app.processEvents()
    _clear_focus()

    bar = scroll.verticalScrollBar()
    bar.setValue(0)
    guard = WheelGuard(QApplication.instance())
    consumed = guard.eventFilter(combo, _real_wheel_event())
    _app.processEvents()

    assert consumed is True
    assert bar.value() > 0, "la rotellina sul combo deve far scorrere la pagina"
    scroll.close()


def test_wheel_sulla_scrollbar_non_viene_bloccata():
    host = _widget_with_children()
    scroll = QScrollArea(host)
    scroll.setWidget(QWidget())
    scroll.show()
    _app.processEvents()
    bar = scroll.verticalScrollBar()
    assert WheelGuard(QApplication.instance()).eventFilter(
        bar, _real_wheel_event()) is False
    scroll.close()
