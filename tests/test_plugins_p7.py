import os, sys
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from CORE.plugins import PluginRegistry


def _registry(tmp_path: Path) -> PluginRegistry:
    plugin_root = tmp_path / "plugins"
    (plugin_root / "p1").mkdir(parents=True)
    (plugin_root / "p1" / "plugin.toml").write_text(
        """
id = "p1"
name = "P1"
description = "demo plugin"
version = "0.1.0"
tools = ["read_file"]
skills = []
permissions = ["read"]
system_prompt = "Do the thing."
keywords = ["demo"]
""".strip(),
        encoding="utf-8",
    )
    reg = PluginRegistry(
        root=plugin_root,
        state_file=tmp_path / "state.json",
        tools={"read_file": "read_file(path)"},
        skills=[],
    )
    reg.load()
    return reg


def test_discover_skips_disabled_plugin(tmp_path):
    reg = _registry(tmp_path)
    reg.set_enabled("p1", False)
    res = reg.discover("demo plugin", k=5)
    assert all(p["id"] != "p1" for p in res["plugins"])


def test_compose_prompt_keeps_tools_and_task_on_small_budget(tmp_path):
    reg = _registry(tmp_path)
    prompt = reg.compose_prompt("p1", base_prompt="BASE", task="DO THIS TASK", max_chars=120)
    assert "TOOLS (solo quelli del plugin):" in prompt
    assert "read_file" in prompt
    assert "DO THIS TASK" in prompt
