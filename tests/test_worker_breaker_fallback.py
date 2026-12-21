# -*- coding: utf-8 -*-
"""G — il circuit breaker non deve buttare via un file già scritto.

Se almeno una scrittura è andata a buon fine, lo stop del breaker è una
"fine anticipata non verificata", non un ERROR: il runner/verificatore
deciderà sui marker e sui test. Offline, zero LLM.
"""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.memory import AgentMemory  # noqa: E402
from CORE.ollama_client import ModelClient  # noqa: E402
from CORE.tools import ToolSet  # noqa: E402
from CORE.worker import Worker  # noqa: E402

logger = logging.getLogger("test-worker-breaker-fallback")
logger.addHandler(logging.NullHandler())


class _ScriptedModel:
    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []

    def call_streaming(self, **kwargs):
        self.prompts.append(str(kwargs.get("prompt", "")))
        if self.replies:
            return self.replies.pop(0)
        return json.dumps({"thought": "fine", "action": "none", "args": [],
                           "done": True, "result": "fatto"})


def _reply(action, *args):
    return json.dumps({"thought": action, "action": action,
                       "args": list(args), "done": False})


def _make_worker(tmp_path, replies):
    project = tmp_path / "project"
    state = tmp_path / "state"
    project.mkdir()
    state.mkdir()
    cfg = {
        "paths": {"project_root": str(project), "state_dir": str(state)},
        "routing": {"max_file_size_readable": 50_000, "timeout_bash": 5},
        "security": {"enabled": True, "max_output_chars": 5_000,
                     "max_file_size_write": 200_000,
                     "max_file_size_bytes": 2_000_000,
                     "max_memory_mb": 256},
    }
    tools = ToolSet(cfg, logger)
    memory = AgentMemory("breaker-fallback", state, None, logger)
    return Worker("breaker-fallback", "worker_coder", tools, memory,
                  _ScriptedModel(replies), logger,
                  enable_test_generation=False), memory


def test_patch_code_due_argomenti_diventa_write_file(tmp_path):
    """Il 3B chiama patch_code(path, contenuto) con 2 argomenti: va
    trattato come write_file, senza streak di ERROR ne' breaker."""
    replies = [
        _reply("patch_code", "math.py",
               "def add(a, b):\n    return a + b\n"),
        json.dumps({"thought": "fatto", "action": "none", "args": [],
                    "done": True, "result": "creato"}),
    ]
    worker, memory = _make_worker(tmp_path, replies)
    project = tmp_path / "project"
    (project / "math.py").write_text("# math utils\n", encoding="utf-8")

    result = worker.execute({
        "id": "patch-2args",
        "title": "Crea add",
        "description": "Scrivi add in math.py",
        "allow_unverified_done": True,
    })

    assert not result.startswith("ERROR"), result
    assert "def add" in (project / "math.py").read_text(encoding="utf-8")
    assert not any(e.get("type") == "repeated_tool_failure"
                   for e in memory.short_term)


def test_letture_ripetute_dopo_write_non_scattano_breaker(tmp_path):
    """Una scrittura riuscita azzera i contatori di ripetizione: rileggere
    lo stesso path dopo una modifica non e' 'stesso risultato'."""
    replies = [
        _reply("read_file", "a.py"),
        _reply("write_file", "a.py", "def add(a, b):\n    return a + b\n"),
        _reply("read_file", "a.py"),
        _reply("read_file", "a.py"),
        json.dumps({"thought": "fatto", "action": "none", "args": [],
                    "done": True, "result": "creato"}),
    ]
    records: list[str] = []

    class _Capture(logging.Handler):
        def emit(self, record):
            records.append(record.getMessage())

    handler = _Capture()
    logger.addHandler(handler)
    try:
        worker, memory = _make_worker(tmp_path, replies)
        (tmp_path / "project" / "a.py").write_text("x = 1\n", encoding="utf-8")
        result = worker.execute({
            "id": "read-after-write",
            "title": "Crea add",
            "description": "Scrivi add in a.py",
            "allow_unverified_done": True,
        })
    finally:
        logger.removeHandler(handler)

    assert not result.startswith("ERROR"), result
    assert not any("circuit breaker" in m.lower() for m in records), records
    assert not any(e.get("type", "").startswith("circuit_breaker")
                   for e in memory.short_term)


