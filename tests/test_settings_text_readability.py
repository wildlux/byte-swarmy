# -*- coding: utf-8 -*-
"""Impostazioni: testo leggibile (UX pending).

I widget testuali delle sezioni di impostazione devono avere un font
dimensionato in modo leggibile (12px per etichette di riepilogo e output,
conservando lo stile monospace per log/output tecnico). Nessun LLM, rete o
GUI reale: solo il pannello costruito offscreen.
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

from GUI.settings_panel import SettingsPanel  # noqa: E402

_app = QApplication.instance() or QApplication(
    sys.argv[:1] + ["test_settings_panel_text"])


class TestSettingsTextReadability(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panel = SettingsPanel()

    def test_search_count_legge(self):
        self.assertIn("font-size:12px", self.panel.search_count.styleSheet())

    def test_audit_output_legge(self):
        self.assertIn("font-size:12px", self.panel.audit_output.styleSheet())

    def test_ws_output_legge(self):
        self.assertIn("font-size:12px", self.panel.ws_output.styleSheet())
