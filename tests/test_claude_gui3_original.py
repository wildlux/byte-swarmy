"""test_claude_gui3_original.py — il prototipo CLAUDE/gui_3_original resta collegato.

Smoke test offscreen: importa CLAUDE/byte_swarmy_gui_3_original.py dalla
root del repo e verifica i collegamenti essenziali al software reale
(coda task, progetti, pannelli reali, impostazioni persistenti, zoom).
Zero LLM, zero rete: add_task è stub-ato via monkeypatch, la coda reale
viene solo letta (nessun task inserito).
"""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
MODULE_PATH = ROOT / "CLAUDE" / "byte_swarmy_gui_3_original.py"


@pytest.fixture(scope="module")
def gui3(qapp):
    """Importa il modulo del prototipo.

    Il modulo fa chdir alla root del repo (serve a load_typed_config,
    che legge CONFIG/config.toml con path relativo): il cwd viene
    ripristinato subito dopo, per non inquinare gli altri test.
    """
    old_cwd = os.getcwd()
    spec = importlib.util.spec_from_file_location("bswarm_gui3_original", MODULE_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    os.chdir(old_cwd)
    return mod


@pytest.fixture()
def win(gui3, qapp):
    w = gui3.Main()
    yield w
    w.deleteLater()


def test_prototipo_collegato_al_software(gui3):
    assert gui3.HAVE_SWARM, ("CLAUDE/byte_swarmy_gui_3_original.py deve riuscire a "
                             "importare i moduli reali (GUI/, CORE/) dalla root del repo")


def test_finestra_costruita_con_dati_reali(gui3, win):
    assert win.stack.count() == 6  # Lavoro, Plancia, RAG, Circuiti, Miglioramenti, Impostazioni
    # sidebar collegata: liste reali e adapter per OrchestratorMixin
    assert hasattr(win, "files_list") and hasattr(win, "tasks_list")
    assert hasattr(win, "device_panel") and hasattr(win.play_btn, "setText")
    # num_ctx reale da CONFIG/config.toml (default più alto: worker_coder 8192)
    monitor = win.findChildren(gui3.Monitor)[0]
    assert monitor.live and monitor.max_tokens >= 2048


def test_invio_comando_passa_dalla_coda_reale(gui3, win, monkeypatch):
    chiamate = []

    def fake_add_task(title, description="", context="", task_type="code",
                      project_path=None, labels=None):
        chiamate.append({"title": title, "type": task_type, "project": project_path})
        return {"id": "task-smoke-1", "title": title}

    monkeypatch.setattr(gui3, "add_task", fake_add_task)
    win.cmd_input.setText("task di prova dalla GUI")
    win._send_command()
    assert len(chiamate) == 1
    assert "prova" in chiamate[0]["title"]
    assert win.cmd_input.text() == ""  # input pulito dopo l'invio
    assert "task-smoke-1" in win.status_lbl.text()


def test_tessere_plancia_mappano_pannelli_reali(gui3):
    # ogni tessera deve puntare a un pannello reale esistente nella mappa
    for _icon, name, _text, _tint, key in gui3.TILES:
        assert key in gui3._REAL_PANELS, f"tessera «{name}»: pannello {key} mancante"
    # e la mappa copre tutte le chiavi delle tessere
    tiles_keys = {t[4] for t in gui3.TILES}
    assert tiles_keys == set(gui3._REAL_PANELS.keys())


def test_pannello_reale_apribile(gui3, win):
    win.open_real_panel("fan_control")
    assert len(win._open_windows) == 1
    assert "Raffredda" in win._open_windows[0].windowTitle()


def test_zoom_persistente(gui3, win):
    from GUI import settings_store
    win._set_zoom(120)
    assert settings_store.get_zoom_level() == 120
    win._set_zoom(100)
    assert settings_store.get_zoom_level() == 100