def test_tool_bool_diventa_str_senza_attributeerror(tmp_path):
    """verify_file_contains ritorna bool: il loop ReAct non deve crashare
    con AttributeError su .startswith() (eval-arch-01)."""
    replies = [
        _reply("write_file", "state.py", "class State:\n    pass\n"),
        _reply("verify_file_contains", "state.py", "class State"),
        json.dumps({"thought": "verificato", "action": "none", "args": [],
                    "done": True, "result": "fatto"}),
    ]
    worker, _memory = _make_worker(tmp_path, replies)
    result = worker.execute({
        "id": "verify-bool",
        "title": "Refactoring class",
        "description": "Refactorizza state.py con il pattern CLASS.",
        "allow_unverified_done": True,
    })
    assert not result.startswith("ERROR"), result
    assert (tmp_path / "project" / "state.py").is_file()


def test_breaker_stop_dopo_write_restituisce_completed(tmp_path):
    patch = _reply("patch_code", "calcolo.py", "manca", "x")
    replies = [
        _reply("write_file", "calcolo.py",
               "def add(a, b):\n    return a + b\n"),
        patch, patch, patch,      # 3 ripetizioni -> breaker
        patch, patch, patch,      # 3 retry bloccati -> stop terminale
    ]
    worker, memory = _make_worker(tmp_path, replies)

    result = worker.execute({
        "id": "breaker-fallback",
        "title": "Crea add",
        "description": "Scrivi add in calcolo.py",
        "allow_unverified_done": True,
    })

    assert result.startswith("COMPLETED"), result
    assert "fallback" in result.lower()
    assert (tmp_path / "project" / "calcolo.py").is_file()
    assert any(e.get("type") == "fallback_done"
               for e in list(memory.short_term))


def test_write_ripetuta_con_successo_non_attiva_il_breaker(tmp_path):
    """Scrivere 3 volte lo stesso contenuto è idempotente, non un loop."""
    write = _reply("write_file", "calcolo.py",
                   "def add(a, b):\n    return a + b\n")
    done = json.dumps({"thought": "fine", "action": "none", "args": [],
                       "done": True, "result": "fatto"})
    worker, memory = _make_worker(tmp_path, [write, write, write, done])

    result = worker.execute({
        "id": "write-idempotente",
        "title": "Crea add",
        "description": "Scrivi add in calcolo.py",
        "allow_unverified_done": True,
    })

    assert not result.startswith("ERROR"), result
    assert (tmp_path / "project" / "calcolo.py").is_file()
    assert not any(e.get("type", "").startswith("circuit_breaker")
                   for e in list(memory.short_term))


def test_add_docstring_success_counts_as_written_for_fallback(tmp_path):
    """Se add_docstring scrive con successo ma il modello non fa done,
    il fallback deve dichiarare COMPLETED (non ERROR max steps)."""
    project = tmp_path / "project"
    state = tmp_path / "state"
    (project / "utils").mkdir(parents=True)
    (project / "utils" / "greet.py").write_text(
        "def greet(name):\n    return f'Hi {name}'\n", encoding="utf-8")
    state.mkdir()
    cfg = {
        "paths": {"project_root": str(project), "state_dir": str(state)},
        "routing": {"max_file_size_readable": 50_000, "timeout_bash": 5},
        "security": {"enabled": True, "max_output_chars": 5_000,
                     "max_file_size_write": 200_000,
                     "max_file_size_bytes": 2_000_000,
                     "max_memory_mb": 256},
    }
    tools = ToolSet(cfg, logger)
    memory = AgentMemory("doc-fallback", state, None, logger)
    # add_docstring poi azioni read-only TUTTE DIVERSE (mai done) -> max steps
    replies = [_reply("add_docstring", "utils/greet.py", "greet", "Saluta per nome.")]
    for i in range(40):
        replies.append(_reply("search", f"tok{i}", "."))

    class _NeverDone:
        def __init__(self, rs): self.rs = list(rs); self.i = 0
        def call_streaming(self, **kw):
            if self.rs: return self.rs.pop(0)
            self.i += 1
            return _reply("search", f"extra{self.i}", ".")

    worker = Worker("doc-fallback", "worker_coder", tools, memory,
                    _NeverDone(replies), logger, enable_test_generation=False)

    worker = Worker("doc-fallback", "worker_coder", tools, memory,
                    _NeverDone(replies), logger, enable_test_generation=False)
    result = worker.execute({
        "id": "doc-fallback",
        "title": "Patch: aggiungi docstring a funzione esistente",
        "description": "Aggiungi una docstring alla funzione greet in utils/greet.py.",
        "allow_unverified_done": True,
    })
    assert result.startswith("COMPLETED"), result
    assert "def greet" in (project / "utils" / "greet.py").read_text()


