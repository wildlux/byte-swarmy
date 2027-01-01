# -*- coding: utf-8 -*-
import shutil
from pathlib import Path
from CORE.sandbox import build_command


def test_build_command_includes_tasksmax_when_systemd_run(tmp_path):
    if not shutil.which("systemd-run"):
        return
    proj = tmp_path / "project"
    proj.mkdir()
    cmd, _ = build_command(["echo", "ok"], project_root=proj, tasks_max=123)
    assert "systemd-run" in cmd[0]
    assert "TasksMax=123" in " ".join(cmd)
