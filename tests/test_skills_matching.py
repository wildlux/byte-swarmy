"""Test Cycle 72 — Regressione matching skill → prompt del Worker.

Run 2 su prismalux (root cause provato in modo deterministico): la
descrizione del task conteneva parole generiche ("file", "store") →
find_skill matchava py-json-store → la ricetta con "Create
project/main.py" e "STORE_FILE = store.json" finiva nel prompt → il
worker 3b seguiva la ricetta sbagliata invece del task.

Fix (dati): keywords generiche rimosse dalle skill pericolose.
Questo test blocca la regressione su casi reali della campagna.
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from CORE.skills import find_skill  # noqa: E402


class TestNoHijack(unittest.TestCase):
    """Le descrizioni dei task della campagna NON devono matchare skill."""

    def test_task_bare_except_non_matcha_py_json_store(self):
        """Il caso reale run 2: bare except su docker_mcp/server.py."""
        desc = ("Nel file MCPs/docker_mcp/server.py ci sono 2 istruzioni "
                "except: bare. Convertile in except Exception: mantenendo "
                "identico il corpo. DISCIPLINA: PRIMA leggi il file target "
                "con lo strumento di lettura; VIETATO creare file nuovi; "
                "modifica SOLO il file indicato, con i cambi minimi.")
        self.assertIsNone(
            find_skill("Convertire i 2 bare except: in except Exception",
                       desc))

    def test_parola_test_non_hijacka_py_unittest(self):
        """'test' nudo in una descrizione qualunque non deve iniettare
        la ricetta unittest nel prompt."""
        desc = ("Convertire i bare except nel server MCP; dopo la "
                "modifica rileggi per verifica e controlli i test esistenti.")
        sk = find_skill("Refactor server MCP", desc)
        self.assertNotEqual(sk["id"] if sk else None, "py-unittest")

    def test_parola_with_non_hijacka_py_context_manager(self):
        """'with' appare in ogni descrizione inglese: mai match."""
        desc = ("Refactor del file target with minimal changes, "
                "read first then write.")
        sk = find_skill("Refactor MCP server", desc)
        self.assertNotEqual(sk["id"] if sk else None, "py-context-manager")


class TestMatchLegittimi(unittest.TestCase):
    """I match LEGITTIMI devono continuare a funzionare (no regression)."""

    def test_task_json_store_matcha_py_json_store(self):
        sk = find_skill("Salvare i dati in un json",
                        "persistenza su file json, load e save del database "
                        "piccolo in un unico store locale")
        self.assertIsNotNone(sk)
        self.assertEqual(sk["id"], "py-json-store")

    def test_task_unittest_matcha_py_unittest(self):
        sk = find_skill("Scrivere unittest per il modulo",
                        "test unitari con testcase e asserzioni")
        self.assertIsNotNone(sk)
        self.assertEqual(sk["id"], "py-unittest")

    def test_task_cli_script_matcha_py_cli_script(self):
        sk = find_skill("Nuovo script cli",
                        "tool a riga di comando per il terminale, "
                        "console con argparse")
        self.assertIsNotNone(sk)
        self.assertEqual(sk["id"], "py-cli-script")


class TestEvalCases(unittest.TestCase):
    """Titoli/descrizioni reali della eval: la skill deve essere quella giusta.

    Non leggiamo evals/cases.json qui: il test blocca il matching sui casi
    che storicamente sbagliavano, senza accoppiarsi al file della suite.
    """

    def test_eval_refactor_01_matcha_py_refactor(self):
        sk = find_skill(
            "Estrai metodo da funzione lunga",
            "Refactor: estrai la logica di validazione in una funzione "
            "separata validate_input.")
        self.assertIsNotNone(sk)
        self.assertEqual(sk["id"], "py-refactor")

    def test_eval_arch_01_matcha_py_arch_decision(self):
        sk = find_skill(
            "Refactoring architetturale single file",
            "Refactorizza il modulo per usare il pattern CLASS con stato "
            "condiviso.")
        self.assertIsNotNone(sk)
        self.assertEqual(sk["id"], "py-arch-decision")

    def test_task_regex_resta_py_regex(self):
        sk = find_skill(
            "Estrai le email con regex",
            "Usa re.findall con un pattern raw per estrarre le email.")
        self.assertIsNotNone(sk)
        self.assertEqual(sk["id"], "py-regex")

    def test_eval_api_01_non_matcha_skill_sbagliata(self):
        """'coda' nel task TaskQueue non deve iniettare threading/class."""
        sk = find_skill(
            "Usa TaskQueue.add correttamente",
            "Scrivi codice che usa TaskQueue per aggiungere un task alla coda.")
        self.assertNotIn(sk["id"] if sk else None,
                         {"py-threading", "py-class-module"})

    def test_eval_slot_01_non_matcha_pyqt6_signals(self):
        """'slot' qui è un segnaposto di template, non un Qt slot."""
        sk = find_skill(
            "Riempi uno slot function in un template",
            "Dato un template con # @@slot: greet, riempi lo slot con una "
            "funzione greet.")
        self.assertNotEqual(sk["id"] if sk else None, "pyqt6-signals")

    def test_eval_gui_02_matcha_pyqt6_basics_con_lineedit(self):
        sk = find_skill(
            "Widget con layout verticale e segnali",
            "Crea un widget PyQt6 con QVBoxLayout, un QLineEdit e un "
            "QPushButton che aggiorna una QLabel.")
        self.assertIsNotNone(sk)
        self.assertEqual(sk["id"], "pyqt6-basics")
        self.assertIn("QLineEdit", sk["body"])
        self.assertIn("QVBoxLayout", sk["body"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