def test_gui_plugin_blocca_write_incompleto(tmp_path):
    """Plugin py-gui: write_file di main.py senza class/QApplication viene rifiutato."""
    project = tmp_path / "project"
    state = tmp_path / "state"
    project.mkdir(); state.mkdir()
    cfg = {
        "paths": {"project_root": str(project), "state_dir": str(state)},
        "routing": {"max_file_size_readable": 50_000, "timeout_bash": 5},
        "security": {"enabled": True, "max_output_chars": 5_000,
                     "max_file_size_write": 200_000,
                     "max_file_size_bytes": 2_000_000,
                     "max_memory_mb": 256},
    }
    tools = ToolSet(cfg, logger)
    memory = AgentMemory("gui-guard", state, None, logger)
    w = Worker("gui-guard", "worker_coder", tools, memory,
               _ScriptedModel([]), logger, enable_test_generation=False)
    w._active_plugin = {"id": "py-gui"}
    w._plugin_allowlist = set(tools.allowed_tools())
    bad = w._call_tool("write_file", ["main.py", "def on_click(self):\n    print('x')\n"])
    assert bad.startswith("ERROR:")
    assert "incomplete PyQt GUI" in bad
    assert not (project / "main.py").exists()
    good = "from PyQt6.QtWidgets import QApplication, QMainWindow\nclass W(QMainWindow):\n    pass\napp=QApplication([])\n"
    ok = w._call_tool("write_file", ["main.py", good])
    assert ok.startswith("OK:")


def test_meta_tool_hint_disponibile_anche_per_i_plugin(tmp_path):
    # Il percorso del loop intercetta il meta-tool PRIMA della allow-list.
    assert "read_file" in Worker._meta_action_hint("change_approach")
    assert Worker._meta_action_hint("write_file") == ""


def test_blocked_retry_hint_docstring_punta_ad_add_docstring(tmp_path):
    """Quando il breaker blocca patch_code su un task docstring, l'hint
    deve indicare add_docstring con esempio JSON (generico, no nomi hardcoded)."""
    patch = _reply("patch_code", "utils/greet.py", "def greet(name):", "doc")
    replies = [patch, patch, patch,  # 3x -> blocca patch_code
               patch]                 # 4a -> entra nel branch blocked_actions
    # model che cattura i prompt
    project = tmp_path / "project"
    state = tmp_path / "state"
    project.mkdir()
    state.mkdir()
    (project / "utils").mkdir()
    (project / "utils" / "greet.py").write_text("def greet(name):\n    return f'Hi {name}'\n", encoding="utf-8")
    cfg = {
        "paths": {"project_root": str(project), "state_dir": str(state)},
        "routing": {"max_file_size_readable": 50_000, "timeout_bash": 5},
        "security": {"enabled": True, "max_output_chars": 5_000,
                     "max_file_size_write": 200_000,
                     "max_file_size_bytes": 2_000_000,
                     "max_memory_mb": 256},
    }
    tools = ToolSet(cfg, logger)
    memory = AgentMemory("breaker-doc", state, None, logger)

    class _Cap:
        def __init__(self, rs):
            self.rs = list(rs)
            self.prompts = []
        def call_streaming(self, **kw):
            self.prompts.append(str(kw.get("prompt", "")))
            if self.rs:
                return self.rs.pop(0)
            return json.dumps({"thought":"fine","action":"none","args":[],"done":True,"result":"ok"})

    model = _Cap(replies)
    worker = Worker("breaker-doc", "worker_coder", tools, memory, model, logger,
                    enable_test_generation=False)
    worker.execute({
        "id": "doc-task",
        "title": "Patch: aggiungi docstring a funzione esistente",
        "description": "Aggiungi una docstring alla funzione greet in utils/greet.py.",
        "allow_unverified_done": True,
    })
    blocked_prompts = [p for p in model.prompts if "circuit breaker" in p.lower()]
    assert blocked_prompts, f"nessun prompt di breaker: {model.prompts[-2:]}"
    joined = "\n".join(blocked_prompts)
    assert "add_docstring" in joined
    assert '"action":"add_docstring"' in joined or '"action": "add_docstring"' in joined
    assert "function_name" in joined


