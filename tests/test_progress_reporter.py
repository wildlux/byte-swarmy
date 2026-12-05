"""test_progress_reporter.py — progress reporter: _count, max_temp, PID dead.

Offline, deterministico: nessun LLM, nessuna rete. Usa log e out su tmp_path.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import tools.progress_reporter as pr  # noqa: E402


def test_count_regex_e_fallback_su_regex_invalida():
    text = "a b a b a"
    assert pr._count(text, r"a") == 3
    # regex invalida -> fallback count
    assert pr._count("abc(", "(") == 1


def test_max_temp_legge_sysfs_mockato(tmp_path, monkeypatch):
    # crea due file temp fake
    d1 = tmp_path / "t1"
    d2 = tmp_path / "t2"
    d1.write_text("45000\n", encoding="utf-8")
    d2.write_text("61000\n", encoding="utf-8")
    monkeypatch.setattr(pr.glob, "glob", lambda pattern: [str(d1), str(d2)])
    assert pr.max_temp() == 61.0


def test_main_max_cycles_scrive_riga_e_termina(tmp_path, monkeypatch):
    log = tmp_path / "job.log"
    log.write_text("=== sessione A ===\nexternal benchmark results salvati in x\n",
                   encoding="utf-8")
    out = tmp_path / "progress.txt"
    # evita sleep lungo
    monkeypatch.setattr(pr.time, "sleep", lambda s: None)
    monkeypatch.setattr(pr, "max_temp", lambda: 50.0)
    monkeypatch.setattr(sys, "argv", [
        "progress_reporter.py",
        "--log", str(log),
        "--out", str(out),
        "--total", "2",
        "--every", "0",
        "--max-cycles", "1",
        "--label", "testjob",
    ])
    rc = pr.main()
    assert rc == 0
    content = out.read_text(encoding="utf-8")
    assert "AVVIO reporter 'testjob'" in content
    assert "completate 1/2" in content or "completate" in content


def test_main_pid_morto_termina_subito(tmp_path, monkeypatch):
    log = tmp_path / "job.log"
    log.write_text("=== sessione A ===\n", encoding="utf-8")
    out = tmp_path / "progress.txt"
    monkeypatch.setattr(pr.time, "sleep", lambda s: None)
    monkeypatch.setattr(pr, "max_temp", lambda: 50.0)
    # PID sicuramente inesistente
    dead_pid = 999999
    monkeypatch.setattr(sys, "argv", [
        "progress_reporter.py",
        "--log", str(log),
        "--out", str(out),
        "--total", "2",
        "--every", "0",
        "--pid", str(dead_pid),
        "--max-cycles", "5",
        "--label", "testjob",
    ])
    rc = pr.main()
    assert rc == 0
    content = out.read_text(encoding="utf-8")
    assert "TERMINATO" in content
