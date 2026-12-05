# -*- coding: utf-8 -*-
"""A6 — pannello Plugin e comandi plugin del bridge remoto.

Offscreen: nessun LLM, nessuna rete. I manifest sono temporanei e il
registry è iniettato, così lo stato non tocca ``state/plugins.json`` reale.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt6.QtWidgets import QApplication, QCheckBox, QLabel, QWidget  # noqa: E402

from CORE.plugins import PluginRegistry  # noqa: E402
from GUI.plugins_panel import PluginsPanel  # noqa: E402
from GUI.remote_bridge import ButtonBridge  # noqa: E402

_app = QApplication.instance() or QApplication(
    sys.argv[:1] + ["test_plugins_gui"])


def _write_plugin(root: Path, plugin_id: str, tools: list[str]) -> None:
    folder = root / plugin_id
    folder.mkdir(parents=True)
    tool_list = ", ".join(f'"{t}"' for t in tools)
    (folder / "plugin.toml").write_text(
        f'id = "{plugin_id}"\n'
        f'name = "Plugin {plugin_id}"\n'
        f'description = "descrizione {plugin_id}"\n'
        'version = "0.1.0"\n'
        'keywords = ["test"]\n'
        f'tools = [{tool_list}]\n'
        'skills = []\n'
        'system_prompt = "prompt di test"\n'
        'permissions = ["read"]\n'
        'tests = []\n'
        'enabled = true\n',
        encoding="utf-8",
    )


def _registry(tmp_path: Path) -> PluginRegistry:
    root = tmp_path / "PLUGINS"
    root.mkdir(exist_ok=True)
    _write_plugin(root, "ok", ["read_file"])
    _write_plugin(root, "rotto", ["tool_inesistente"])
    return PluginRegistry(root=root, state_file=tmp_path / "state" / "plugins.json")


def test_pannello_mostra_plugin_e_dipendenze_mancanti(tmp_path):
    panel = PluginsPanel(registry=_registry(tmp_path))

    assert panel.findChild(QCheckBox, "plugin_toggle_ok") is not None
    assert panel.findChild(QCheckBox, "plugin_toggle_rotto") is None

    errors = panel.findChild(QLabel, "plugin_errors")
    assert errors is not None
    assert "tool_inesistente" in errors.text()


def test_toggle_persistente_tra_due_pannelli(tmp_path):
    reg = _registry(tmp_path)
    panel = PluginsPanel(registry=reg)
    panel._on_toggle("ok", False)

    reg2 = PluginRegistry(
        root=reg.root, state_file=reg.state_file)
    out = reg2.scan()
    by_id = {p["id"]: p for p in out["plugins"]}
    assert by_id["ok"]["enabled"] is False

    panel2 = PluginsPanel(registry=reg2)
    cb = panel2.findChild(QCheckBox, "plugin_toggle_ok")
    assert cb is not None and cb.isChecked() is False


def test_bridge_list_e_toggle_plugin(tmp_path):
    reg = _registry(tmp_path)
    w = QWidget()
    w.show()
    br = ButtonBridge(
        w, socket_path=str(tmp_path / "plugins.sock"),
        plugin_registry=reg)
    try:
        listed = br._handle({"op": "list-plugins"})
        assert listed["ok"] is True
        by_id = {p["id"]: p for p in listed["plugins"]}
        assert set(by_id) == {"ok"}
        assert by_id["ok"]["enabled"] is True
        assert listed["errors"] and "tool_inesistente" in listed["errors"][0]["error"]

        toggled = br._handle(
            {"op": "toggle-plugin", "id": "ok", "enabled": False})
        assert toggled == {"ok": True, "id": "ok", "enabled": False}

        again = br._handle({"op": "list_plugins"})
        assert {p["id"]: p["enabled"] for p in again["plugins"]}["ok"] is False

        missing = br._handle({"op": "toggle-plugin", "id": "nope"})
        assert missing["ok"] is False
        assert "non trovato" in missing["error"]
    finally:
        br.close()
        w.deleteLater()
        _app.processEvents()
