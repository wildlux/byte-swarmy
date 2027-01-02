# -*- coding: utf-8 -*-
"""Regressione sicurezza: CONFIG/settings.json deve restare 0600.

Il file contiene i token Git in chiaro: senza chmod esplicito ereditava
i permessi umask (spesso leggibile da altri utenti locali).
Vedi anche tests/test_settings_store.py per il contratto generale.
"""
from __future__ import annotations

import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from GUI import settings_store as ss  # noqa: E402


class TestSettingsFilePermissions(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bswarm-settings-perm-")
        self._orig_file = ss.SETTINGS_FILE
        ss.SETTINGS_FILE = os.path.join(self.tmp, "settings.json")

    def tearDown(self):
        ss.SETTINGS_FILE = self._orig_file

    def test_save_settings_imposta_0600(self):
        ok = ss.save_settings({"git_remotes": [
            {"name": "origin", "url": "https://github.com/x/y",
             "token": "ghp_supersecret", "type": "github"}]})
        self.assertTrue(ok)
        mode = stat.S_IMODE(os.stat(ss.SETTINGS_FILE).st_mode)
        self.assertEqual(mode, 0o600, f"permessi {oct(mode)} != 0600")

    def test_load_settings_ripara_permessi_larghi(self):
        # file esistente con permessi larghi (es. creato a mano / restore)
        with open(ss.SETTINGS_FILE, "w", encoding="utf-8") as f:
            f.write('{"theme": "dark"}')
        os.chmod(ss.SETTINGS_FILE, 0o644)
        ss.load_settings()
        mode = stat.S_IMODE(os.stat(ss.SETTINGS_FILE).st_mode)
        self.assertEqual(mode, 0o600, f"permessi {oct(mode)} != 0600")

    def test_file_inesistente_non_crea_errore(self):
        # load su file assente: nessuna eccezione, default
        ss.SETTINGS_FILE = os.path.join(self.tmp, "missing.json")
        data = ss.load_settings()
        self.assertIsInstance(data, dict)


if __name__ == "__main__":
    unittest.main()
