"""Conftest root — robustezza della collection pytest.

- Qt sempre offscreen, un solo QApplication condiviso (fixture ``qapp``).
- Ignora ``tests/archiviati/`` (esperimenti storici; un file lì dentro è
  troncato su disco e romperebbe l'exit code dell'intera run) e ``project/``
  (workspace runtime dei worker, non test del repository).
- Garantisce che la root del repo sia in sys.path anche quando pytest
  viene invocato da fuori (pytest /abs/path/byte-swarmy/tests).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def qapp():
    """QApplication singleton, riutilizzato da tutti i test GUI."""
    import gc

    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app
    # Teardown pulito: senza questo, i widget top-level mai chiusi dai test
    # vengono distrutti da Sip a interpreter shutdown (cleanup_on_exit),
    # con segfault post-summary (exit 139) nonostante i test verdi.
    # deleteLater (non close): niente closeEvent/QMessageBox a fine sessione.
    try:
        for widget in app.topLevelWidgets():
            try:
                widget.deleteLater()
            except Exception:
                pass
        app.processEvents()
        gc.collect()
    except Exception:
        pass


@pytest.fixture(autouse=True)
def _isolate_gui_settings(tmp_path, monkeypatch):
    """Isola CONFIG/settings.json reale: ogni test parte dai default.

    Evita che lo stato utente (es. zoom_level != 100) o i test che
    persistono preferenze GUI (test_zoom, combo tema) contaminino gli
    altri test e il file di configurazione dell'utente.
    """
    from GUI import settings_store

    monkeypatch.setattr(
        settings_store, "SETTINGS_FILE", str(tmp_path / "settings.json"))
    yield


@pytest.fixture(autouse=True)
def _isolate_persistent_memory(tmp_path, monkeypatch):
    """Isola state/persistent_memory.json e state/preferences.db reali.

    I test che invocano clarify()/build_context_for_prompt() non devono
    contaminare le preferenze utente persistenti della macchina.
    """
    import CORE.persistent_memory as pm

    monkeypatch.setattr(pm, "MEMORY_FILE", tmp_path / "persistent_memory.json")
    yield


collect_ignore = [
    str(ROOT / "tests" / "archiviati"),
    str(ROOT / "project"),
]
