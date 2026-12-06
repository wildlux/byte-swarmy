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