def test_breaker_scatta_con_stesso_tool_e_args_diversi(tmp_path):
    """patch_code fallisce 3 volte con old_text DIVERSI: non è la stessa
    azione, ma è sempre lo stesso tool che non funziona. Il breaker deve
    scattare lo stesso e indirizzare verso add_docstring."""
    project = tmp_path / "project"
    state = tmp_path / "state"
    (project / "utils").mkdir(parents=True)
    (project / "utils" / "greet.py").write_text(
        "def greet(name):\n    return f'Hi {name}'\n", encoding="utf-8")
    state.mkdir()
    cfg = {
        "paths": {"project_root": str(project), "state_dir": str(state)},
        "routing": {"max_file_size_readable": 50_000, "timeout_bash": 5},
        "security": {"enabled": True, "max_output_chars": 5_000,
                     "max_file_size_write": 200_000,
                     "max_file_size_bytes": 2_000_000,
                     "max_memory_mb": 256},
    }
    tools = ToolSet(cfg, logger)
    memory = AgentMemory("breaker-args", state, None, logger)
    replies = [
        _reply("patch_code", "utils/greet.py", "old_a", "x"),
        _reply("patch_code", "utils/greet.py", "old_b", "x"),
        _reply("patch_code", "utils/greet.py", "old_c", "x"),
        _reply("patch_code", "utils/greet.py", "old_d", "x"),  # bloccato
        _reply("add_docstring", "utils/greet.py", "greet",
               "Saluta la persona per nome."),
        json.dumps({"thought": "fatto", "action": "none", "args": [],
                    "done": True, "result": "docstring aggiunta"}),
    ]

    class _Cap:
        def __init__(self, rs):
            self.rs = list(rs)
            self.prompts = []

        def call_streaming(self, **kw):
            self.prompts.append(str(kw.get("prompt", "")))
            if self.rs:
                return self.rs.pop(0)
            return json.dumps({"thought": "fine", "action": "none",
                               "args": [], "done": True, "result": "ok"})

    model = _Cap(replies)
    worker = Worker("breaker-args", "worker_coder", tools, memory, model,
                    logger, enable_test_generation=False)
    result = worker.execute({
        "id": "breaker-args",
        "title": "Patch: aggiungi docstring a funzione esistente",
        "description": "Aggiungi una docstring alla funzione greet in "
                       "utils/greet.py.",
        "allow_unverified_done": True,
    })

    assert not result.startswith("ERROR"), result
    text = (project / "utils" / "greet.py").read_text()
    assert '"""' in text or "'''" in text, text
    joined = "\n".join(model.prompts)
    # Il breaker/retry-exhaustion deve essere visibile (messaggio evoluto nel tempo).
    assert any(s in joined.lower() for s in [
        "failed 3 times", "after 3 attempts", "retries exhausted",
        "replan", "circuit breaker", "repeated tool failure",
    ]), joined[-1500:]
    # Deve aver provato il fallback suggerito.
    assert "add_docstring" in joined


def test_write_file_resta_disponibile_dopo_3_placeholder(tmp_path):
    """Il breaker non deve bloccare write_file: è l'unico modo per correggere
    uno stub sbagliato. Dopo 3 placeholder il 4° write valido deve passare."""
    write_bad1 = _reply("write_file", "calcolo.py", "code...")
    write_bad2 = _reply("write_file", "calcolo.py", "new_content")
    write_bad3 = _reply("write_file", "calcolo.py", "docstring_added")
    write_ok = _reply("write_file", "calcolo.py",
                      "def add(a, b):\n    return a + b\n")
    done = json.dumps({"thought": "fatto", "action": "none", "args": [],
                       "done": True, "result": "fatto"})
    worker, memory = _make_worker(
        tmp_path, [write_bad1, write_bad2, write_bad3, write_ok, done])

    result = worker.execute({
        "id": "write-recovery",
        "title": "Crea add",
        "description": "Scrivi add in calcolo.py",
        "allow_unverified_done": True,
    })

    assert not result.startswith("ERROR"), result
    assert "def add" in (tmp_path / "project" / "calcolo.py").read_text()
    assert not any(e.get("type") == "circuit_breaker_stop"
                   for e in list(memory.short_term))


