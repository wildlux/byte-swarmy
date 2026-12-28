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
