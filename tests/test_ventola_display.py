"""Test preparati per Cycle 78 (NON eseguiti ora — da lanciare domani).

Regressione sul display di VENTOLA/ventola.py: il numero primario è la
CPU vera (coretemp), la zona più calda (incluso B0D4 saturo) è solo
riga secondaria con avviso. Evita che l'utente veda un "100.0°C
bloccato" pensando sia la CPU.
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from VENTOLA.ventola import (  # noqa: E402
    FAN_PROFILE, FanControl, _current_text, build_root_command,
    cpu_core_temp, gpu_temp, hottest_zone, parse_fans,
    parse_selected_config,
)

_APP = None


def _qapp():
    """Una sola QApplication per tutti i test (evita crash Qt)."""
    global _APP
    from PyQt6.QtWidgets import QApplication
    _APP = QApplication.instance() or QApplication([])
    return _APP


class TestVentolaDisplay(unittest.TestCase):
    def test_cpu_core_temp_e_coretemp(self):
        """cpu_core_temp() deve tornare il max per-core di coretemp,
        non la max su tutte le zone (che include B0D4 saturo)."""
        import glob
        coretemps = []
        for d in glob.glob("/sys/class/hwmon/hwmon*"):
            try:
                if Path(d, "name").read_text().strip() != "coretemp":
                    continue
                for p in glob.glob(f"{d}/temp*_input"):
                    coretemps.append(float(Path(p).read_text().strip())
                                     / 1000.0)
            except (OSError, ValueError):
                continue
        if not coretemps:
            self.skipTest("coretemp non disponibile")
        self.assertAlmostEqual(cpu_core_temp(), max(coretemps), delta=0.1)

    def test_hottest_zone_restituisce_tuple(self):
        t, name = hottest_zone()
        self.assertIsInstance(t, float)
        self.assertIsInstance(name, str)
        self.assertGreater(len(name), 0)

    def test_gpu_temp_e_float_non_negativo(self):
        """gpu_temp() legge nvidia-smi (0.0 = non disponibile)."""
        t = gpu_temp()
        self.assertIsInstance(t, float)
        self.assertGreaterEqual(t, 0.0)

    def test_parse_selected_config(self):
        status = (
            "Read-only                : false\n"
            "Selected Config Name     : HP Pavilion 17 Notebook PC\n\n"
            "Fan Display Name         : CPU Fan\n"
        )
        self.assertEqual(parse_selected_config(status), FAN_PROFILE)

    def test_parse_fans_due_ventole(self):
        status = (
            "Selected Config Name     : HP Pavilion 17 Notebook PC\n\n"
            "Fan Display Name         : CPU\n"
            "Temperature              : 45.00\n"
            "Auto Control Enabled     : false\n"
            "Current Fan Speed        : 0.00\n"
            "Target Fan Speed         : 95.00\n\n"
            "Fan Display Name         : GPU\n"
            "Temperature              : 45.00\n"
            "Auto Control Enabled     : false\n"
            "Current Fan Speed        : 0.00\n"
            "Target Fan Speed         : 95.00\n"
        )
        fans = parse_fans(status)
        self.assertEqual([f["name"] for f in fans], ["CPU", "GPU"])
        self.assertEqual(fans[0]["Target Fan Speed"], "95.00")

    def test_current_zero_non_e_una_lettura(self):
        self.assertEqual(_current_text("0.00"), "n/d")
        self.assertEqual(_current_text(None), "n/d")
        self.assertEqual(_current_text("50.00"), "50.00%")

    def test_build_root_command_corregge_profilo(self):
        cmd = build_root_command("start & set")
        self.assertIn(FAN_PROFILE, cmd)
        self.assertIn("nbfc config -s", cmd)
        self.assertIn("nbfc set -s 95", cmd)
        self.assertNotIn("nbfc set -s 95", build_root_command("stop"))

    def test_tick_mostra_cpu_primario(self):
        """Il label primario deve contenere 'CPU' (non solo il numero)."""
        app = _qapp()
        w = FanControl()
        w._tick()
        self.assertIn("CPU", w.temp.text())
        w.close()
        w.deleteLater()
        app.processEvents()

    def test_tick_state_mostra_zona_calda(self):
        app = _qapp()
        w = FanControl()
        w._tick()
        self.assertIn("zona più calda", w.state.text())
        w.close()
        w.deleteLater()
        app.processEvents()


if __name__ == "__main__":
    unittest.main(verbosity=2)