def test_write_file_rifiuta_placeholder_lungo_copiato(tmp_path):
    """Un file .py lungo ma con la frase segnaposto della SKILL non è
    codice vero: va rifiutato, altrimenti il marker GUI passa per caso."""
    project = tmp_path / "project"
    state = tmp_path / "state"
    project.mkdir()
    state.mkdir()
    cfg = {
        "paths": {"project_root": str(project), "state_dir": str(state)},
        "routing": {"max_file_size_readable": 50_000, "timeout_bash": 5},
        "security": {"enabled": True, "max_output_chars": 5_000,
                     "max_file_size_write": 200_000,
                     "max_file_size_bytes": 2_000_000,
                     "max_memory_mb": 256},
    }
    tools = ToolSet(cfg, logger)
    bad = (
        "from PyQt6.QtWidgets import QApplication, QMainWindow\n"
        "class W(QMainWindow):\n"
        "    pass\n"
        "# ...template completo...\n"
        "app = QApplication([])\n"
    )
    res = tools.write_file("main.py", bad)
    assert res.startswith("ERROR:"), res
    assert "placeholder" in res.lower(), res
    assert not (project / "main.py").exists()


def test_meta_tool_inventato_riceve_hint_concreto(tmp_path):
    worker, _memory = _make_worker(tmp_path, [])

    result = worker._call_tool("change_approach", [])

    assert result.startswith("ERROR")
    assert "read_file" in result
    assert "patch_code" in result


def test_breaker_stop_senza_write_resta_error(tmp_path):
    patch = _reply("patch_code", "calcolo.py", "manca", "x")
    replies = [patch, patch, patch, patch, patch, patch]
    worker, _memory = _make_worker(tmp_path, replies)

    result = worker.execute({
        "id": "breaker-no-write",
        "title": "Patch impossibile",
        "description": "Applica una patch che non esiste.",
    })

    assert result.startswith("ERROR"), result


def test_tool_bloccato_concede_un_solo_retry(tmp_path):
    """Dopo il blocco duro non si concedono 3 retry: il secondo tentativo
    sullo stesso tool chiude subito con un esito chiaro."""
    patch = _reply("patch_code", "calcolo.py", "manca", "x")
    replies = [patch, patch, patch, patch, patch, patch]
    worker, memory = _make_worker(tmp_path, replies)

    result = worker.execute({
        "id": "breaker-one-retry",
        "title": "Patch impossibile",
        "description": "Applica una patch che non esiste.",
    })

    assert result.startswith("ERROR"), result
    blocked = [e for e in memory.short_term
               if e.get("type") == "circuit_breaker_blocked_retry"]
    assert len(blocked) == 1, blocked
    prompts = "\n".join(worker.models.prompts).replace(" ", "")
    assert '"action":"write_file"' in prompts, prompts[-1200:]


def test_patch_su_file_inesistente_suggerisce_write_file(tmp_path):
    """patch_code su un file che non esiste non deve far spendere step:
    il modello riceve l'ordine di creare il file con write_file."""
    done = json.dumps({"thought": "fatto", "action": "none", "args": [],
                       "done": True, "result": "creato"})
    replies = [
        _reply("patch_code", "nuovo.py", "vecchio", "nuovo"),
        _reply("write_file", "nuovo.py", "def f():\n    return 1\n"),
        done,
    ]
    worker, memory = _make_worker(tmp_path, replies)

    result = worker.execute({
        "id": "patch-missing",
        "title": "Crea modulo nuovo.py",
        "description": "Crea il file nuovo.py con la funzione f.",
        "allow_unverified_done": True,
    })

    assert not result.startswith("ERROR"), result
    assert (tmp_path / "project" / "nuovo.py").is_file()
    prompts = "\n".join(worker.models.prompts)
    assert "WRITE FIRST" in prompts, prompts[-1200:]
    assert '"action":"write_file"' in prompts.replace(" ", "")


