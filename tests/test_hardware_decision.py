"""H7 — matrice decisionale hardware: live/teacher per configurazione.

Offline, deterministico: la decisione live/teacher deriva dalle soglie
classificatorie (H1) ma è ri-espressa nella matrice decisionale H7
(32GB RAM vs 24GB VRAM vs 64GB; GTX 1050 4GB resta il limite per il live 3b).
Nessun LLM, nessuna rete, nessun hardware reale.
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

from CORE import hardware_detector as hd  # noqa: E402


class TestHardwareDecision(unittest.TestCase):
    def test_decision_teacher_sbloccato_32gb_ram_4gb_vram(self):
        # GTX 1050 4GB (limite) + 32GB RAM → teacher via RAM, live 3b.
        d = hd.hardware_decision(32, 4, "nvidia_cuda", False)
        self.assertTrue(d["teacher_unlocks"])
        self.assertEqual(d["live_model_class"], "3b")
        self.assertEqual(d["tier"], "medium")

    def test_decision_teacher_no_8gb_ram_4gb_vram(self):
        d = hd.hardware_decision(8, 4, "nvidia_cuda", False)
        self.assertFalse(d["teacher_unlocks"])
        self.assertEqual(d["live_model_class"], "3b")
        self.assertEqual(d["tier"], "small")

    def test_decision_wide_64gb_ram_24gb_vram(self):
        # 64GB RAM + 24GB VRAM → wide: teacher + live 14b+.
        d = hd.hardware_decision(64, 24, "nvidia_cuda", False)
        self.assertTrue(d["teacher_unlocks"])
        self.assertEqual(d["live_model_class"], "14b+")
        self.assertEqual(d["tier"], "large")

    def test_hardware_decision_matrix_contiene_le_config_chiave(self):
        self.assertIn("teacher_32_4", hd.HARDWARE_DECISION_MATRIX)
        self.assertIn("wide_64_24", hd.HARDWARE_DECISION_MATRIX)


if __name__ == "__main__":
    unittest.main()
