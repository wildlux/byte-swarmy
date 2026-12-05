"""NPU sotto CPU/GPU (UX pending): rilevamento best-effort + visualizzazione.

Un NPU (neural processing unit) può affiancare la GPU; quando presente deve
restare visibile nel profilo hardware e nel pannello, senza alterare la
strategia già calcolata (NPU non alza il tier live). Nessun hardware reale,
nessun LLM: solo default e probe fallito/rilevato in modo deterministico.
"""
from __future__ import annotations

import os
import sys
import unittest
import unittest.mock
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt6.QtWidgets import QApplication  # noqa: E402

from CORE import hardware_detector as hd  # noqa: E402

_app = QApplication.instance() or QApplication(
    sys.argv[:1] + ["test_hardware_npu"])


class TestNpuUnderCpuGpu(unittest.TestCase):
    def test_profile_default_npu_assente(self):
        p = hd.HardwareProfile()
        self.assertEqual(p.npu_type, "none")
        self.assertEqual(p.npu_name, "")

    def test_detect_npu_fail_open_senza_hardware(self):
        with unittest.mock.patch(
                "CORE.hardware_detector.subprocess.run",
                side_effect=RuntimeError("nvidia-smi assente")):
            self.assertEqual(hd.detect_npu(), ("none", ""))

    def test_detect_npu_rileva_nvidia(self):
        proc = unittest.mock.Mock(returncode=0, stdout="NVIDIA NPU\n")
        with unittest.mock.patch("CORE.hardware_detector.subprocess.run",
                                 return_value=proc):
            self.assertEqual(hd.detect_npu(), ("nvidia", "NVIDIA NPU"))

    def test_profile_con_npu_mette_npu_nel_summary(self):
        p = hd.HardwareProfile(npu_type="nvidia", npu_name="NVIDIA NPU")
        self.assertIn("npu=", p.summary)
        self.assertIn("NVIDIA NPU", p.summary)
        p0 = hd.HardwareProfile()
        self.assertNotIn("npu=", p0.summary)


if __name__ == "__main__":
    unittest.main()