def test_write_first_blocca_letture_e_forza_write(tmp_path):
    """Dopo 3 letture senza scrittura il worker nega le successive e
    chiede write_file, invece di arrivare a max steps con 0 righe."""
    replies = [_reply("read_file", f"a{i}.py") for i in range(1, 6)]
    replies.append(_reply("write_file", "main.py",
                          "def main():\n    return 1\n"))
    replies.append(json.dumps({"thought": "fatto", "action": "none",
                               "args": [], "done": True,
                               "result": "creato"}))
    worker, memory = _make_worker(tmp_path, replies)
    project = tmp_path / "project"
    for i in range(1, 6):
        (project / f"a{i}.py").write_text("x = 1\n", encoding="utf-8")

    result = worker.execute({
        "id": "write-first",
        "title": "Crea main.py",
        "description": "Crea il file main.py con la funzione main.",
        "allow_unverified_done": True,
    })

    assert not result.startswith("ERROR"), result
    assert (project / "main.py").is_file()
    prompts = "\n".join(worker.models.prompts)
    assert "WRITE FIRST" in prompts, prompts[-1200:]
    assert any(e.get("type") == "write_first_block"
               for e in memory.short_term)


def test_write_first_refactor_suggerisce_patch_code(tmp_path):
    """Task di refactor: il write-first deve puntare a patch_code, non a
    write_file, perché il task modifica un file esistente."""
    replies = [_reply("read_file", f"r{i}.py") for i in range(1, 4)]
    replies.append(_reply("read_file", "r4.py"))
    worker, memory = _make_worker(tmp_path, replies)
    project = tmp_path / "project"
    for i in range(1, 5):
        (project / f"r{i}.py").write_text("x = 1\n", encoding="utf-8")

    result = worker.execute({
        "id": "write-first-refactor",
        "title": "Estrai metodo da funzione lunga",
        "description": "Refactor: estrai la logica di validazione in una funzione "
                        "separata validate_input.",
        "allow_unverified_done": True,
    })

    assert not result.startswith("ERROR"), result
    prompts = "\n".join(worker.models.prompts)
    assert "patch_code" in prompts, prompts[-1200:]
    assert "create the complete file with write_file" not in prompts


def test_write_first_non_scatta_dopo_una_scrittura(tmp_path):
    """Dopo una scrittura riuscita le letture sono di nuovo libere."""
    replies = [_reply("write_file", "main.py", "def main():\n    return 1\n")]
    replies += [_reply("read_file", f"c{i}.py") for i in range(1, 6)]
    replies.append(json.dumps({"thought": "fatto", "action": "none",
                               "args": [], "done": True,
                               "result": "creato"}))
    worker, memory = _make_worker(tmp_path, replies)
    project = tmp_path / "project"
    for i in range(1, 6):
        (project / f"c{i}.py").write_text("x = 1\n", encoding="utf-8")

    result = worker.execute({
        "id": "write-first-reset",
        "title": "Crea main.py",
        "description": "Crea il file main.py con la funzione main.",
        "allow_unverified_done": True,
    })

    assert not result.startswith("ERROR"), result
    assert not any(e.get("type") == "write_first_block"
                   for e in memory.short_term)


def test_write_first_patch_non_conta_letture_prima_di_contenuto(tmp_path):
    """Per patch_code serve contenuto pertinente prima di pretendere match."""
    replies = [
        _reply("list_files", "."),
        _reply("list_refs"),
        _reply("read_file", "utils/greet.py"),
        _reply("read_file", "a.py"),
        _reply("read_file", "b.py"),
        json.dumps({"thought": "fatto", "action": "none", "args": [],
                    "done": True, "result": "ok"}),
    ]
    worker, memory = _make_worker(tmp_path, replies)
    project = tmp_path / "project"
    (project / "utils").mkdir(exist_ok=True)
    (project / "utils" / "greet.py").write_text(
        "def greet(name):\n    return name\n", encoding="utf-8")
    (project / "a.py").write_text("x = 1\n", encoding="utf-8")
    (project / "b.py").write_text("x = 2\n", encoding="utf-8")

    result = worker.execute({
        "id": "write-first-patch-ready",
        "title": "Estrai metodo da funzione lunga",
        "description": "Refactor: estrai la logica in una funzione validate_input.",
        "allow_unverified_done": True,
    })

    assert not result.startswith("ERROR"), result
    assert not any(e.get("type") == "write_first_block"
                   for e in memory.short_term)


