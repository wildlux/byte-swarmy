"""Conftest root — robustezza della collection pytest.

- Qt sempre offscreen, un solo QApplication condiviso (fixture ``qapp``).
- Ignora ``tests/archiviati/`` (esperimenti storici; un file lì dentro è
  troncato su disco e romperebbe l'exit code dell'intera run) e ``project/``
  (workspace runtime dei worker, non test del repository).
- Garantisce che la root del repo sia in sys.path anche quando pytest
  viene invocato da fuori (pytest /abs/path/byte-swarmy/tests).
- Marcatori: unit, integration, live_llm, stress, endurance, gui, slow.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# I test non devono scrivere nel log di sicurezza reale (logs/security.log).
os.environ.setdefault(
    "BYTE_SWARM_SECURITY_LOG_DIR", tempfile.mkdtemp(prefix="bswarm-pytest-sec-"))

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402

# ── Markers ──────────────────────────────────────────────────────────
# Definisci i marker pytest così non appaiono come "unknown"
pytest.mark.unit = pytest.mark.unit
pytest.mark.integration = pytest.mark.integration
pytest.mark.live_llm = pytest.mark.live_llm
pytest.mark.stress = pytest.mark.stress
pytest.mark.endurance = pytest.mark.endurance
pytest.mark.gui = pytest.mark.gui
pytest.mark.slow = pytest.mark.slow


@pytest.fixture(scope="session", autouse=True)
def qapp():
    """QApplication singleton, riutilizzato da tutti i test GUI.

    Se PyQt6 non è installato i test non-GUI devono comunque girare:
    la fixture non deve far fallire l'intera suite in setup.
    """
    import gc

    try:
        from PyQt6.QtWidgets import QApplication
    except Exception:
        yield None
        return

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


# ── Helper: check if item has a marker ──────────────────────────────
def _has_marker(item, marker_name: str) -> bool:
    """Compatibile con diverse versioni di pytest."""
    # Metodo 1: item.markers (lista di Markers)
    try:
        markers = item.markers
        if hasattr(markers, '__iter__'):
            return any(m.name == marker_name for m in markers)
    except Exception:
        pass
    # Metodo 2: item.get_closest_marker (py >= 7.0)
    try:
        marker = item.get_closest_marker(marker_name)
        if marker:
            return True
    except Exception:
        pass
    # Metodo 3: item.get_marker (py >= 7.2)
    try:
        marker = item.get_marker(marker_name)
        if marker:
            return True
    except AttributeError:
        pass
    return False


# ── Category auto-assignment (selective) ────────────────────────────
# Questi marker vengono assegnati SOLO se le condizioni sono vere,
# NON a tutti i test. Usa pytest_collection_modifyitems per applicarli
# in modo intelligente.

_GUI_HINTS = (
    "pyqt6", "pyside", "qtwidgets", "qtcore", "qtgui",
    "qapplication", "qmainwindow", "qdialog",
    "control_center", "logviewer",
)

_SKIP_GUI_KEYWORDS = [
    "best_practice", "bp_", "checklist", "threat_model",
    "react", "electron", "tauri", "php", "wordpress", "cms",
    "behavioral", "diary", "llm_tuner", "skill", "prompt",
    "fuzz", "security", "routing", "harness", "workflow",
    "test_settings", "test_constants", "test_config",
    "model_selector", "external_bench", "stability",
]


def _is_gui_test_by_name(item) -> bool:
    """Determina se un test è GUI basandosi sul nome e sul contenuto.
    Restituisce True solo per test che realmente richiedono Qt."""
    path = str(getattr(item, "fspath", "") or "").replace("\\", "/")
    name = Path(path).name.lower()

    # File esplicitamente GUI → marker
    if name.startswith("test_gui"):
        return True
    if name == "test_zoom.py":
        return True
    if "control_center" in name and "gui" in name.lower():
        return True
    if "logviewer" in name:
        return True

    # Contenuto file: cerca hint Qt
    try:
        text = Path(path).read_text(encoding="utf-8", errors="ignore").lower()
    except Exception:
        return False

    # Se il file ha hint Qt → è GUI (a meno che non sia non-GUI per keyword)
    if any(h in text for h in _GUI_HINTS):
        # Escludi se contiene parole chiave non-GUI
        if any(kw in text for kw in _SKIP_GUI_KEYWORDS):
            return False
        return True

    # Altrimenti, cerca marker esplicito
    markers = []
    try:
        markers = [m.name for m in item.markers]
    except Exception:
        pass
    if "gui" in markers:
        return True

    return False


def _looks_gui_path(path: Path) -> bool:
    """Versione old per i filtri di collection (pytest_ignore_collect)."""
    n = Path(path).name.lower()
    if n == "conftest.py":
        return False
    if (n.startswith("test_gui") or "gui" in n
            or "control_center" in n or "logviewer" in n
            or n == "test_zoom.py"):
        return True
    try:
        t = Path(path).read_text(encoding="utf-8", errors="ignore").lower()
    except Exception:
        return False
    return any(h in t for h in _GUI_HINTS)


def _qt_available() -> bool:
    try:
        import importlib
        importlib.import_module("PyQt6.QtWidgets")
        return True
    except Exception:
        return False


class _IgnoredGuiModule(pytest.Module):
    """Modulo GUI vuoto quando PyQt6 non è disponibile."""

    def collect(self):
        return []


def pytest_ignore_collect(collection_path, config):
    """Senza PyQt6 ignora i file GUI: il motore non-GUI resta verificabile."""
    try:
        path = Path(collection_path)
    except Exception:
        return None
    if path.suffix != ".py":
        return None
    if not _qt_available() and _looks_gui_path(path):
        return True
    return None


def pytest_pycollect_makemodule(module_path, parent):
    """Copre anche i file passati esplicitamente a pytest (initpaths)."""
    try:
        path = Path(module_path)
    except Exception:
        return None
    if path.suffix == ".py" and not _qt_available() and _looks_gui_path(path):
        return _IgnoredGuiModule.from_parent(parent, path=path)
    return None


def pytest_collection_modifyitems(config, items):
    """Assegna marker GUI selettivo a test che realmente ne hanno bisogno."""
    for item in items:
        # Assegna marker GUI basato su analisi (NON a tutti i test)
        if _is_gui_test_by_name(item):
            item.add_marker(pytest.mark.gui)

        # Assegna marker slow SOLO per test intrinsecamente lenti
        # Basato sul nome del file o marker esistente
        test_name = item.name.lower()
        test_path = str(item.fspath).lower()

        # Test che sono conosciuti come lenti
        slow_patterns = [
            "hardcore", "usability", "security",
            "bench", "mcp_e2e", "external_bench",
            "timestral_full", "cycle",
        ]
        is_slow = any(p in test_name or p in test_path for p in slow_patterns)

        if is_slow:
            item.add_marker(pytest.mark.slow)

        # Assegna marker live_llm per test e2e che richiedono Ollama reale
        # Ma solo se il test NON è già marcato gui
        marker_names = _has_marker(item, "gui")
        if not marker_names:
            test_path_str = str(item.fspath)
            if "e2e" in test_path_str and "ollama" not in test_path_str.lower():
                # Controlla se il test usa ModelClient con host reale
                try:
                    src = Path(test_path_str).read_text(encoding="utf-8", errors="ignore").lower()
                    if "modelclient" in src or "ollama" in src:
                        item.add_marker(pytest.mark.live_llm)
                except Exception:
                    pass

        # Assegna marker integration per test che sono parametrizzati
        # o usano mock esterni ma non sono unit puri
        if not _has_marker(item, "gui") and not _has_marker(item, "slow") \
                and not _has_marker(item, "live_llm"):
            # Integration se ha parametrize
            if item.get_closest_marker("parametrize"):
                item.add_marker(pytest.mark.integration)
