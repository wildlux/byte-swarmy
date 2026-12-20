# -*- coding: utf-8 -*-
"""Test offline per l'edit avanzato (punto 5).

Copre:
- modulo puro ``CORE.advanced_edit``: normalizzazione multi-hunk/range,
  applicazione sequenziale, validazione atomica, diff preview, snapshot;
- ``ToolSet.edit_multi`` / ``edit_range`` / ``edit_file(dry_run=True)``:
  preview senza scritture, apply multi-file, rollback con snapshot,
  rollback automatico se una scrittura fallisce, path safety;
- dispatch Worker scriptato (zero LLM) con azioni ``multi_edit`` e
  ``edit_range`` e ripristino via ``restore_snapshot``;
- contratto azione (``tool_contract.parse_action``) per le forme naturali.
"""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE import advanced_edit  # noqa: E402
from CORE import tool_contract  # noqa: E402
from CORE.memory import AgentMemory  # noqa: E402
from CORE.tools import ToolSet  # noqa: E402
from CORE.worker import Worker  # noqa: E402

logger = logging.getLogger("test-advanced-edit")
logger.addHandler(logging.NullHandler())


def _cfg(project: Path, state: Path) -> dict:
    return {
        "paths": {
            "project_root": str(project),
            "state_dir": str(state),
            "backups_dir": str(state / "backups"),
            "git_dir": str(project),
        },
        "routing": {"max_file_size_readable": 200000,
                    "max_file_size_write": 2000000, "timeout_bash": 5},
        "security": {"enabled": True, "max_output_chars": 5000,
                     "max_file_size_write": 200000,
                     "max_file_size_bytes": 2000000,
                     "max_memory_mb": 256,
                     "allowed_commands": ["python", "ls", "cat"],
                     "blocked_patterns": [], "max_bash_timeout": 30},
        "git": {"auto_commit": False},
    }


def _setup(tmp_path):
    project = tmp_path / "project"
    state = tmp_path / "state"
    project.mkdir(exist_ok=True)
    state.mkdir(exist_ok=True)
    return ToolSet(_cfg(project, state), logger), project, state


# ---------------------------------------------------------------------------
# Modulo puro: normalizzazione / applicazione / preview / snapshot
# ---------------------------------------------------------------------------

def test_normalize_forme_e_alias():
    specs = advanced_edit.normalize_edits([
        {"path": "./a.py", "old_text": "x = 1", "new_string": "x = 2",
         "replace_all": True},
        {"path": "b.py", "start": "2", "end": "3", "text": "due\ntre"},
        {"path": "c.py", "range": [4, 5], "new": "quattro"},
        {"path": "d.py", "edits": [
            {"old": "a", "new": "b"},
            {"old": "b", "new": "c"},
        ]},
    ])
    assert [s["path"] for s in specs] == ["a.py", "b.py", "c.py", "d.py", "d.py"]
    assert specs[0]["kind"] == "text" and specs[0]["replace_all"] is True
    assert specs[1]["kind"] == "range"
    assert (specs[1]["start"], specs[1]["end"]) == (2, 3)
    assert specs[2]["new"] == "quattro"
    assert all(s["kind"] == "text" for s in specs[3:])
    assert [s["index"] for s in specs] == [1, 2, 3, 4, 5]


def test_normalize_json_string_e_lista_annidata():
    payload = [[{"path": "a.py", "old": "x", "new": "y"}]]
    specs = advanced_edit.normalize_edits(json.dumps(payload))
    assert len(specs) == 1
    assert specs[0]["old"] == "x" and specs[0]["new"] == "y"


@pytest.mark.parametrize("bad,msg", [
    ([], "at least one"),
    ([{"old": "x", "new": "y"}], "missing 'path'"),
    ([{"path": "a.py"}], "missing 'old'"),
    ([{"path": "a.py", "old": "x", "new": "x"}], "must differ"),
    ([{"path": "a.py", "old": "", "new": "y"}], "non-empty"),
    ([{"path": "a.py", "old": "x", "new": "y", "start": 1, "end": 1}],
     "either old/new or start/end"),
    ([{"path": "a.py", "start": "a", "end": 2, "new": "y"}], "integer"),
    ([{"path": "a.py", "start": 1, "end": 2}], "requires 'new'"),
])
def test_normalize_rifiuta_specifiche_invalide(bad, msg):
    with pytest.raises(advanced_edit.EditSpecError) as exc:
        advanced_edit.normalize_edits(bad)
    assert msg in str(exc.value)