def test_write_first_patch_hint_contiene_sorgente_reale_e_fallback(tmp_path):
    """WRITE_FIRST patch_code: contenuto reale + patch + fallback + verify."""
    replies = [_reply("read_file", "utils/greet.py")]
    replies += [_reply("read_file", f"x{i}.py") for i in range(1, 5)]
    worker, memory = _make_worker(tmp_path, replies)
    project = tmp_path / "project"
    (project / "utils").mkdir(exist_ok=True)
    (project / "utils" / "greet.py").write_text(
        "def greet(name):\n    return f'Hi {name}'\n", encoding="utf-8")
    for i in range(1, 5):
        (project / f"x{i}.py").write_text("x = 1\n", encoding="utf-8")

    result = worker.execute({
        "id": "write-first-patch-hint",
        "title": "Modifica funzione",
        "description": "Modifica utils/greet.py con patch_code minimale.",
        "allow_unverified_done": True,
    })

    assert not result.startswith("ERROR"), result
    assert any(e.get("type") == "write_first_block" for e in memory.short_term)
    prompts = "\n".join(worker.models.prompts).replace(" ", "")
    assert "REALSOURCEEXCERPT" in prompts
    assert "defgreet(name):" in prompts
    assert '"action":"patch_code"' in prompts
    assert '"action":"write_file"' in prompts
    assert "fallbackpatch_code→write_file" in prompts
    assert '"action":"verify_file_contains"' in prompts
    assert "defgreet" in prompts  # marker verificabile inferito, non inventato


def test_write_first_chiude_dopo_due_letture_bloccate(tmp_path):
    """Se il modello insiste solo con letture, il worker chiude con un
    errore esplicito: niente max steps anonimo."""
    replies = [_reply("read_file", f"b{i}.py") for i in range(1, 8)]
    worker, memory = _make_worker(tmp_path, replies)
    project = tmp_path / "project"
    for i in range(1, 8):
        (project / f"b{i}.py").write_text("x = 1\n", encoding="utf-8")

    result = worker.execute({
        "id": "write-first-stop",
        "title": "Crea main.py",
        "description": "Crea il file main.py con la funzione main.",
    })

    assert result.startswith("ERROR"), result
    assert "write-first" in result.lower(), result
    blocked = [e for e in memory.short_term
               if e.get("type") == "write_first_block"]
    assert len(blocked) == 2, blocked


def test_write_first_dedupe_stesso_path_non_blocca(tmp_path):
    """Rileggere lo stesso file a fette diverse non consuma il budget
    write-first (misurato su api-01: deny dopo 3 slice dello stesso file)."""
    replies = [
        _reply("read_file_slice", "api.py", 1, 10),
        _reply("read_file_slice", "api.py", 11, 20),
        _reply("read_file_slice", "api.py", 21, 30),
        _reply("read_file_slice", "api.py", 5, 15),
        _reply("write_file", "main.py", "def main():\n    pass\n"),
    ]
    worker, memory = _make_worker(tmp_path, replies)
    project = tmp_path / "project"
    (project / "api.py").write_text("x = 1\n" * 30, encoding="utf-8")

    result = worker.execute({
        "id": "write-first-dedupe",
        "title": "Usa api.py",
        "description": "Crea main.py usando api.py come riferimento.",
        "allow_unverified_done": True,
    })

    assert not result.startswith("ERROR"), result
    assert (project / "main.py").is_file()
    assert not any(e.get("type") == "write_first_block"
                   for e in list(memory.short_term))


def test_done_rifiutato_se_manca_marker_segnale_nel_file_scritto(tmp_path):
    """Marker gate: done=true senza pyqtSignal nel file scritto viene
    respinto; dopo la riscrittura con il segnale il done passa."""
    senza = (
        "from PyQt6.QtWidgets import QApplication, QWidget\n\n"
        "class MainWindow(QWidget):\n    pass\n\n"
        "app = QApplication([])\n"
    )
    con_segnale = (
        "from PyQt6.QtCore import pyqtSignal\n"
        "from PyQt6.QtWidgets import QApplication, QWidget\n\n"
        "class MainWindow(QWidget):\n"
        "    changed = pyqtSignal(str)\n\n"
        "app = QApplication([])\n"
    )
    done = json.dumps({"thought": "fine", "action": "none", "args": [],
                       "done": True, "result": "fatto"})
    replies = [
        _reply("write_file", "main.py", senza),
        done,  # marker assente -> done rifiutato dal gate
        _reply("write_file", "main.py", con_segnale),
        done,  # marker presente -> done accettato
    ]
    worker, memory = _make_worker(tmp_path, replies)

    result = worker.execute({
        "id": "marker-gate",
        "title": "Finestra con segnali e slot",
        "description": "Crea una finestra PyQt6 con segnali custom e slot collegati.",
        "allow_unverified_done": True,
    })

    assert not result.startswith("ERROR"), result
    content = (tmp_path / "project" / "main.py").read_text(encoding="utf-8")
    assert "pyqtSignal" in content
    assert any(e.get("type") == "missing_required_marker"
               for e in list(memory.short_term))


