"""Test ImprovementsPanel — grafico miglioramenti dentro la GUI.
Offscreen, zero LLM. Copre:
  - costruzione + SVG caricato (renderer valido, dimensione reale)
  - back_btn presente (regola di parità GUI)
  - fallback onesto se l'SVG manca (messaggio, niente crash)
  - path resolution indipendente dal cwd
"""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PyQt6.QtWidgets import QApplication  # noqa: E402
_app = QApplication.instance() or QApplication([])
from GUI.improvements_panel import ImprovementsPanel  # noqa: E402


class TestImprovementsPanel(unittest.TestCase):

    def test_svg_caricato_e_valido(self):
        p = ImprovementsPanel()
        self.assertIsNotNone(p._svg, "l'SVG reale deve essere caricato")
        self.assertTrue(p._svg.renderer().isValid())
        size = p._svg.renderer().defaultSize()
        self.assertGreater(size.width(), 400)
        self.assertGreater(size.height(), 400)

    def test_back_btn_presente(self):
        """Regola di parità GUI: back_btn per tornare alla Plancia."""
        from PyQt6.QtWidgets import QPushButton
        p = ImprovementsPanel()
        backs = [b for b in p.findChildren(QPushButton)
                 if b.objectName() == "back_btn"]
        self.assertTrue(backs, "nessun back_btn nel pannello miglioramenti")

    def test_fallback_svg_mancante(self):
        """Se l'SVG non esiste: messaggio onesto, niente crash."""
        p = ImprovementsPanel()
        old = p._svg_path
        try:
            p._svg_path = old.parent / "innesistente.svg"
            p._load_svg()
            self.assertIsNone(p._svg)
            self.assertIn("mancante", p._status.text().lower())
        finally:
            p._svg_path = old

    def test_path_indipendente_dal_cwd(self):
        """La risoluzione non dipende dalla cwd del processo."""
        p = ImprovementsPanel()
        self.assertTrue(p._svg_path.is_absolute())
        self.assertTrue(p._svg_path.exists())

    def test_rigenera_da_feedback(self):
        """Il pulsante riporta byte, esito e se il contenuto è cambiato."""
        import subprocess
        import tempfile
        from unittest import mock
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" '
               'width="100" height="100"><rect width="10" height="10"/>'
               '</svg>')
        with tempfile.TemporaryDirectory() as tmp:
            p = ImprovementsPanel()
            p._svg_path = Path(tmp) / "miglioramenti.svg"
            p._svg_path.write_text(svg, encoding="utf-8")
            done = subprocess.CompletedProcess(args=[], returncode=0,
                                               stdout="scritto", stderr="")
            with mock.patch.object(subprocess, "run", return_value=done):
                p.btn_regen.click()
            self.assertIn("SVG identico", p._status.text())
            self.assertIn("byte", p._status.text())
            self.assertIsNotNone(p._svg)

    def test_rigenera_errore_visibile(self):
        """Un fallimento dello script non resta silenzioso."""
        import subprocess
        from unittest import mock
        p = ImprovementsPanel()
        bad = subprocess.CompletedProcess(args=[], returncode=1,
                                          stdout="", stderr="boom")
        with mock.patch.object(subprocess, "run", return_value=bad):
            p.btn_regen.click()
        self.assertIn("errore", p._status.text())
        self.assertIn("boom", p._status.text())

    def test_responsive_widths_no_horizontal_overflow(self):
        """Widths reali: no fixed width, aspect ratio, no horizontal scrolling."""
        from PyQt6.QtCore import Qt
        p = ImprovementsPanel()
        p.show(); _app.processEvents()
        native = p._svg.renderer().defaultSize()
        native_ratio = native.width() / native.height()
        assert native_ratio > 0
        scroll = p._scroll
        assert scroll.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAsNeeded
        assert scroll.horizontalScrollBarPolicy() != Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        assert scroll.widgetResizable() is True
        for width in (800, 1100, 1450, 1920):
            p.resize(width, 900); _app.processEvents(); _app.processEvents()
            svg = p._svg
            assert svg.width() <= scroll.viewport().width() + 1
            assert scroll.horizontalScrollBar().maximum() == 0
            assert svg.minimumWidth() == 0
            assert svg.maximumWidth() >= svg.width()
            assert svg.minimumWidth() <= svg.maximumWidth()
            assert svg.minimumHeight() <= svg.maximumHeight()
            rendered_ratio = svg.width() / svg.height()
            assert abs(rendered_ratio - native_ratio) < 0.01
        p.close(); _app.processEvents()

    def test_parametri_live_visibili(self):
        """La scheda mostra i parametri derivati dal repo (aggiornati)."""
        p = ImprovementsPanel()
        text = p._params.text()
        self.assertIn("Cycle storico", text)
        self.assertIn("Meccanismi", text)
        self.assertIn("Tool", text)
        self.assertIn("Skill", text)
        # D2 chiuso 2026-12-23: 3 run consecutive 10/10 (vedi
        # RAG/DOCS/SYSADMIN_EVAL_REPORT.md) → il pannello mostra 3/3.
        self.assertIn("D2 3/3", text)
        self.assertIn("non tutti runtime", text)
if __name__ == "__main__":
    unittest.main()
