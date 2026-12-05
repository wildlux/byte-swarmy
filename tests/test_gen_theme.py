"""test_gen_theme.py — gen_theme: generazione QSS da palette.

Offline, deterministico: nessuna GUI, nessuna rete.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import tools.gen_theme as gt  # noqa: E402


def test_generate_sostituisce_colori_palette():
    out = gt.generate("dracula")
    # dracula accent
    assert "#bd93f9" in out.lower() or "#bd93f9" in out
    # base window dark should be replaced
    assert "#14171d" not in out.lower()


def test_generate_tema_sconosciuto():
    try:
        gt.generate("nope")
    except KeyError:
        pass
    else:
        raise AssertionError("atteso KeyError")


def test_main_list(capsys):
    rc = gt.main(["--list"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "dracula" in out
    assert "nord" in out


def test_main_scrive_file_in_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr(gt, "THEME_DIR", tmp_path)
    rc = gt.main(["dracula"])
    assert rc == 0
    p = tmp_path / "dracula.qss"
    assert p.exists()
    content = p.read_text(encoding="utf-8")
    assert "#bd93f9" in content