def test_skill_single_shot_gui_segnale_scrive_file_con_pyqtSignal(tmp_path):
    """Fase B: task segnali + skill pyqt6 -> corsia single-shot (no JSON)."""
    worker, memory = _make_worker(tmp_path, [])
    raw = ("from PyQt6.QtCore import pyqtSignal\n"
           "from PyQt6.QtWidgets import QApplication, QWidget\n\n"
           "class MainWindow(QWidget):\n"
           "    changed = pyqtSignal(str)\n\n"
           "app = QApplication([])\n")

    class _SingleShotModel(ModelClient):
        def __init__(self):
            pass

        def call(self, **kwargs):
            return raw

    worker.models = _SingleShotModel()
    result = worker.execute({
        "id": "skill-single-shot",
        "title": "Finestra con segnali e slot",
        "description": "Crea una finestra PyQt6 con segnali custom e slot collegati.",
        "allow_unverified_done": True,
    })

    assert result.startswith("File scritto in corsia skill single-shot"), result
    content = (tmp_path / "project" / "main.py").read_text(encoding="utf-8")
    assert "pyqtSignal" in content


def test_skill_single_shot_gui_layout_scrive_senza_imporre_pyqtSignal(tmp_path):
    """Corsia allargata: gui-02 (segnali senza 'custom') entra nella lane
    ma senza enforcement pyqtSignal — il suo marker e' il layout."""
    worker, _memory = _make_worker(tmp_path, [])
    raw = ("from PyQt6.QtWidgets import QLineEdit, QPushButton, QVBoxLayout, "
           "QWidget, QLabel\n\n"
           "class Widget(QWidget):\n"
           "    def __init__(self):\n"
           "        super().__init__()\n"
           "        layout = QVBoxLayout(self)\n"
           "        self.edit = QLineEdit()\n"
           "        self.button = QPushButton('Vai')\n"
           "        self.label = QLabel('')\n"
           "        layout.addWidget(self.edit)\n")

    class _CallModel(ModelClient):
        def __init__(self):
            pass

        def call(self, **kwargs):
            return raw

    worker.models = _CallModel()
    result = worker.execute({
        "id": "skill-single-shot-layout",
        "title": "Widget con layout verticale e segnali",
        "description": "Crea un widget PyQt6 con QVBoxLayout, un QLineEdit "
                       "e un QPushButton che aggiorna una QLabel.",
        "allow_unverified_done": True,
    })

    assert result.startswith("File scritto in corsia skill single-shot"), result
    content = (tmp_path / "project" / "main.py").read_text(encoding="utf-8")
    assert "QVBoxLayout" in content


def test_skill_single_shot_slot_riempie_template_esistente(tmp_path):
    """Task @@slot: la lane riceve il contenuto attuale e scrive la
    versione completa con la funzione richiesta (niente patch_code)."""
    worker, _memory = _make_worker(tmp_path, [])
    project = tmp_path / "project"
    (project / "main.py").write_text(
        "# @@slot: greet\n\n"
        "def main():\n    pass\n\n"
        "if __name__ == \"__main__\":\n    main()\n",
        encoding="utf-8")
    raw = ("def greet():\n"
           "    print('Hello, World!')\n\n"
           "def main():\n    greet()\n\n"
           "if __name__ == \"__main__\":\n    main()\n")

    class _CallModel(ModelClient):
        def __init__(self):
            pass

        def call(self, **kwargs):
            return raw

    worker.models = _CallModel()
    result = worker.execute({
        "id": "skill-single-shot-slot",
        "title": "Riempi uno slot function in un template",
        "description": "Dato un template con # @@slot: greet, riempi lo slot "
                       "con una funzione greet.",
        "allow_unverified_done": True,
    })

    assert result.startswith("File scritto in corsia skill single-shot"), result
    content = (tmp_path / "project" / "main.py").read_text(encoding="utf-8")
    assert "def greet" in content
    assert "def main" in content
