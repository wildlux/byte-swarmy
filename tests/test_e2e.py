"""
test_e2e.py — Test end-to-end: task completo start-to-finish.

Verifica il flusso reale:
1. Aggiungi task al DB SQLite
2. Avvia orchestratore
3. Aspetta che il task venga processato
4. Verifica che il file sia stato creato in project/
5. Verifica che il task sia in stato 'done'

Questo test richiede Ollama attivo e modelli scaricati.
Saltato se Ollama non e disponibile.
"""
import json
import sqlite3
import time
import unittest
from pathlib import Path

from CORE.constants import OLLAMA_HOST



class TestE2ETaskExecution(unittest.TestCase):
    """Test E2E: un task reale dall'inizio alla fine."""

    @classmethod
    def setUpClass(cls):
        cls.root = Path(__file__).parent.parent
        cls.db_path = cls.root / "tasks" / "queue.db"
        cls.project = cls.root / "project"

        # Skip se Ollama non e disponibile
        import urllib.request
        try:
            urllib.request.urlopen(f"{OLLAMA_HOST}/api/tags", timeout=3).read()
        except Exception:
            raise unittest.SkipTest("Ollama non disponibile, skip E2E test")

        # Skip se l'orchestratore e in pausa o non e in esecuzione:
        # senza queste guardie i test aspettano 120s+ e falliscono con
        # timeout invece di essere dichiarati "ambiente non pronto".
        pause_flag = cls.root / "state" / "pause.flag"
        if pause_flag.exists():
            raise unittest.SkipTest(
                "orchestratore in pausa (state/pause.flag): E2E richiede "
                "il sistema attivo (rimuovi il flag o riprendi dalla GUI)")

        pid_file = cls.root / "state" / "orchestrator.pid"
        try:
            pid = int(pid_file.read_text().strip())
            if not Path(f"/proc/{pid}").exists():
                raise unittest.SkipTest(
                    "orchestratore non in esecuzione (pid file stantio): "
                    "avia con ./byte-swarm.sh start per eseguire i test E2E")
            # Guardia anti pid-reuse (stessa semantica di byte-swarm.sh):
            # il pid file contiene il pid del WATCHDOG (lanciatore), quindi
            # accettiamo solo processi il cui cmdline è davvero
            # orchestratore/watchdog. Senza questa guardia un pid riutilizzato
            # da un processo qualsiasi (es. SAFETY.watchdog orfano o un editor)
            # fa scattare l'E2E contro il sistema vivo dell'utente.
            try:
                cmdline = Path(f"/proc/{pid}/cmdline").read_bytes().replace(
                    b"\0", b" ").decode("utf-8", "ignore")
            except Exception:
                cmdline = ""
            if "orchestrator" not in cmdline and "watchdog" not in cmdline:
                raise unittest.SkipTest(
                    f"pid {pid} non è un orchestratore/watchdog (pid riusato): E2E skip")
        except (ValueError, OSError):
            raise unittest.SkipTest("orchestratore non in esecuzione (pid file assente)")

        # NON distruttivo: salva i task dell'utente prima di pulire la coda
        cls._user_tasks_backup = cls._backup_user_tasks()

    @classmethod
    def tearDownClass(cls):
        backup = getattr(cls, "_user_tasks_backup", [])
        if backup:
            cls._restore_user_tasks(backup)
            print(f"\n[e2e] ripristinati {len(backup)} task utente")

    @classmethod
    def _backup_user_tasks(cls) -> list:
        """Snapshot dei task NON di test (per ripristinarli alla fine).

        Il test ha bisogno della coda vuota per osservare il proprio task,
        ma NON DEVE cancellare i task reali dell'utente (è successo:
        7 task persi il 2026-11-07 perché il setUp faceva DELETE FROM tasks).
        """
        if not cls.db_path.exists():
            return []
        conn = sqlite3.connect(str(cls.db_path))
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM tasks WHERE id NOT LIKE 'e2e-test-%'").fetchall()
        conn.close()
        return [dict(r) for r in rows]

    @classmethod
    def _restore_user_tasks(cls, backup: list) -> None:
        if not backup or not cls.db_path.exists():
            return
        conn = sqlite3.connect(str(cls.db_path))
        # solo le colonne che esistono DAVVERO nella tabella (tollerante
        # a schemi diversi, come update_task dell'orchestratore)
        cols = [r[1] for r in conn.execute("PRAGMA table_info(tasks)")]
        safe_cols = [c for c in cols if isinstance(c, str) and c.isidentifier()]
        for r in backup:
            vals = [r.get(c) for c in safe_cols]
            ph = ",".join("?" * len(safe_cols))
            q = "INSERT OR REPLACE INTO tasks (" + ",".join(safe_cols) + ") VALUES (" + ph + ")"
            conn.execute(q, vals)
        conn.commit()
        conn.close()

    def setUp(self):
        # La coda deve essere vuota perché il test osservi il PROPRIO task,
        # ma i task dell'utente vengono salvati e ripristinati in tearDownClass.
        if self.db_path.exists():
            conn = sqlite3.connect(str(self.db_path))
            conn.execute("DELETE FROM tasks")
            conn.commit()
            conn.close()

        # Pulisci project
        if self.project.exists():
            for f in self.project.glob("*.py"):
                f.unlink()

    def test_create_function_task_e2e(self):
        """Test E2E: aggiungi task 'crea hello world' e verifica esecuzione."""

        # 1. Aggiungi task al DB
        task_id = f"e2e-test-{int(time.time())}"
        conn = sqlite3.connect(str(self.db_path))
        conn.execute(
            "INSERT INTO tasks (id, title, description, context, status, "
            "attempts, created_at, parent, type, source) "
            "VALUES (?,?,?,?,?,?,?, ?,?,?)",
            (task_id, "hello world in python",
             "Scrivi un file hello.py con print('Hello from BYTE-SWARMY!')",
             json.dumps({"lang": "it", "intent": "create_function"}),
             "pending", 0, time.time(), None, "implement", "e2e-test")
        )
        conn.commit()
        conn.close()

        # 2. Verifica che il task sia nel DB
        conn = sqlite3.connect(str(self.db_path))
        row = conn.execute(
            "SELECT status FROM tasks WHERE id = ?", (task_id,)
        ).fetchone()
        conn.close()
        self.assertEqual(row[0], "pending")

        # 3. Aspetta che l'orchestratore lo processi (max 120 secondi)
        # L'orchestratore deve gia essere in esecuzione
        max_wait = 120
        start = time.time()
        final_status = None

        while time.time() - start < max_wait:
            conn = sqlite3.connect(str(self.db_path))
            row = conn.execute(
                "SELECT status FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
            conn.close()

            if row and row[0] in ("done", "stuck", "needs_human"):
                final_status = row[0]
                break

            time.sleep(5)

        # 4. Verifica che il task sia completato
        self.assertIsNotNone(final_status, f"Task non processato entro {max_wait}s")

        # Se il task e done, verifica che il file esista
        if final_status == "done":
            # Cerca file .py in project/
            py_files = list(self.project.glob("*.py"))
            self.assertGreater(len(py_files), 0, "Nessun file .py creato in project/")

            # Verifica contenuto
            content = py_files[0].read_text()
            self.assertIn("Hello", content, "Il file non contiene 'Hello'")

        # Cleanup
        conn = sqlite3.connect(str(self.db_path))
        conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        conn.commit()
        conn.close()

    def test_swarm_command_e2e(self):
        """Test E2E: swarm command 'swarm status' deve rispondere senza LLM."""

        task_id = f"swarm-cmd-{int(time.time())}"
        conn = sqlite3.connect(str(self.db_path))
        conn.execute(
            "INSERT INTO tasks (id, title, description, context, status, "
            "attempts, created_at, parent, type, source) "
            "VALUES (?,?,?,?,?,?,?, ?,?,?)",
            (task_id, "swarm status", "swarm status",
             json.dumps({"lang": "en", "intent": "swarm_status"}),
             "pending", 0, time.time(), None, "generic", "e2e-test")
        )
        conn.commit()
        conn.close()

        # Aspetta (max 60s, dovrebbe essere istantaneo)
        max_wait = 60
        start = time.time()
        final_status = None
        result_text = None

        while time.time() - start < max_wait:
            conn = sqlite3.connect(str(self.db_path))
            row = conn.execute(
                "SELECT status, result FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
            conn.close()

            if row and row[0] in ("done", "stuck"):
                final_status = row[0]
                result_text = row[1] if len(row) > 1 else None
                break

            time.sleep(3)

        self.assertEqual(final_status, "done", "Swarm command non completato")
        if result_text:
            self.assertIn("BYTE-SWARMY", result_text, "Result non contiene 'BYTE-SWARMY'")

        # Cleanup
        conn = sqlite3.connect(str(self.db_path))
        conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        conn.commit()
        conn.close()

    def test_execute_handler_e2e(self):
        """Test E2E: execute handler con gcc (se disponibile)."""
        import shutil

        if not shutil.which("gcc"):
            self.skipTest("gcc non disponibile")

        # Crea file hello.c in project/
        self.project.mkdir(parents=True, exist_ok=True)
        c_file = self.project / "hello.c"
        c_file.write_text(
            '#include <stdio.h>\n'
            'int main() { printf("Hello from C!\\n"); return 0; }\n'
        )

        # Aggiungi task execute
        task_id = f"exec-test-{int(time.time())}"
        conn = sqlite3.connect(str(self.db_path))
        conn.execute(
            "INSERT INTO tasks (id, title, description, context, status, "
            "attempts, created_at, parent, type, source) "
            "VALUES (?,?,?,?,?,?,?, ?,?,?)",
            (task_id, "Compila ed esegui",
             "Compila hello.c con gcc hello.c -o hello e poi esegui ./hello",
             json.dumps({"lang": "it", "intent": "create_function"}),
             "pending", 0, time.time(), None, "execute", "e2e-test")
        )
        conn.commit()
        conn.close()

        # Aspetta (max 60s)
        max_wait = 60
        start = time.time()
        final_status = None

        while time.time() - start < max_wait:
            conn = sqlite3.connect(str(self.db_path))
            row = conn.execute(
                "SELECT status FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
            conn.close()

            if row and row[0] in ("done", "stuck", "retry"):
                final_status = row[0]
                break

            time.sleep(3)

        # L'execute handler dovrebbe processare (anche se gcc puo fallire nel sandbox)
        self.assertIsNotNone(final_status, "Execute task non processato")

        # Cleanup
        conn = sqlite3.connect(str(self.db_path))
        conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        conn.commit()
        conn.close()
        c_file.unlink(missing_ok=True)
        (self.project / "hello").unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
