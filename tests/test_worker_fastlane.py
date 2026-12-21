import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.worker import Worker
from CORE.worker_fastlane import WorkerFastLaneMixin


def test_worker_inherits_fastlane_and_has_max_best_of():
    assert issubclass(Worker, WorkerFastLaneMixin)
    assert Worker.MAX_BEST_OF == 8


def test_strip_fences_variants():
    w = Worker.__new__(Worker)
    raw = "def x():\n    return 1\n"
    assert w._strip_fences(raw) == raw
    fenced = "```python\ndef x():\n    return 1\n```\n"
    assert w._strip_fences(fenced) == "def x():\n    return 1\n"
    fenced2 = "```\ndef x():\n    return 1\n```\n"
    assert w._strip_fences(fenced2) == "def x():\n    return 1\n"


def test_read_target_content_existing_missing_outside(tmp_path: Path):
    project = tmp_path / "proj"
    project.mkdir()
    (project / "a.py").write_text("print('ok')\n", encoding="utf-8")
    outside = tmp_path / "outside.py"
    outside.write_text("secret\n", encoding="utf-8")

    w = Worker.__new__(Worker)
    w.tools = type("T", (), {"project_root": project})()

    assert "print('ok')" in w._read_target_content("a.py")
    assert w._read_target_content("missing.py") == ""
    # outside root should be blocked by safe_project_path
    assert w._read_target_content("../outside.py") == ""


def test_skill_single_shot_target_none_and_pyqt6(monkeypatch):
    from CORE.ollama_client import ModelClient
    w = Worker.__new__(Worker)
    # guard: not a real ModelClient instance => None
    w.models = object()
    assert w._skill_single_shot_target({"title": "Crea finestra PyQt6", "description": "Crea GUI PyQt6", "file": "gui.py"}) is None

    # eligible pyqt6 case (real ModelClient instance)
    w.models = ModelClient.__new__(ModelClient)
    monkeypatch.setattr("CORE.skills.find_skill", lambda title, desc: {"id": "pyqt6-base", "body": "x"})
    monkeypatch.setattr("CORE.skills.format_skill_block", lambda sk: "## SKILL\n...")

    task = {"title": "Crea finestra PyQt6", "description": "Crea GUI PyQt6", "file": "gui.py"}
    rel, skill = w._skill_single_shot_target(task)
    assert rel == "gui.py"
    assert "SKILL" in skill
