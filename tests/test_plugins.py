# -*- coding: utf-8 -*-
"""TDD — Plugin = TOOLS + SKILLS + system prompt (non eseguito ora).

Questo file definisce il contratto di ``CORE/plugins.py`` prima
dell'implementazione. I test sono volutamente rossi finché il modulo non
esiste: non usano LLM, rete o GUI, e lavorano su manifest temporanei.

API attesa
----------
``PluginError(Exception)``
    Errore esplicito di manifest/loader/permessi.

``TOOL_SCOPES: dict[str, str]``
    Scope richiesto da ogni tool noto (read/write/bash/git/network/test).

``validate_manifest(data, known_tools=None, known_skills=None) -> list[str]``
    Lista di errori (vuota = manifest valido).

``load_plugin(path, known_tools=None, known_skills=None) -> dict``
    Legge ``plugin.toml`` o ``plugin.json``, valida e normalizza.
    Il dict contiene almeno: ``id``, ``name``, ``description``, ``version``,
    ``keywords``, ``tools``, ``skills``, ``system_prompt``, ``permissions``,
    ``tests``, ``enabled`` e ``path`` (path del manifest).

``PluginRegistry(root=None, state_file=None, tools=None, skills=None)``
    - ``load(force=False)``: dict ``id -> plugin`` (rilegge i manifest);
    - ``get(id)``, ``enabled_plugins()``;
    - ``set_enabled(id, bool)``: persiste in ``state_file``;
    - ``discover(query, k=5)``: ``plugins/tools/skills/refs``;
    - ``compose_prompt(id, base_prompt="", task="", max_chars=...)``;
    - ``check_tool(id, tool_name)``: raise se fuori allow-list/scope;
    - ``allowed_tools(id)``: set dei tool utilizzabili.

Discovery riusa gli indici esistenti (``TOOL_SIGNATURES``, ``SKILLS/*.md``
e ``.opencode/skill/*/SKILL.md``) con ranking lessicale; i test iniettano
indici finti per restare deterministici.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


# ── Indici finti (stessi nomi dei tool/skill reali) ──────────────────────

TOOLS = {
    "read_file": "read_file(path) -> str: legge un file",
    "write_file": "write_file(path, content) -> str: scrive un file",
    "patch_code": "patch_code(path, old, new) -> str: modifica un file",
    "run_test_suite": "run_test_suite() -> str: esegue i test",
    "run_bash": "run_bash(cmd) -> str: esegue un comando",
    "git_commit": "git_commit(message) -> str: commit locale",
}

SKILLS = [
    {
        "id": "pyqt6-gui-window",
        "title": "PyQt6 desktop GUI window",
        "description": "finestra Qt con widget e segnali",
        "keywords": ["pyqt6", "qt", "finestra", "widget", "gui"],
        "body": "STEPS: crea main.py con QApplication e QMainWindow.",
        "source": "worker",
    },
    {
        "name": "py-gui-scaffold",
        "description": "Scaffolding GUI PyQt6 con template e gate offscreen",
        "keywords": ["pyqt6", "template", "gui", "offscreen"],
        "body": "Usa i template in GUI/refs/templates, non inventare API.",
        "source": "opencode",
    },
    {
        "id": "py-cli-script",
        "title": "Python CLI script",
        "description": "script a riga di comando con argparse",
        "keywords": ["cli", "argparse", "script"],
        "body": "Usa argparse e main().",
        "source": "worker",
    },
]


# ── Fixture ──────────────────────────────────────────────────────────────

@pytest.fixture
def mod():
    """Importa CORE.plugins o fallisce con un messaggio TDD chiaro."""
    try:
        import CORE.plugins as plugins
    except Exception as exc:  # pragma: no cover - atteso finché non esiste
        pytest.fail(f"CORE/plugins.py non ancora implementato: {exc}")
    return plugins


@pytest.fixture
def plugin_root(tmp_path):
    root = tmp_path / "PLUGINS"
    root.mkdir()
    return root


@pytest.fixture
def registry(mod, plugin_root, tmp_path):
    _write_plugin(plugin_root, "py-gui")
    reg = mod.PluginRegistry(
        root=plugin_root,
        state_file=tmp_path / "state" / "plugins.json",
        tools=TOOLS,
        skills=SKILLS,
    )
    loaded = reg.load()
    assert "py-gui" in loaded
    return reg


# ── Helper manifest ──────────────────────────────────────────────────────

def _manifest_dict(**overrides):
    data = {
        "id": "py-gui",
        "name": "PyQt6 GUI",
        "description": "Crea finestre e widget Qt con PyQt6",
        "version": "0.1.0",
        "keywords": ["pyqt6", "qt", "finestra", "widget", "gui"],
        "tools": ["read_file", "write_file", "run_test_suite"],
        "skills": ["pyqt6-gui-window", "py-gui-scaffold"],
        "system_prompt": (
            "Sei uno specialista PyQt6. Usa i template, non inventare API."
        ),
        "permissions": ["read", "write", "test"],
        "tests": ["tests/test_plugins.py"],
        "enabled": True,
    }
    data.update(overrides)
    return data


def _toml_value(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return "[" + ", ".join(json.dumps(str(v)) for v in value) + "]"
    return json.dumps(str(value))


def _plugin_toml(**overrides):
    lines = []
    for key, value in _manifest_dict(**overrides).items():
        lines.append(f"{key} = {_toml_value(value)}")
    return "\n".join(lines) + "\n"


def _write_plugin(root: Path, plugin_id: str = "py-gui",
                  filename: str = "plugin.toml", **overrides) -> Path:
    folder = root / plugin_id
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / filename
    if filename.endswith(".json"):
        data = _manifest_dict(**overrides)
        data["id"] = overrides.get("id", plugin_id)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                        encoding="utf-8")
    else:
        if "id" not in overrides:
            overrides["id"] = plugin_id
        path.write_text(_plugin_toml(**overrides), encoding="utf-8")
    return path


# ── Manifest e validazione ───────────────────────────────────────────────

def test_manifest_valido_non_produce_errori(mod):
    errors = mod.validate_manifest(
        _manifest_dict(), known_tools=TOOLS, known_skills=SKILLS)
    assert errors == []


def test_manifest_senza_campo_obbligatorio(mod):
    data = _manifest_dict()
    data.pop("description")
    errors = mod.validate_manifest(
        data, known_tools=TOOLS, known_skills=SKILLS)
    assert any("description" in e for e in errors), errors


def test_tool_sconosciuto_e_errore_esplicito(mod):
    data = _manifest_dict(tools=["read_file", "tool_inesistente"])
    errors = mod.validate_manifest(
        data, known_tools=TOOLS, known_skills=SKILLS)
    assert any("tool_inesistente" in e for e in errors), errors


def test_skill_sconosciuta_e_errore_esplicito(mod):
    data = _manifest_dict(skills=["pyqt6-gui-window", "skill_inesistente"])
    errors = mod.validate_manifest(
        data, known_tools=TOOLS, known_skills=SKILLS)
    assert any("skill_inesistente" in e for e in errors), errors


def test_tool_richiede_permesso_non_dichiarato(mod):
    data = _manifest_dict(
        tools=["run_bash"],
        permissions=["read", "write"],
    )
    errors = mod.validate_manifest(
        data, known_tools=TOOLS, known_skills=SKILLS)
    assert any("run_bash" in e or "bash" in e.lower() for e in errors), errors


def test_permesso_sconosciuto_e_errore(mod):
    data = _manifest_dict(permissions=["read", "root"])
    errors = mod.validate_manifest(
        data, known_tools=TOOLS, known_skills=SKILLS)
    assert any("root" in e for e in errors), errors


def test_id_diverso_dalla_cartella_e_errore(mod, plugin_root, tmp_path):
    _write_plugin(plugin_root, "altro", id="py-gui")
    reg = mod.PluginRegistry(
        root=plugin_root,
        state_file=tmp_path / "state" / "plugins.json",
        tools=TOOLS,
        skills=SKILLS,
    )
    with pytest.raises(mod.PluginError):
        reg.load()


def test_toml_invalido_e_errore(mod, plugin_root, tmp_path):
    folder = plugin_root / "rotto"
    folder.mkdir()
    (folder / "plugin.toml").write_text("id = [\n", encoding="utf-8")
    reg = mod.PluginRegistry(
        root=plugin_root,
        state_file=tmp_path / "state" / "plugins.json",
        tools=TOOLS,
        skills=SKILLS,
    )
    with pytest.raises(mod.PluginError):
        reg.load()


def test_manifest_json_supportato(mod, plugin_root, tmp_path):
    _write_plugin(plugin_root, "json-plugin", filename="plugin.json")
    reg = mod.PluginRegistry(
        root=plugin_root,
        state_file=tmp_path / "state" / "plugins.json",
        tools=TOOLS,
        skills=SKILLS,
    )
    reg.load()
    assert reg.get("json-plugin")["id"] == "json-plugin"


def test_scan_tollerante_mostra_dipendenze_mancanti(mod, plugin_root,
                                                    tmp_path):
    _write_plugin(plugin_root, "ok")
    _write_plugin(plugin_root, "rotto", tools=["tool_inesistente"])
    reg = mod.PluginRegistry(
        root=plugin_root,
        state_file=tmp_path / "state" / "plugins.json",
        tools=TOOLS,
        skills=SKILLS,
    )
    out = reg.scan()
    assert [p["id"] for p in out["plugins"]] == ["ok"]
    assert len(out["errors"]) == 1
    assert "tool_inesistente" in out["errors"][0]["error"]
    assert reg.get("ok") is not None


def test_load_plugin_diretto(mod, plugin_root):
    path = _write_plugin(plugin_root, "py-gui")
    plugin = mod.load_plugin(path, known_tools=TOOLS, known_skills=SKILLS)
    assert plugin["id"] == "py-gui"
    assert plugin["enabled"] is True


def test_manifest_caricato_e_normalizzato(registry):
    plugin = registry.get("py-gui")
    assert plugin["id"] == "py-gui"
    assert plugin["tools"] == ["read_file", "write_file", "run_test_suite"]
    assert plugin["permissions"] == ["read", "write", "test"]
    assert plugin["enabled"] is True
    assert Path(plugin["path"]).name == "plugin.toml"


# ── Enable/disable persistente ───────────────────────────────────────────

def test_disable_persistente_tra_due_registry(mod, registry, plugin_root,
                                              tmp_path):
    registry.set_enabled("py-gui", False)
    assert registry.get("py-gui")["enabled"] is False
    assert registry.enabled_plugins() == []

    reg2 = mod.PluginRegistry(
        root=plugin_root,
        state_file=tmp_path / "state" / "plugins.json",
        tools=TOOLS,
        skills=SKILLS,
    )
    reg2.load()
    assert reg2.get("py-gui")["enabled"] is False

    reg2.set_enabled("py-gui", True)
    reg3 = mod.PluginRegistry(
        root=plugin_root,
        state_file=tmp_path / "state" / "plugins.json",
        tools=TOOLS,
        skills=SKILLS,
    )
    reg3.load()
    assert reg3.get("py-gui")["enabled"] is True


def test_plugin_disabilitato_non_compone_prompt(registry, mod):
    registry.set_enabled("py-gui", False)
    with pytest.raises(mod.PluginError):
        registry.compose_prompt("py-gui", base_prompt="BASE")


# ── Discovery unificata (tool + skill riusano gli indici esistenti) ──────

def test_discover_trova_plugin_tool_e_skill(registry):
    result = registry.discover("pyqt6 finestra qt", k=5)
    assert any(p["id"] == "py-gui" for p in result["plugins"])
    assert any(
        (s.get("id") or s.get("name")) == "pyqt6-gui-window"
        for s in result["skills"]
    )

    result = registry.discover("scrive un file", k=5)
    assert any(t["name"] == "write_file" for t in result["tools"])
    assert isinstance(result["refs"], list)


def test_discover_ordina_per_rilevanza(mod, plugin_root, tmp_path):
    _write_plugin(plugin_root, "py-gui")
    _write_plugin(
        plugin_root, "cli", id="cli",
        description="Script CLI con argparse",
        keywords=["cli", "argparse"],
        tools=["run_bash"],
        permissions=["bash"],
        skills=["py-cli-script"],
    )
    reg = mod.PluginRegistry(
        root=plugin_root,
        state_file=tmp_path / "state" / "plugins.json",
        tools=TOOLS,
        skills=SKILLS,
    )
    reg.load()

    ids = [p["id"] for p in reg.discover("pyqt6 finestra qt", k=10)["plugins"]]
    assert ids and ids[0] == "py-gui", ids
    assert "cli" not in ids or ids.index("cli") > 0, ids


def test_discover_query_vuota_restituisce_liste_vuote(registry):
    assert registry.discover("") == {
        "plugins": [],
        "tools": [],
        "skills": [],
        "refs": [],
    }


def test_discover_default_riusa_gli_indici_reali(mod, plugin_root, tmp_path):
    """Senza indici iniettati, la discovery legge tool e skill del repo."""
    reg = mod.PluginRegistry(
        root=plugin_root,
        state_file=tmp_path / "state" / "plugins.json",
    )
    reg.load()

    tools = reg.discover("legge un file", k=10)["tools"]
    assert any(t["name"] == "read_file" for t in tools), tools

    skills = reg.discover("pyqt6 finestra", k=10)["skills"]
    names = {(s.get("id") or s.get("name")) for s in skills}
    assert names & {"pyqt6-gui-window", "py-gui-scaffold"}, names


# ── Composizione prompt ──────────────────────────────────────────────────

def test_compose_prompt_contiene_base_plugin_skill_e_tool(registry):
    prompt = registry.compose_prompt(
        "py-gui", base_prompt="REGOLE BASE", task="crea una finestra")

    assert "REGOLE BASE" in prompt
    assert "Sei uno specialista PyQt6" in prompt
    assert prompt.count("Sei uno specialista PyQt6") == 1
    assert "write_file(path, content)" in prompt
    assert "read_file(path)" in prompt
    assert "run_bash(cmd)" not in prompt
    assert prompt.count("## SKILL") == 2
    assert "STEPS: crea main.py" in prompt
    assert "template" in prompt


def test_compose_prompt_deduplica_la_stessa_skill(mod, registry,
                                                  plugin_root):
    _write_plugin(
        plugin_root, "dup",
        skills=["pyqt6-gui-window", "pyqt6-gui-window"],
    )
    registry.load()
    prompt = registry.compose_prompt("dup", base_prompt="B")
    assert prompt.count("STEPS: crea main.py") == 1


def test_compose_prompt_rispetta_il_budget(registry):
    prompt = registry.compose_prompt(
        "py-gui", base_prompt="B", max_chars=200)
    assert len(prompt) <= 200


def test_compose_prompt_budget_preserva_i_tool(mod, registry, plugin_root,
                                               tmp_path):
    long_body = "R" * 8000
    skills = [
        {
            "id": "pyqt6-gui-window",
            "title": "PyQt6 window",
            "description": "",
            "keywords": [],
            "body": long_body,
            "source": "worker",
        },
        {
            "id": "py-gui-scaffold",
            "title": "Scaffold",
            "description": "",
            "keywords": [],
            "body": long_body,
            "source": "opencode",
        },
    ]
    reg = mod.PluginRegistry(
        root=plugin_root,
        state_file=tmp_path / "state" / "plugins.json",
        tools=TOOLS,
        skills=skills,
    )
    reg.load()
    prompt = reg.compose_prompt(
        "py-gui", base_prompt="B", task="T", max_chars=4000)

    assert len(prompt) <= 4000
    assert "TOOLS (solo quelli del plugin):" in prompt
    assert "write_file(path, content)" in prompt
    assert "TASK:\nT" in prompt
    assert long_body not in prompt
    assert "...[truncated]" in prompt


def test_compose_prompt_plugin_sconosciuto_e_errore(registry, mod):
    with pytest.raises(mod.PluginError):
        registry.compose_prompt("plugin_inesistente")


# ── Permessi e allow-list ────────────────────────────────────────────────

def test_tool_scopes_coprono_i_tool_reali(mod):
    assert mod.TOOL_SCOPES["read_file"] == "read"
    assert mod.TOOL_SCOPES["write_file"] == "write"
    assert mod.TOOL_SCOPES["run_bash"] == "bash"
    assert mod.TOOL_SCOPES["git_commit"] == "git"
    assert mod.TOOL_SCOPES["run_test_suite"] == "test"


def test_check_tool_allowlist(registry, mod):
    registry.check_tool("py-gui", "write_file")  # non solleva
    with pytest.raises(mod.PluginError):
        registry.check_tool("py-gui", "run_bash")
    with pytest.raises(mod.PluginError):
        registry.check_tool("py-gui", "tool_inesistente")
    with pytest.raises(mod.PluginError):
        registry.check_tool("plugin_inesistente", "read_file")


def test_allowed_tools_solo_quelli_dichiarati(registry):
    assert registry.allowed_tools("py-gui") == {
        "read_file", "write_file", "run_test_suite",
    }


# ── Cache / rilettura ────────────────────────────────────────────────────

def test_load_rilegge_il_manifest_modificato(registry, plugin_root):
    path = plugin_root / "py-gui" / "plugin.toml"
    text = path.read_text(encoding="utf-8")
    text = text.replace(
        'description = "Crea finestre e widget Qt con PyQt6"',
        'description = "Descrizione aggiornata"',
    )
    path.write_text(text, encoding="utf-8")

    registry.load()
    assert registry.get("py-gui")["description"] == "Descrizione aggiornata"
