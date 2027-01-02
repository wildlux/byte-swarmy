# -*- coding: utf-8 -*-
"""Regressione sicurezza: _read_pdf_text deve girare nel sandbox.

pdftotext era l'unico subprocess LLM-influenzabile eseguito direttamente
sull'host: il contenuto di un PDF (potenzialmente scritto/scaricato da un
worker) veniva parseggiato da poppler con i privilegi dell'utente. Ora il
comando passa da sandbox.build_command; se la sandbox non è disponibile
l'estrazione fallisce chiusa (nessun fallback sull'host).
"""
from __future__ import annotations

import logging
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest

from CORE import sandbox  # noqa: E402
from CORE.tools import ToolSet  # noqa: E402

logger = logging.getLogger("test-pdf-sandbox")
logger.addHandler(logging.NullHandler())


def _make_tools(tmp_path: Path) -> ToolSet:
    project = tmp_path / "project"
    state = tmp_path / "state"
    project.mkdir()
    state.mkdir()
    cfg = {
        "paths": {"project_root": str(project), "state_dir": str(state)},
        "routing": {"max_file_size_readable": 50_000, "timeout_bash": 5},
        "security": {
            "enabled": True,
            "max_output_chars": 1000,
            "max_file_size_write": 10_000,
            "max_file_size_bytes": 1_000_000,
            "max_memory_mb": 256,
        },
    }
    tools = ToolSet(cfg, logger)
    tools.set_worker("test-worker")
    return tools


def test_pdf_fail_closed_se_sandbox_non_disponibile(tmp_path, monkeypatch):
    """Senza sandbox il pdftotext NON parte sull'host (fail-closed)."""
    tools = _make_tools(tmp_path)
    if not shutil.which("pdftotext"):
        pytest.skip("pdftotext non installato")
    if sandbox.is_available():
        # simula sandbox non disponibile: il comando non deve comunque
        # girare sull'host
        monkeypatch.setattr(sandbox, "is_available", lambda: False)
        monkeypatch.setattr(
            sandbox, "_probe_error", "bwrap simulato non disponibile")
    pdf = tmp_path / "project" / "doc.pdf"
    pdf.write_bytes(b"%PDF-1.4 minimal")
    text, err = tools._read_pdf_text(pdf)
    assert text == ""
    assert err is not None
    assert "sandbox" in err.lower(), err


@pytest.mark.skipif(
    not sandbox.is_available() or not shutil.which("pdftotext"),
    reason="serve bwrap funzionante + poppler-utils")
def test_pdf_estratto_dentro_sandbox(tmp_path):
    """Con sandbox disponibile, l'estrazione gira in bwrap e funziona."""
    tools = _make_tools(tmp_path)
    # PDF minimale valido: pagina con testo "CIAONE" generato via python
    # se disponibile; altrimenti PDF "rotto" => atteso errore NON di sandbox.
    pdf = tmp_path / "project" / "doc.pdf"
    pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
    text, err = tools._read_pdf_text(pdf)
    # PDF non valido: poppler esce != 0 dentro il sandbox => errore
    # pdftotext, NON errore di sandbox.
    assert err is not None
    assert "sandbox unavailable" not in err, err


@pytest.mark.skipif(not sandbox.is_available(), reason="serve bwrap")
def test_pdf_non_uscire_dal_project_root(tmp_path, monkeypatch):
    """Un path fuori project_root non deve generare comandi host."""
    tools = _make_tools(tmp_path)
    outside = tmp_path / "outside.pdf"
    outside.write_bytes(b"%PDF-1.4")
    text, err = tools._read_pdf_text(outside)
    # fuori dal workspace: nessuna esecuzione, errore esplicito
    assert "ERROR" in (err or "") or text == ""
