"""test_claude_gui3_original.py — il prototipo CLAUDE/gui_3_original resta collegato.

Smoke test offscreen: importa byte_swarmy_gui_3_original.py dalla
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
MODULE_PATH = ROOT / "byte_swarmy_gui_3_original.py"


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
    assert gui3.HAVE_SWARM, ("byte_swarmy_gui_3_original.py deve riuscire a "
                             "importare i moduli reali (GUI/, CORE/) dalla root del repo")


def test_finestra_costruita_con_dati_reali(gui3, win):
    assert win.stack.count() == 7  # Lavoro, Plancia, RAG, Circuiti, Miglioramenti, Impostazioni, Chat
    # sidebar collegata: liste reali e adapter per OrchestratorMixin
    assert hasattr(win, "files_list") and hasattr(win, "tasks_list")
    assert hasattr(win, "device_panel") and hasattr(win.play_btn, "setText")
    assert win.cmd_input.placeholderText() == "Cosa deve fare lo Sciame di Agenti 🐝?"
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


def test_sezione_modelli_configurabile(gui3, win):
    """La sezione Modelli espone il pannello attori reale in Impostazioni
    e resta apribile come pannello reale dalla Plancia."""
    from GUI.actors_panel import ActorsPanel

    assert "modelli" in gui3._REAL_PANELS
    assert any(t[4] == "modelli" for t in gui3.TILES)
    assert gui3.SlantTabs.NAMES == [
        "🎨 Aspetto", "⚙️ Sistema", "🔧 Avanzate", "🤖 Modelli",
        "🏷️ Etichette",
    ]
    assert win.settings_stack.count() == len(gui3.SlantTabs.NAMES)
    assert win.settings_stack.widget(3) is win.models_settings_tab
    assert isinstance(win.models_panel, ActorsPanel)
    assert win.models_panel.llm_model.count() >= 1
    assert win.models_panel.dec_model.count() >= 1
    assert hasattr(win.models_panel, "ts_cpu_threshold")
    backs = win.models_panel.findChildren(gui3.QPushButton, "back_btn")
    assert backs and all(b.isHidden() for b in backs)

    win.open_real_panel("modelli")
    assert len(win._open_windows) == 1
    finestra = win._open_windows[-1]
    assert isinstance(finestra, ActorsPanel)
    assert "Modelli" in finestra.windowTitle()
    finestra.close()


def test_zoom_persistente(gui3, win):
    from GUI import settings_store
    win._set_zoom(120)
    assert settings_store.get_zoom_level() == 120
    win._set_zoom(100)
    assert settings_store.get_zoom_level() == 100


def test_regressioni_da_log_gui3(gui3, win, monkeypatch, qapp):
    """I casi del log GUI3 restano risolti: QDialog, Code Explorer e Chat."""
    from GUI.chat_panel import ChatPanel
    from GUI.code_explorer import CodeExplorer

    p = win._chat_page_panel
    assert isinstance(p, ChatPanel)

    # Dialog Info/Log: QDialog deve essere importato e utilizzabile.
    monkeypatch.setattr(gui3.QDialog, "exec", lambda self: 0)
    win._show_info_logs()

    # Code Explorer: usa la classe reale CodeExplorer (non CodeExplorerWindow).
    before = len(win._open_windows)
    win._open_code_explorer()
    qapp.processEvents()
    assert len(win._open_windows) == before + 1
    explorer = win._open_windows[-1]
    try:
        assert explorer.windowTitle() == "Code Explorer"
        assert isinstance(explorer.centralWidget(), CodeExplorer)
    finally:
        explorer.close()

    # Chat: costruzione, bolle e paintEvent senza TypeError/QTextEdit.
    p.output.clear()
    p._append_card("user", "Domanda", meta="Tu · 12:00")
    p._append_card("ai", "Risposta", meta="🤖 modello · 1.0s")
    qapp.processEvents()
    p.output.viewport().repaint()
    p.grab()
    assert len(p._chat_cards) == 2


def test_zoom_riscala_qss_app_e_stili_inline(gui3, win, qapp):
    """A 150% il QSS app-level e gli stili inline devono crescere davvero."""
    prima_qss = qapp.styleSheet()
    win._apply_app_stylesheet(gui3.QSS)
    stile_titolo_base = win.work_title.styleSheet()
    try:
        win._set_zoom(150)
        assert win._zoom == 150
        assert win.zoom_lbl.text() == "150%"
        assert "font-size:24.00px" in win.work_title.styleSheet()
        assert "font-size:21.00px" in qapp.styleSheet()
        assert abs(qapp.font().pointSizeF() - 15.75) < 0.01
        fresco = gui3.label("nuovo", 10)
        fresco.show()
        win._zoom_catchup()
        assert "font-size:15.00px" in fresco.styleSheet()
        fresco.deleteLater()
    finally:
        win._set_zoom(100)
    assert win._zoom == 100
    assert win.zoom_lbl.text() == "100%"
    assert win.work_title.styleSheet() == stile_titolo_base
    assert "font-size:14px" in qapp.styleSheet()
    assert abs(qapp.font().pointSizeF() - 10.5) < 0.01
    qapp.setStyleSheet(prima_qss)


def test_etichette_task_e_gestione_impostazioni(gui3, win, monkeypatch,
                                                tmp_path):
    """Etichette visibili nei task, menu contestuale e tab Impostazioni."""
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QColor
    from PyQt6.QtWidgets import QMenu, QMessageBox

    from CORE import labels as L
    from GUI import task_queue as tq

    monkeypatch.setattr(L, "LABELS_FILE", tmp_path / "labels.json")
    monkeypatch.setattr(L, "DELETED_FILE", tmp_path / "labels_deleted.json")

    stato = {
        "task-1": {
            "id": "task-1", "title": "Task con etichette", "status": "running",
            "labels": ["GUI", "Bug"], "description": "descrizione",
            "parent": None,
        },
        "task-2": {
            "id": "task-2", "title": "Task senza", "status": "done",
            "labels": None, "description": "descrizione", "parent": None,
        },
    }
    aggiornamenti = []

    def fake_load(project_path=None):
        righe = []
        for task in stato.values():
            copia = dict(task)
            if isinstance(copia.get("labels"), list):
                copia["labels"] = list(copia["labels"])
            righe.append(copia)
        return righe

    def fake_update(task_id, labels, project_path=None):
        aggiornamenti.append((str(task_id), list(labels)))
        stato[str(task_id)]["labels"] = list(labels)

    monkeypatch.setattr(gui3, "load_tasks", fake_load)
    monkeypatch.setattr(gui3, "update_task_labels", fake_update)
    monkeypatch.setattr(tq, "load_tasks", fake_load)
    monkeypatch.setattr(tq, "update_task_labels", fake_update)

    win._current_project_path = ""
    win._settings_refresh_labels()
    win._refresh_tasks()
    righe = [win.tasks_list.topLevelItem(i).text(0)
             for i in range(win.tasks_list.topLevelItemCount())]
    con_etichette = next(r for r in righe if "Task con etichette" in r)
    senza_etichette = next(r for r in righe if "Task senza" in r)
    assert "🏷" in con_etichette
    assert "#GUI" in con_etichette and "#Bug" in con_etichette
    assert "🏷" not in senza_etichette

    # Menu contestuale: toggle etichetta dal sottomenu.
    menu = QMenu(win)
    sub = menu.addMenu("🏷️ Etichetta")
    win._populate_task_label_menu(sub, "task-1")
    azione_gui = next(a for a in sub.actions()
                      if a.text().startswith("✓ ") and "GUI" in a.text())
    azione_gui.trigger()
    assert aggiornamenti[-1] == ("task-1", ["Bug"])

    sub2 = QMenu(win).addMenu("🏷️ Etichetta")
    win._populate_task_label_menu(sub2, "task-1")
    azione_feature = next(a for a in sub2.actions()
                          if a.text().startswith("   ") and "Feature" in a.text())
    azione_feature.trigger()
    assert aggiornamenti[-1] == ("task-1", ["Bug", "Feature"])

    win._refresh_work_page()
    assert "#Bug" in win.work_status.text()
    assert "#Feature" in win.work_status.text()

    def seleziona_etichetta(nome):
        for i in range(win.labels_settings_list.count()):
            item = win.labels_settings_list.item(i)
            if item.data(Qt.ItemDataRole.UserRole) == nome:
                win.labels_settings_list.setCurrentItem(item)
                return
        raise AssertionError(f"etichetta {nome!r} assente dalla lista")

    assert win.labels_settings_list.count() == len(L.list_labels())

    monkeypatch.setattr(gui3.QInputDialog, "getText",
                        staticmethod(lambda *a, **k: ("TagProva", True)))
    monkeypatch.setattr(gui3.QColorDialog, "getColor",
                        staticmethod(lambda *a, **k: QColor("#123456")))
    win._settings_new_label()
    assert "TagProva" in [x["name"] for x in L.list_labels()]
    assert L.get_color("TagProva") == "#123456"
    seleziona_etichetta("TagProva")

    monkeypatch.setattr(gui3.QColorDialog, "getColor",
                        staticmethod(lambda *a, **k: QColor("#abcdef")))
    win._settings_color_label()
    assert L.get_color("TagProva") == "#abcdef"

    win._toggle_task_label("task-1", "TagProva")
    assert "TagProva" in stato["task-1"]["labels"]
    seleziona_etichetta("TagProva")

    monkeypatch.setattr(gui3.QInputDialog, "getText",
                        staticmethod(lambda *a, **k: ("TagProva2", True)))
    win._settings_rename_label()
    assert L.get_color("TagProva2") == "#abcdef"
    assert "TagProva2" in stato["task-1"]["labels"]
    assert "TagProva" not in stato["task-1"]["labels"]
    seleziona_etichetta("TagProva2")

    monkeypatch.setattr(
        gui3.QMessageBox, "question",
        staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    win._settings_delete_label()
    assert "TagProva2" not in [x["name"] for x in L.list_labels()]
    assert "TagProva2" not in stato["task-1"]["labels"]
