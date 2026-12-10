from __future__ import annotations
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools.run_eval import (  # noqa: E402
    prepare_case_workspace,
    prepare_eval_fixtures,
)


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


def test_prepare_case_workspace_isola_dai_case_precedenti(tmp_path):
    first = prepare_case_workspace("eval-gui-01", base=tmp_path)
    (first / "generato_dal_case_precedente.py").write_text(
        "x = 1\n", encoding="utf-8")

    second = prepare_case_workspace("eval-gui-02", base=tmp_path)

    assert first != second
    assert not (second / "generato_dal_case_precedente.py").exists()
    assert (second / "utils" / "greet.py").is_file()
    assert (second / "main.py").is_file()


def test_prepare_case_workspace_reset_stesso_case_e_refs(tmp_path):
    first = prepare_case_workspace("eval-gui-03", base=tmp_path)
    assert (first / "GUI" / "refs" / "pyqt6.md").is_file()
    (first / "residuo.py").write_text("residuo\n", encoding="utf-8")

    second = prepare_case_workspace("eval-gui-03", base=tmp_path)

    assert first == second
    assert not (second / "residuo.py").exists()


def test_prepare_case_workspace_sanifica_case_id(tmp_path):
    workspace = prepare_case_workspace("../evil", base=tmp_path)
    assert workspace.parent == tmp_path
    assert workspace.name == "evil"
