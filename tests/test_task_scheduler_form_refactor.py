# -*- coding: utf-8 -*-
"""Verifica comportamentale delle estrazioni in GUI/task_scheduler_panel.py."""

from __future__ import annotations

import sys
from pathlib import Path

from PyQt6.QtWidgets import QApplication, QFormLayout, QWidget

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from GUI.task_scheduler_panel import TaskSchedulerPanel  # noqa: E402


def test_build_new_task_form_crea_tutti_i_campi():
    app = QApplication.instance() or QApplication([])
    panel = TaskSchedulerPanel.__new__(TaskSchedulerPanel)
    QWidget.__init__(panel)
    form = QFormLayout()

    panel._build_new_task_form(form)

    assert form.rowCount() == 8
    assert panel.task_title.placeholderText() == "Es. Analisi sicurezza settimanale"
    assert panel.task_prompt.placeholderText() == "Prompt del compito da eseguire"
    assert [panel.task_type.itemData(i) for i in range(panel.task_type.count())] == [
        "oneshot", "interval", "daily"
    ]
    assert panel.task_datetime_box is not None
    assert (panel.task_year.minimum(), panel.task_year.maximum()) == (2024, 2100)
    assert (panel.task_month.minimum(), panel.task_month.maximum()) == (1, 12)
    assert (panel.task_day.minimum(), panel.task_day.maximum()) == (1, 31)
    assert (panel.task_hour.minimum(), panel.task_hour.maximum()) == (0, 23)
    assert (panel.task_minute.minimum(), panel.task_minute.maximum()) == (0, 59)
    assert (panel.task_interval.minimum(), panel.task_interval.maximum()) == (60, 86400)
    assert panel.task_interval.value() == 3600
    assert panel.task_time.text() == "09:00"
    assert panel.task_model.count() >= 1
    assert panel.add_btn.text() == "➕ Aggiungi task"
    assert panel._editing_task_id is None
    assert panel._editing_project_path is None
    panel.deleteLater()
    assert app is not None


def _is_inside(widget, container) -> bool:
    while widget is not None:
        if widget is container:
            return True
        widget = widget.parentWidget()
    return False


def test_build_ui_popola_le_tre_tab():
    """Le 3 tab create dal commit 2c9e74d devono contenere davvero le
    sezioni: form in 'Nuovo', lista task in 'Coda', approvazioni in
    'Approvazioni' (prima erano vuote e tutto viveva nello scroll)."""
    app = QApplication.instance() or QApplication([])
    panel = TaskSchedulerPanel()
    try:
        tabs = panel._tabs
        assert tabs.count() == 3
        assert [tabs.tabText(i) for i in range(3)] == [
            "➕ Nuovo", "📋 Coda", "🔒 Approvazioni"]
        tab_new, tab_queue, tab_appr = (tabs.widget(i) for i in range(3))
        assert _is_inside(panel.add_btn, tab_new)
        assert _is_inside(panel.task_list_widget, tab_queue)
        assert _is_inside(panel.approval_list, tab_appr)
    finally:
        panel.deleteLater()
    assert app is not None
