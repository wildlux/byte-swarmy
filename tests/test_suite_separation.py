import os
import subprocess
import sys
from pathlib import Path

ROOT = Path("/home/wildlux/Documents/byte-swarmy")

def _run_without_qt(*args):
    tmp = Path("/tmp/opencode/no_qt_shadow")
    tmp.mkdir(parents=True, exist_ok=True)
    qt_name = "Py" + "Qt6"
    (tmp / f"{qt_name}.py").write_text("raise ImportError('qt assente (test)')\n")
    env = os.environ.copy()
    env["PYTHONPATH"] = f"{tmp}:{ROOT}"
    env["QT_QPA_PLATFORM"] = "offscreen"
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *args],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)


def test_motore_non_gui_gira_senza_qt():
    p = _run_without_qt("tests/test_stability_regression.py")
    assert p.returncode == 0, p.stdout + p.stderr


def test_file_gui_ignorato_senza_qt():
    p = _run_without_qt("tests/test_gui_templates.py")
    assert p.returncode == 5, p.stdout + p.stderr
    assert "error" not in p.stdout.lower()
