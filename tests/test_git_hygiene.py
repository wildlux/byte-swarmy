"""test_git_hygiene.py — git hygiene: findings su stato repo mockato.

Offline, deterministico: nessun git reale richiesto (mock di _git e ROOT).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import tools.git_hygiene as gh  # noqa: E402


def _run(argv, tmp_path, monkeypatch, git_outputs):
    monkeypatch.setattr(gh, "ROOT", tmp_path)
    monkeypatch.setattr(gh, "_git", lambda args, timeout=15.0: git_outputs.get(tuple(args), ""))
    return gh.main(argv)


def test_junk_untracked_e_segnalato(tmp_path, monkeypatch):
    git_outputs = {
        ("status", "--porcelain", "--untracked-files=all"): "?? foo.bak\n?? ok.txt\n",
        ("ls-files",): "",
        ("log", "--oneline", "-15"): "",
        ("rev-parse", "--abbrev-ref", "HEAD"): "main\n",
        ("rev-parse", "--abbrev-ref", "main@{upstream}"): "origin/main\n",
    }
    rc = _run([], tmp_path, monkeypatch, git_outputs)
    assert rc == 1  # warning found


def test_tracked_file_grande_e_senza_newline(tmp_path, monkeypatch):
    big = tmp_path / "big.txt"
    big.write_bytes(b"x" * (600 * 1024))  # > 500KB
    nonl = tmp_path / "nonl.py"
    nonl.write_text("print('hi')", encoding="utf-8")  # no final newline
    git_outputs = {
        ("status", "--porcelain", "--untracked-files=all"): "",
        ("ls-files",): "big.txt\nnonl.py\n",
        ("log", "--oneline", "-15"): "abc123 feat: ok\n",
        ("rev-parse", "--abbrev-ref", "HEAD"): "main\n",
        ("rev-parse", "--abbrev-ref", "main@{upstream}"): "origin/main\n",
    }
    # .gitignore presente con tutti i pattern
    (tmp_path / ".gitignore").write_text("\n".join(gh.COMMON_IGNORE) + "\n", encoding="utf-8")
    rc = _run(["--json"], tmp_path, monkeypatch, git_outputs)
    assert rc == 1


def test_clean_repo_restituisce_zero(tmp_path, monkeypatch):
    ok = tmp_path / "ok.py"
    ok.write_text("print('ok')\n", encoding="utf-8")
    git_outputs = {
        ("status", "--porcelain", "--untracked-files=all"): "",
        ("ls-files",): "ok.py\n",
        ("log", "--oneline", "-15"): "abc123 feat: clean\n",
        ("rev-parse", "--abbrev-ref", "HEAD"): "main\n",
        ("rev-parse", "--abbrev-ref", "main@{upstream}"): "origin/main\n",
    }
    (tmp_path / ".gitignore").write_text("\n".join(gh.COMMON_IGNORE) + "\n", encoding="utf-8")
    rc = _run([], tmp_path, monkeypatch, git_outputs)
    assert rc == 0


def test_gitignore_mancante_segnalato(tmp_path, monkeypatch):
    git_outputs = {
        ("status", "--porcelain", "--untracked-files=all"): "",
        ("ls-files",): "",
        ("log", "--oneline", "-15"): "abc123 feat: ok\n",
        ("rev-parse", "--abbrev-ref", "HEAD"): "main\n",
        ("rev-parse", "--abbrev-ref", "main@{upstream}"): "origin/main\n",
    }
    rc = _run([], tmp_path, monkeypatch, git_outputs)
    assert rc == 1