def test_apply_edits_sequenziale_e_range():
    originals = {"a.py": "x = 1\ny = 1\n"}
    specs = advanced_edit.normalize_edits([
        {"path": "a.py", "old": "x = 1", "new": "x = 2"},
        {"path": "a.py", "old": "y = 1", "new": "y = 2"},
        {"path": "a.py", "start": 2, "end": 2, "new": "y = 3\nz = 4"},
    ])
    updated = advanced_edit.apply_edits(originals, specs)
    assert updated["a.py"] == "x = 2\ny = 3\nz = 4\n"
    assert originals["a.py"] == "x = 1\ny = 1\n"  # input non mutato


def test_apply_range_delete_e_limiti():
    spec = advanced_edit.normalize_edits(
        [{"path": "a.py", "start": 2, "end": 2, "new": ""}])[0]
    assert advanced_edit.apply_edit("one\ntwo\nthree\n", spec) == "one\nthree\n"
    spec_bad = advanced_edit.normalize_edits(
        [{"path": "a.py", "start": 5, "end": 6, "new": "x"}])[0]
    with pytest.raises(advanced_edit.EditSpecError) as exc:
        advanced_edit.apply_edit("one\ntwo\n", spec_bad)
    assert "invalid range 5-6" in str(exc.value)


def test_apply_text_non_trovato_e_ambiguo():
    missing = advanced_edit.normalize_edits(
        [{"path": "a.py", "old": "zzz", "new": "y"}])[0]
    with pytest.raises(advanced_edit.EditSpecError) as exc:
        advanced_edit.apply_edit("x = 1\n", missing)
    assert "old text not found" in str(exc.value)
    dup = advanced_edit.normalize_edits(
        [{"path": "a.py", "old": "x", "new": "y"}])[0]
    with pytest.raises(advanced_edit.EditSpecError) as exc:
        advanced_edit.apply_edit("x\nx\n", dup)
    assert "matches 2 times" in str(exc.value)
    all_spec = advanced_edit.normalize_edits(
        [{"path": "a.py", "old": "x", "new": "y", "replace_all": True}])[0]
    assert advanced_edit.apply_edit("x\nx\n", all_spec) == "y\ny\n"


def test_format_preview_e_troncamento():
    originals = {"a.py": "a\nb\nc\n"}
    updated = {"a.py": "a\nB\nc\n"}
    text = advanced_edit.format_preview(originals, updated, 1, hint="APPLY")
    assert "EDIT PREVIEW (dry_run; no files modified)" in text
    assert "Files: 1 | edits: 1" in text
    assert "-b" in text and "+B" in text
    assert text.rstrip().endswith("APPLY")
    cut = advanced_edit.format_preview(originals, updated, 1, max_lines=1)
    assert "diff troncato" in cut


