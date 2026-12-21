# -*- coding: utf-8 -*-
"""Mixin Worker: refs injection + initial prompt (Blocco 3a)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from CORE.planner import Planner


class WorkerPromptMixin:
    def _build_initial_prompt(self, task: dict,
                              correction: str = "",
                              model_key: Optional[str] = None) -> str:
        ctx = self._build_ctx(task, model_key=model_key)

        correction_block = (
            f"## CORRECTION (previous attempt failed)\n"
            f"{correction[:500]}\n\n" if correction else ""
        )

        # 🆕 Skill procedurale: se una skill matcha il task la iniettiamo.
        # Per i modelli piccoli la skill riduce le scelte libere: seguono
        # la ricetta (passi + template) invece di progettare da zero.
        # Guardia anti-duplicato: al retry la description contiene GIA' la
        # skill (il correction prompt la re-inietta) — non duplicare.
        skill_block = ""
        oneshot_block = ""
        try:
            _desc = str(task.get("description", ""))
            if "## SKILL" not in _desc:
                from CORE.skills import find_skill, format_skill_block
                _sk = find_skill(task.get("title", ""), _desc)
                if _sk is not None:
                    skill_block = format_skill_block(_sk)
                    _skid = str(_sk.get("id", ""))
                    if _skid.startswith("pyqt6"):
                        skill_block += (
                            "GUI CALL FORMAT (required):\n"
                            '{"thought":"create gui","action":"write_file",'
                            '"args":["main.py","import sys\\n'
                            'from PyQt6.QtWidgets import QApplication, QWidget\\n'
                            'class MainWindow(QWidget):\\n    pass\\n'
                            "if __name__ == '__main__':\\n"
                            '    app = QApplication(sys.argv)\\n'
                            '    window = MainWindow()\\n'
                            '    window.show()\\n'
                            '    sys.exit(app.exec())"],"done":false}\n'
                            "Write the ENTIRE SKILL TEMPLATE above as the "
                            "content (JSON string with \\n), replacing only "
                            "the {{...}} placeholders. Never send a short "
                            "or placeholder text. "
                            "Use relative path 'main.py' (never fake/absolute paths). "
                            "After lint_code OK -> done=true.\n\n"
                        )
            # One-shot generici (compatti) per aumentare aderenza formato/tool.
            _task_text = (str(task.get("title", "")) + " " + str(task.get("description", ""))).lower()
            _allowed = set(self.tools.allowed_tools()) if hasattr(self.tools, "allowed_tools") else set()
            _has = lambda name: (name in _allowed) or (not _allowed)
            if "docstring" in _task_text and _has("add_docstring"):
                oneshot_block = (
                    "## ONE-SHOT (correct format)\n"
                    '{"thought":"add docstring","action":"add_docstring",'
                    '"args":["path/file.py","function_name","One-line docstring."],"done":false}\n'
                    "After tool OK: "
                    '{"thought":"done","action":"none","args":[],"done":true,"result":"docstring added"}\n\n'
                )
            elif "pyqt" in _task_text and _has("write_file"):
                oneshot_block = (
                    "## ONE-SHOT (correct format)\n"
                    '{"thought":"write gui","action":"write_file",'
                    '"args":["main.py","import sys\\n'
                    'from PyQt6.QtWidgets import QApplication, QWidget\\n'
                    'class MainWindow(QWidget):\\n    pass\\n'
                    "if __name__ == '__main__':\\n"
                    '    app = QApplication(sys.argv)\\n'
                    '    window = MainWindow()\\n'
                    '    window.show()\\n'
                    '    sys.exit(app.exec())"],"done":false}\n'
                    "Write the ENTIRE template code as the content "
                    "(do not send a short or placeholder text).\n"
                    "After lint OK: "
                    '{"thought":"done","action":"none","args":[],"done":true,"result":"gui created"}\n\n'
                )
        except Exception:
            skill_block = ""  # fail-open: mai bloccare il worker per le skill

        # 🆕 Cycle 82: iniezione condizionale di cheat sheet (GUI/refs/*)
        # come RIFERIMENTO, non come ricetta ("follow exactly"). Riduce le
        # allucinazioni su API comuni (PyQt6, ToolSet, debt ledger) senza
        # affidarsi al worker che scelga di leggerli. Soglia: >=2 keyword
        # matchate (evita il bug py-json-store: keyword generiche che
        # hijackano il prompt). Max 2 ref, ciascuno troncato a 600 char.
        refs_block = self._build_refs_block(task)
        marker_block = self._required_marker_line(task)

        # 🆕 Retrieval di codice: simboli rilevanti al task dal code_map.
        # Riduce il contesto (solo chunk pertinenti) → meno RAM/token.
        code_symbols_block = ""
        try:
            from CORE.retrieval import retrieve_code_symbols_hybrid, format_code_symbols
            _syms = retrieve_code_symbols_hybrid(
                "project", str(task.get("title", "")) + " " + str(task.get("description", "")),
                k=5)
            code_symbols_block = format_code_symbols(_syms)
            # Retrieval profondo: aggiungi il contenuto dei top-2 file rilevanti.
            try:
                from pathlib import Path as _P
                _seen_files = set()
                _file_chunks = []
                for _s in _syms[:2]:
                    _f = _s.get("file", "")
                    if _f in _seen_files:
                        continue
                    _seen_files.add(_f)
                    _fp = _P("project") / _f
                    if _fp.exists() and _fp.is_file():
                        _content = _fp.read_text(encoding="utf-8", errors="replace")[:400]
                        _file_chunks.append(f"--- {_f} (excerpt) ---\n{_content}")
                if _file_chunks:
                    code_symbols_block += "\n" + "\n".join(_file_chunks)
            except Exception:
                pass
        except Exception:
            code_symbols_block = ""

        _raw = (
            f"TASK: {task.get('title', '')} | DESC: {task.get('description', '')} | "
            f"STATE: {self._project_state()} | CTX: {ctx} | "
            f"RULES: {Planner.WORKER_CONSTRAINTS} | SKILL: {skill_block}\n"
            f"{oneshot_block}"
            f"REFS (API reference — use these, do not invent):\n{refs_block}\n"
            f"{marker_block}"
            f"{code_symbols_block}\n"
            "PLAN: 1.write_file 2.read/lint verify 3.done=true\n"
            f"{correction_block}"
            "First step (JSON only):"
        )
        return _raw

    # 🆕 Cycle 82: mappa task -> cheat sheet (deterministica, soglia >=2)
    # 🆕 Cycle 83: ref per window manager espliciti. I trigger (nome del
    # WM) DEVONO comparire: un task "crea GUI" generico non inietta
    # nessun ref WM (evita cross-contamination). I boost aggiungono score
    # ma non triggerano da soli.
    _REF_KEYWORDS = {
        "GUI/refs/pyqt6.md": [
            "pyqt", "pyqt6", "pyqt5", "pyqt4",
            "qapplication", "qmainwindow", "qlabel", "qpushbutton",
            "qwidget", "qboxlayout", "qthread", "pyqtsignal", "pyqtslot",
        ],
        "GUI/refs/pyside6.md": [
            "pyside", "pyside6", "pyside2", "shiboken",
            "qapplication", "qmainwindow", "qlabel", "qpushbutton",
        ],
        "GUI/refs/tkinter.md": [
            "tkinter", "ttk", "tk.Tk", "mainloop", "tkinter.ttk",
        ],
        "GUI/refs/toolset_api.md": [
            "tool", "read_file", "write_file", "patch", "api",
            "toolset", "read_document", "list_refs", "run_test",
            "git_commit", "git_diff",
        ],
        "GUI/refs/debt_ledger.md": [
            "ledger", "debt", "refactor", "next", "mark", "done",
            "item", "coda", "stale", "context",
        ],
    }

    # Trigger obbligatori per i ref WM (vuoto = nessun trigger, soglia normale)
    _REF_TRIGGERS = {
        "GUI/refs/pyqt6.md": ["pyqt", "pyqt6", "pyqt5", "pyqt4",
                              "qapplication", "qmainwindow"],
        "GUI/refs/pyside6.md": ["pyside", "pyside6", "pyside2", "shiboken"],
        "GUI/refs/tkinter.md": ["tkinter", "ttk"],
    }

    # Soglia minima di score per ref (default 2)
    _REF_THRESHOLD = {
        "GUI/refs/pyqt6.md": 1,
        "GUI/refs/pyside6.md": 1,
        "GUI/refs/tkinter.md": 1,
    }

    # 🆕 robustezza: trigger "di famiglia" (specifici, NON condivisi tipo
    # QApplication). Se una famiglia Qt è esplicitamente menzionata,
    # l'altra famiglia in conflitto NON viene iniettata (evita
    # pyqtSignal su task PySide6 e viceversa). QApplication/QMainWindow
    # restano trigger condivisi solo quando NESSUNA famiglia è esplicita
    # (default PyQt6).
    _REF_FAMILY_TRIGGERS = {
        "GUI/refs/pyqt6.md": ("pyqt", "pyqt6", "pyqt5", "pyqt4"),
        "GUI/refs/pyside6.md": ("pyside", "pyside6", "pyside2", "shiboken"),
        "GUI/refs/tkinter.md": ("tkinter", "ttk"),
    }
    # Gruppi in conflitto: se l'altro membro è esplicito e io no → skip.
    _REF_CONFLICTS = {
        "GUI/refs/pyqt6.md": "GUI/refs/pyside6.md",
        "GUI/refs/pyside6.md": "GUI/refs/pyqt6.md",
    }

    def _build_refs_block(self, task: dict) -> str:
        """Seleziona e inietta i ref rilevanti.

        🆕 Cycle 83: per i ref WM il trigger (nome del WM) deve comparire,
        altrimenti il ref non viene iniettato (niente cross-contamination).
        Matching per confine di parola (regex), non substring, per evitare
        falsi positivi (es. "tk" in "toolkit").
        """
        try:
            import re as _re
            text = (str(task.get("title", "")) + " "
                    + str(task.get("description", ""))).lower()

            # Refs ESPLICITI del task (eval/API): nomi tipo "ledger_api".
            # Cercali prima nel progetto e poi nel repo (le cheat sheet
            # vivono in GUI/refs/, fuori dalla project root dei worker).
            explicit: list[str] = []
            ctx = task.get("context")
            raw_refs = (ctx.get("refs") or ()) if isinstance(ctx, dict) else ()
            repo_root = Path(__file__).resolve().parent.parent
            for ref in raw_refs:
                name = str(ref or "").strip()
                if not name:
                    continue
                candidates = ([name] if name.endswith((".md", ".txt"))
                              else [f"GUI/refs/{name}.md", name])
                for rel in candidates:
                    found = False
                    for base in (self.tools.project_root, repo_root):
                        full = base / rel
                        try:
                            full = full.resolve()
                            full.relative_to(base.resolve())
                        except (OSError, ValueError):
                            continue
                        if full.is_file():
                            if rel not in explicit:
                                explicit.append(rel)
                            found = True
                            break
                    if found:
                        break

            def _wb(k: str) -> bool:
                return bool(_re.search(
                    r"(?<!\w)" + _re.escape(k) + r"(?!\w)", text))

            # 🆕 robustezza: hit per famiglia (specifici, non condivisi)
            fam_hits = {rp: sum(1 for k in fam
                                if _wb(k))
                        for rp, fam in self._REF_FAMILY_TRIGGERS.items()}

            scored = []
            for ref_path, kws in self._REF_KEYWORDS.items():
                triggers = self._REF_TRIGGERS.get(ref_path, [])
                if triggers:
                    trigger_hits = sum(1 for k in triggers if _wb(k))
                    if trigger_hits == 0:
                        continue  # WM non menzionato -> skip
                else:
                    trigger_hits = 0
                # 🆕 mutua esclusione famiglie: se il conflitto è
                # esplicitamente menzionato e la mia famiglia no → skip.
                # Task "converti pyqt6 in pyside6" (entrambe esplicite)
                # inietta entrambi — comportamento intenzionale.
                other = self._REF_CONFLICTS.get(ref_path)
                if other is not None:
                    if fam_hits.get(ref_path, 0) == 0 and \
                            fam_hits.get(other, 0) > 0:
                        continue
                score = sum(1 for k in kws if _wb(k))
                threshold = self._REF_THRESHOLD.get(ref_path, 2)
                if score >= threshold:
                    scored.append((score + trigger_hits * 10, ref_path))
            scored.sort(reverse=True)
            chosen = list(explicit)
            for _, rp in scored:
                if rp not in chosen:
                    chosen.append(rp)
                if len(chosen) >= 3:
                    break
            chosen = chosen[:3]
            if not chosen:
                return "(none)"
            parts = []
            for rp in chosen:
                for base in (self.tools.project_root, repo_root):
                    try:
                        full = base / rp
                        if not full.is_file():
                            continue
                        content = full.read_text(
                            encoding="utf-8", errors="replace")
                        # Un ref ESPLICITO del task serve per intero utile:
                        # 600 char tagliavano pyqtSignal da pyqt6.md.
                        cap = 1500 if rp in explicit else 600
                        parts.append(f"--- {rp} ---\n{content[:cap]}")
                        break
                    except Exception:
                        continue
            return "\n".join(parts) if parts else "(none)"
        except Exception:
            return "(none)"  # fail-open

