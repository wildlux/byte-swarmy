# -*- coding: utf-8 -*-
"""A5 — plugin nel Worker: tool, prompt e allow-list (offline, zero LLM).

Un plugin attivo deve:
- aggiungere i suoi tool alla lista esposta al modello;
- iniettare il proprio system prompt in OGNI step;
- bloccare i tool fuori dalla allow-list del plugin;
- non attivarsi per task che non lo citano.
"""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.memory import AgentMemory  # noqa: E402
from CORE.plugins import PluginRegistry  # noqa: E402
from CORE.tools import ToolSet  # noqa: E402
from CORE.worker import Worker  # noqa: E402

logger = logging.getLogger("test-worker-plugins")
logger.addHandler(logging.NullHandler())


class _ScriptedModel:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def call_streaming(self, **kwargs):
        self.calls.append({"prompt": kwargs.get("prompt", ""),
                           "system": kwargs.get("system", "")})
        if self.replies:
            return self.replies.pop(0)
        return json.dumps({"thought": "fine", "action": "none", "args": [],
                           "done": True, "result": "fatto"})

    def call(self, **kwargs):
        return next(iter(self.call_streaming(**kwargs)), "")


def _done(text="fatto"):
    return json.dumps({"thought": "chiudo", "action": "none", "args": [],
                       "done": True, "result": text})


def _action(name, *args):
    return json.dumps({"thought": name, "action": name, "args": list(args),
                       "done": False})


def _registry(tmp_path, enabled=True):
    plugin_dir = tmp_path / "plugins" / "gui-test"
    plugin_dir.mkdir(parents=True)
    manifest = {
        "id": "gui-test",
        "name": "GUI Test",
        "description": "Plugin di prova per finestre desktop.",
        "version": "0.1.0",
        "keywords": ["gui-test", "finestra", "pyqt6"],
        "tools": ["read_file", "write_file", "run_test_suite", "list_refs",
                  "api_lookup"],
        "skills": [],
        "permissions": ["read", "write", "test"],
        "system_prompt": "PLUGIN_RULE: usa solo i tool dichiarati dal plugin.",
        "enabled": bool(enabled),
    }
    (plugin_dir / "plugin.json").write_text(
        json.dumps(manifest), encoding="utf-8")
    registry = PluginRegistry(
        root=tmp_path / "plugins",
        state_file=tmp_path / "state" / "plugins.json",
        skills=[],
    )
    result = registry.scan()
    assert result["errors"] == []
    return registry


def _worker(tmp_path, replies, task, registry):
    project = tmp_path / "project"
    state = tmp_path / "state"
    project.mkdir(exist_ok=True)
    state.mkdir(exist_ok=True)
    cfg = {
        "paths": {"project_root": str(project), "state_dir": str(state)},
        "routing": {"max_file_size_readable": 50_000, "timeout_bash": 5},
        "security": {"enabled": True, "max_output_chars": 5_000,
                     "max_file_size_write": 200_000,
                     "max_file_size_bytes": 2_000_000,
                     "max_memory_mb": 256},
    }
    tools = ToolSet(cfg, logger)
    memory = AgentMemory("plugin-test", state, None, logger)
    model = _ScriptedModel(replies)
    worker = Worker("plugin-test", "worker_coder", tools, memory, model,
                    logger, plugins=registry)
    worker.test_generator = SimpleNamespace(
        generate_and_verify=lambda *a, **k: "OK: skip")
    return worker, model, project


def test_gui_task_attiva_plugin_e_prompt_persistente(tmp_path):
    task = {"id": "a5-1", "title": "Crea una finestra GUI",
            "description": "pyqt6 con un pulsante OK"}
    worker, _model, _project = _worker(tmp_path, [], task, _registry(tmp_path))

    system = worker._build_system(task)
    compact = worker._build_system_compact(4, task)
    selected = worker._classify_task_tools(task)

    assert "## PLUGIN — GUI Test" in system
    assert "PLUGIN_RULE" in system
    assert "## PLUGIN — GUI Test" in compact
    assert "PLUGIN_RULE" in compact
    # Tool del plugin esposti, tool fuori allow-list assenti.
    assert "api=api_lookup" in system
    assert "list_refs" in system
    assert "search=search(pattern,glob)" in system
    assert "git_status" not in system
    assert "bash=run_bash" not in system
    assert {"api", "list_refs", "write", "test", "search"} <= selected
    allowed = worker._plugin_tool_names(worker._match_plugin(task))
    assert {"search", "delete_file", "list_tools", "api_lookup",
            "list_refs", "write_file"} <= allowed
    assert "run_bash" not in allowed


def test_task_normale_non_attiva_plugin(tmp_path):
    task = {"id": "a5-2", "title": "crea main.py",
            "description": "scrivi un file Python"}
    worker, _model, _project = _worker(tmp_path, [], task, _registry(tmp_path))

    system = worker._build_system(task)
    selected = worker._classify_task_tools(task)

    assert "## PLUGIN" not in system
    assert "PLUGIN_RULE" not in system
    assert "api=api_lookup" not in system
    assert "api" not in selected


def test_plugin_disabilitato_non_attiva(tmp_path):
    task = {"id": "a5-3", "title": "Crea una finestra GUI",
            "description": "pyqt6"}
    registry = _registry(tmp_path)
    registry.set_enabled("gui-test", False)
    worker, _model, _project = _worker(tmp_path, [], task, registry)

    system = worker._build_system(task)
    assert "## PLUGIN" not in system
    assert "PLUGIN_RULE" not in system


def test_allowlist_blocca_tool_fuori_dal_plugin(tmp_path):
    task = {"id": "a5-4", "title": "Crea una finestra GUI",
            "description": "pyqt6 con main.py", "allow_unverified_done": True}
    replies = [
        _action("git_status"),
        _action("write_file", "main.py", "def main():\n    return 1\n"),
        _done("ok"),
    ]
    worker, model, project = _worker(
        tmp_path, replies, task, _registry(tmp_path))

    result = worker.execute(task)

    assert result == "ok"
    assert (project / "main.py").read_text() == "def main():\n    return 1\n"
    denied = [e for e in worker.memory.short_term
              if e.get("type") == "plugin_denied"]
    assert len(denied) == 1
    assert "git_status" in denied[0]["content"]
    # Il modello riceve una spiegazione con la allow-list, non un crash.
    assert any("allow-list" in c["prompt"] for c in model.calls)