def test_create_snapshot_layout_e_traversal(tmp_path):
    originals = {"a.py": "x = 1\n", "sub/b.py": "y = 1\n"}
    sid = advanced_edit.create_snapshot(tmp_path, originals,
                                        kind="edit_multi", edits=2)
    base = tmp_path / "state" / "refactor_snapshots" / sid
    manifest = json.loads((base / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["id"] == sid and manifest["kind"] == "edit_multi"
    assert manifest["edits"] == 2
    assert manifest["files"] == ["a.py", "sub/b.py"]
    assert (base / "sub" / "b.py").read_text(encoding="utf-8") == "y = 1\n"
    with pytest.raises(advanced_edit.EditSpecError):
        advanced_edit.create_snapshot(tmp_path, {"../evil.py": "x"})


# ---------------------------------------------------------------------------
# ToolSet: edit_multi / edit_range / edit_file dry_run
# ---------------------------------------------------------------------------

def test_toolset_edit_multi_preview_apply_rollback_multifile(tmp_path):
    tools, project, _ = _setup(tmp_path)
    a = project / "a.py"
    b = project / "b.py"
    a.write_text("x = 1\n", encoding="utf-8")
    b.write_text("one\ntwo\n", encoding="utf-8")
    edits = [
        {"path": "a.py", "old": "x = 1", "new": "x = 2"},
        {"path": "b.py", "start": 2, "end": 2, "new": "TWO"},
    ]

    preview = tools.edit_multi(edits, dry_run=True)
    assert preview.startswith("EDIT PREVIEW (dry_run; no files modified)")
    assert "Files: 2 | edits: 2" in preview
    assert a.read_text(encoding="utf-8") == "x = 1\n"
    assert b.read_text(encoding="utf-8") == "one\ntwo\n"

    res = tools.edit_multi(edits)
    assert res.startswith("OK: applied 2 edits to 2 files: a.py, b.py")
    assert "rollback: restore_snapshot(" in res
    sid = res.split("snapshot '")[1].split("'")[0]
    assert a.read_text(encoding="utf-8") == "x = 2\n"
    assert b.read_text(encoding="utf-8") == "one\nTWO\n"

    manifest_path = (project / "state" / "refactor_snapshots" / sid
                     / "manifest.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert set(manifest["files"]) == {"a.py", "b.py"}
    assert manifest["kind"] == "edit_multi" and manifest["edits"] == 2

    restored = tools.restore_snapshot(sid)
    assert restored == f"OK: restored 2 files from snapshot '{sid}'."
    assert a.read_text(encoding="utf-8") == "x = 1\n"
    assert b.read_text(encoding="utf-8") == "one\ntwo\n"


def test_toolset_edit_multi_atomico_su_errore_validazione(tmp_path):
    tools, project, _ = _setup(tmp_path)
    a = project / "a.py"
    b = project / "b.py"
    a.write_text("x = 1\n", encoding="utf-8")
    b.write_text("y = 1\n", encoding="utf-8")
    res = tools.edit_multi([
        {"path": "a.py", "old": "x = 1", "new": "x = 2"},
        {"path": "b.py", "old": "NOPE", "new": "y = 2"},
    ])
    assert res.startswith("ERROR: edit #2 (b.py): old text not found")
    assert a.read_text(encoding="utf-8") == "x = 1\n"
    assert b.read_text(encoding="utf-8") == "y = 1\n"
    snaps = project / "state" / "refactor_snapshots"
    assert not snaps.exists() or not list(snaps.iterdir())


def test_toolset_edit_multi_rollback_se_una_scrittura_fallisce(tmp_path):
    tools, project, _ = _setup(tmp_path)
    a = project / "a.py"
    b = project / "b.py"
    a.write_text("x = 1\n", encoding="utf-8")
    b.write_text("y = 1\n", encoding="utf-8")
    res = tools.edit_multi([
        {"path": "a.py", "old": "x = 1", "new": "x = 2"},
        {"path": "b.py", "old": "y = 1", "new": "def broken(:"},
    ])
    assert res.startswith("ERROR: edit_multi failed on b.py")
    assert "rollback snapshot" in res
    assert a.read_text(encoding="utf-8") == "x = 1\n"
    assert b.exists() and b.read_text(encoding="utf-8") == "y = 1\n"


def test_toolset_edit_multi_formato_raggruppato_e_range(tmp_path):
    tools, project, _ = _setup(tmp_path)
    a = project / "a.py"
    a.write_text("one\ntwo\nthree\n", encoding="utf-8")
    res = tools.edit_range("a.py", 2, 3, "TWO\nTHREE")
    assert res.startswith("OK: applied 1 edit to 1 file: a.py")
    assert a.read_text(encoding="utf-8") == "one\nTWO\nTHREE\n"
    res = tools.edit_multi([{"path": "a.py", "edits": [
        {"old": "one", "new": "ONE"},
        {"old": "TWO", "new": "two"},
    ]}])
    assert res.startswith("OK: applied 2 edits to 1 file: a.py")
    assert a.read_text(encoding="utf-8") == "ONE\ntwo\nTHREE\n"


def test_toolset_edit_range_preview_e_errori(tmp_path):
    tools, project, _ = _setup(tmp_path)
    a = project / "a.py"
    a.write_text("one\ntwo\n", encoding="utf-8")
    preview = tools.edit_range("a.py", 1, 1, "ONE", dry_run=True)
    assert preview.startswith("EDIT PREVIEW (dry_run; no files modified)")
    assert a.read_text(encoding="utf-8") == "one\ntwo\n"
    bad = tools.edit_range("a.py", 8, 9, "x")
    assert bad.startswith("ERROR: edit #1 (a.py): invalid range 8-9")
    missing = tools.edit_range("missing.py", 1, 1, "x")
    assert missing.startswith("ERROR: edit #1 (missing.py): file not found")


def test_toolset_edit_file_dry_run_non_scrive(tmp_path):
    tools, project, _ = _setup(tmp_path)
    a = project / "a.py"
    a.write_text("x = 1\n", encoding="utf-8")
    preview = tools.edit_file("a.py", "x = 1", "x = 2", dry_run=True)
    assert preview.startswith("EDIT PREVIEW (dry_run; no files modified)")
    assert "-x = 1" in preview and "+x = 2" in preview
    assert a.read_text(encoding="utf-8") == "x = 1\n"


def test_toolset_edit_multi_path_sicuri(tmp_path):
    tools, project, _ = _setup(tmp_path)
    (project / "a.py").write_text("x = 1\n", encoding="utf-8")
    evil = tmp_path / "evil.py"
    res = tools.edit_multi([{"path": "../evil.py", "old": "x", "new": "y"}])
    assert res.startswith("ERROR:")
    assert not evil.exists()
    assert tools.edit_multi([{"path": "/etc/passwd", "old": "x",
                              "new": "y"}]).startswith("ERROR:")
    missing = tools.edit_multi([{"path": "missing.py", "old": "x",
                                 "new": "y"}])
    assert "file not found" in missing


# ---------------------------------------------------------------------------
# Contratto azione: forme naturali del modello
# ---------------------------------------------------------------------------

def test_contract_parse_edit_multi_e_edit_range():
    edits = [
        {"path": "a.py", "old": "x = 1", "new": "x = 2"},
        {"path": "b.py", "start": 2, "end": 2, "new": "B"},
    ]
    forme = [
        {"action": "edit_multi", "args": [edits]},
        {"action": "edit_multi", "args": edits},
        {"action": "edit_multi", "args": edits + [True]},
        {"action": "edit_multi", "args": {"edits": edits, "dry_run": True}},
        {"action": "multi_edit", "args": [[edits[0]]]},
        {"action": "edit_multi", "args": {"path": "a.py", "old": "x",
                                          "new": "y"}},
    ]
    for forma in forme:
        parsed = tool_contract.parse_action(json.dumps(forma))
        assert parsed is not None, forma
        first = parsed["args"][0]
        assert isinstance(first, (list, dict)), (forma, parsed["args"])
        if isinstance(first, list):
            assert isinstance(first[0], dict) and "path" in first[0]
        else:
            assert "edits" in first or "path" in first

    parsed = tool_contract.parse_action(json.dumps(
        {"action": "edit_multi", "args": edits + [True]}))
    assert parsed["args"][1] is True
    parsed = tool_contract.parse_action(json.dumps(
        {"action": "edit_multi",
         "args": {"edits": edits, "dry_run": True}}))
    assert parsed["args"][1] is True
    parsed = tool_contract.parse_action(json.dumps(
        {"action": "edit_multi",
         "args": {"path": "a.py", "old": "x", "new": "y"}}))
    assert isinstance(parsed["args"][0], dict)

    parsed = tool_contract.parse_action(json.dumps(
        {"action": "edit_range", "args": ["a.py", 2, 3, "nuovo"]}))
    assert parsed["args"] == ["a.py", 2, 3, "nuovo"]
    parsed = tool_contract.parse_action(json.dumps(
        {"action": "edit_range",
         "args": {"path": "a.py", "start": 2, "end": 3, "new_text": "x"}},
    ))
    assert parsed["args"][0] == "a.py"
    assert parsed["args"][1:4] == [2, 3, "x"]


# ---------------------------------------------------------------------------
# Worker scriptato (zero LLM): dispatch multi_edit / edit_range / rollback
# ---------------------------------------------------------------------------

class _ScriptedModel:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def call_streaming(self, **kwargs):
        self.calls.append({"prompt": kwargs.get("prompt", ""),
                           "system": kwargs.get("system", "")})
        if self.replies:
            return self.replies.pop(0)
        return _done()

    def call(self, **kwargs):
        return next(iter(self.call_streaming(**kwargs)), "")


def _act(name, args):
    return json.dumps({"thought": "t", "action": name, "args": args,
                       "done": False})


def _done(text="fatto"):
    return json.dumps({"thought": "chiudo", "action": "none", "args": [],
                       "done": True, "result": text})


def _worker(tmp_path, replies, task, setup=None):
    project = tmp_path / "project"
    state = tmp_path / "state"
    project.mkdir(exist_ok=True)
    state.mkdir(exist_ok=True)
    for rel, content in (setup or {}).items():
        p = project / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    tools = ToolSet(_cfg(project, state), logger)
    memory = AgentMemory("advanced-edit-test", state, None, logger)
    model = _ScriptedModel(replies)
    worker = Worker("advanced-edit-test", "worker_coder", tools, memory,
                    model, logger)
    worker.test_generator = SimpleNamespace(
        generate_and_verify=lambda *a, **k: "OK: skip")
    return worker, model, project


def test_worker_dispatch_multi_edit_e_rollback(tmp_path):
    task = {"id": "adv-1", "title": "modifica due file",
            "description": "aggiorna a.py e b.py con multi_edit",
            "allow_unverified_done": True}
    edits = [
        {"path": "a.py", "old": "x = 1", "new": "x = 2"},
        {"path": "b.py", "start": 2, "end": 2, "new": "B = 2"},
    ]
    worker, model, project = _worker(tmp_path, [
        _act("multi_edit", [edits]),
        _done(),
    ], task, setup={"a.py": "x = 1\n", "b.py": "A = 1\nB = 1\n"})

    worker.execute(task)

    assert (project / "a.py").read_text(encoding="utf-8") == "x = 2\n"
    assert (project / "b.py").read_text(encoding="utf-8") == "A = 1\nB = 2\n"
    prompts = "\n".join(c["prompt"] for c in model.calls)
    assert "OK: applied 2 edits to 2 files: a.py, b.py" in prompts

    snaps = list((project / "state" / "refactor_snapshots").iterdir())
    assert len(snaps) == 1
    sid = snaps[0].name
    restored = worker._call_tool("restore_snapshot", [sid])
    assert restored == f"OK: restored 2 files from snapshot '{sid}'."
    assert (project / "a.py").read_text(encoding="utf-8") == "x = 1\n"
    assert (project / "b.py").read_text(encoding="utf-8") == "A = 1\nB = 1\n"


def test_worker_dispatch_edit_range_e_preview(tmp_path):
    task = {"id": "adv-2", "title": "sostituisci riga",
            "description": "modifica una riga di a.py con edit_range",
            "allow_unverified_done": True}
    worker, model, project = _worker(tmp_path, [
        _act("edit_range", ["a.py", 2, 2, "x = 9", True]),
        _act("edit_range", ["a.py", 2, 2, "x = 9"]),
        _done(),
    ], task, setup={"a.py": "x = 1\nx = 2\n"})

    worker.execute(task)

    prompts = "\n".join(c["prompt"] for c in model.calls)
    assert "EDIT PREVIEW (dry_run; no files modified)" in prompts
    assert "OK: applied 1 edit to 1 file: a.py" in prompts
    assert (project / "a.py").read_text(encoding="utf-8") == "x = 1\nx = 9\n"
