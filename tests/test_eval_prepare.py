from __future__ import annotations
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools.run_eval import prepare_eval_fixtures  # noqa: E402


def test_prepare_eval_fixtures_creates_greet(tmp_path):
    project = tmp_path / "project"
    prepare_eval_fixtures(project_root=project)
    p = project / "utils" / "greet.py"
    assert p.exists()
    text = p.read_text(encoding="utf-8")
    assert "def greet(name):" in text


def test_prepare_eval_fixtures_ripristina_main_senza_placeholder(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    (project / "main.py").write_text(
        'class MainWindow:\n    title = "{{ TITLE }}"\n' * 20,
        encoding="utf-8")

    prepare_eval_fixtures(project_root=project)

    text = (project / "main.py").read_text(encoding="utf-8")
    assert "{{" not in text
    assert len(text) < 100
    assert "def main" in text


def test_prepare_eval_fixtures_ripristina_math_contaminato(tmp_path):
    project = tmp_path / "project"
    utils = project / "utils"
    utils.mkdir(parents=True)
    (utils / "math.py").write_text("delete", encoding="utf-8")

    prepare_eval_fixtures(project_root=project)

    text = (utils / "math.py").read_text(encoding="utf-8")
    assert "delete" not in text
    assert text.strip().startswith("#")
