# -*- coding: utf-8 -*-
"""H8 — pannello Hardware & Modelli mostra tier/live/teacher (offline).

Il pannello deve esporre almeno: tier hardware, classe live, capacità
teacher offline e modelli consigliati per la classe teacher. Nessun LLM,
nessuna rete, nessun hardware reale: solo il profilo rilevato (o fallback).
"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt6.QtWidgets import QApplication  # noqa: E402

from GUI.hardware_panel import HardwarePanel  # noqa: E402

_app = QApplication.instance() or QApplication(
    sys.argv[:1] + ["test_hardware_panel"])


class TestHardwarePanel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panel = HardwarePanel()

    def test_info_mostra_tier_live_teacher_e_teacher_models(self):
        self.panel._refresh_profile()
        labels = self.panel.info_labels
        assert labels["tier"].text() in {"small", "medium", "large"}
        assert labels["live_model_class"].text().strip()
        assert "teacher" in labels["teacher_capability"].text().lower()
        teacher_models = labels["teacher_models"].text()
        assert teacher_models and teacher_models != "—"
        # Il fit RAM/VRAM resta visibile (campo già presente).
        assert "gpu" in labels["model_fits"].text().lower()
