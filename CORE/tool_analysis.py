# -*- coding: utf-8 -*-
"""Mixin ToolSet: analisi/simboli/diagnosi/test/lint/rename (project/)."""

from __future__ import annotations

import difflib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import tokenize
import uuid
from pathlib import Path

from CORE import sandbox
from CORE.regex_controller import DEFAULT_PATTERNS, RegexController
from CORE.tool_support import _as_bool, _tmp_name
from SAFETY.security import SecurityError, safe_project_path

# Controllore regex riusabile: py_class / py_def sono già nei default
_REGEX = RegexController(DEFAULT_PATTERNS)

# Directory escluse dal rename simbolico (generate/dati/ambienti).
_RENAME_SKIP_DIRS = frozenset({
    ".git", ".venv", "venv", "__pycache__", "data", "state",
    "node_modules", "build", "dist", ".pytest_cache", ".mypy_cache",
})


class ToolAnalysisMixin:
    @staticmethod
    def _rename_occurrences(text: str, old: str):
        """Posizioni token NAME + occorrenze in stringhe/commenti."""
        positions = []
        text_hits = 0
        try:
            stream = io.StringIO(text).readline
            for tok in tokenize.generate_tokens(stream):
                if tok.type == tokenize.NAME and tok.string == old:
                    positions.append((tok.start[0], tok.start[1], tok.end[1]))
                elif tok.type in (tokenize.STRING, tokenize.COMMENT):
                    text_hits += len(re.findall(
                        r"\b" + re.escape(old) + r"\b", tok.string))
        except (tokenize.TokenError, IndentationError, SyntaxError):
            positions = []
            text_hits = 0
            for row, line in enumerate(text.splitlines(), 1):
                for m in re.finditer(r"\b" + re.escape(old) + r"\b", line):
                    positions.append((row, m.start(), m.end()))
        return positions, text_hits

    def _rename_plan(self, old: str, new: str) -> list[dict]:
        """Piano di rename senza scritture: testo nuovo per ogni file."""
        plan = []
        root = Path(self.project_root)
        for path in sorted(root.rglob("*.py")):
            if any(part in _RENAME_SKIP_DIRS for part in path.parts):
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            positions, text_hits = self._rename_occurrences(text, old)
            if not positions:
                continue
            lines = text.splitlines(keepends=True)
            for row, start, end in sorted(positions, reverse=True):
                line = lines[row - 1]
                lines[row - 1] = line[:start] + new + line[end:]
            plan.append({
                "path": path,
                "rel": str(path.relative_to(root)),
                "old": text,
                "new": "".join(lines),
                "hits": len(positions),
                "text_hits": text_hits,
            })
        return plan

    @staticmethod
    def _format_rename_diff(plan: list[dict], limit: int = 160) -> list[str]:
        """Righe di diff unificato per l'anteprima del rename."""
        lines = []
        shown = 0
        for item in plan:
            lines.append(f"--- {item['rel']} ({item['hits']})")
            diff = difflib.unified_diff(
                item["old"].splitlines(), item["new"].splitlines(),
                fromfile=item["rel"], tofile=item["rel"], lineterm="")
            for line in diff:
                if shown >= limit:
                    lines.append("... (diff troncato)")
                    return lines
                lines.append(line)
                shown += 1
        return lines

    def rename_symbol(self, old_symbol: str, new_symbol: str,
                      apply: bool = False) -> str:
        """Rinomina un simbolo nei .py: default = solo anteprima.

        Usa i token NAME (non regex): stringhe e commenti non vengono toccati.
        Con `apply=True` scrive in modo transazionale e salva uno snapshot
        ripristinabile con `restore_snapshot(id)`.
        """
        try:
            valid = re.compile(r"^[A-Za-z_]\w*$")
            if (not isinstance(old_symbol, str)
                    or not isinstance(new_symbol, str)
                    or not valid.match(old_symbol)
                    or not valid.match(new_symbol)):
                return "ERROR: invalid symbols ([A-Za-z_][A-Za-z0-9_]*)."
            if old_symbol == new_symbol:
                return "ERROR: old and new are identical."
            apply = _as_bool(apply)

            plan = self._rename_plan(old_symbol, new_symbol)
            code_hits = sum(p["hits"] for p in plan)
            text_hits = sum(p["text_hits"] for p in plan)
            header = (f"RENAME {old_symbol} -> {new_symbol}\n"
                      f"Files: {len(plan)} | code occurrences: {code_hits} | "
                      f"in strings/comments (not touched): {text_hits}")
            if not plan:
                return header + "\nNo occurrences: no changes."

            if not apply:
                lines = ["RENAME — PREVIEW (no files modified)", header,
                         "To apply: rename_symbol(old, new, apply=True)"]
                lines.extend(self._format_rename_diff(plan))
                return "\n".join(lines)

            sid = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
            base = Path(self.project_root) / "state" / "refactor_snapshots" / sid
            base.mkdir(parents=True, exist_ok=True)
            manifest = {"id": sid, "old": old_symbol, "new": new_symbol,
                        "files": [p["rel"] for p in plan]}
            for item in plan:
                snap = base / item["rel"]
                snap.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item["path"], snap)
            (base / "manifest.json").write_text(
                json.dumps(manifest, indent=2, ensure_ascii=False),
                encoding="utf-8")

            for item in plan:
                tmp = item["path"].parent / _tmp_name(item["path"].name, ".rename")
                tmp.write_text(item["new"], encoding="utf-8")
                os.replace(tmp, item["path"])
            return (f"OK: {code_hits} occurrences in {len(plan)} files. "
                    f"Snapshot '{sid}' — rollback: restore_snapshot('{sid}')")
        except Exception as e:
            return f"ERROR renaming symbol: {e}"

    def restore_snapshot(self, snapshot_id: str) -> str:
        """Ripristina i file di uno snapshot di rename precedente."""
        try:
            sid = str(snapshot_id).strip()
            if not re.fullmatch(r"[A-Za-z0-9_-]+", sid):
                return "ERROR: invalid snapshot_id."
            root = Path(self.project_root).resolve()
            base = root / "state" / "refactor_snapshots" / sid
            manifest_path = base / "manifest.json"
            if not manifest_path.is_file():
                return f"ERROR: snapshot '{sid}' not found."
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            restored = 0
            for rel in manifest.get("files", []):
                source = (base / rel).resolve()
                dest = (root / rel).resolve()
                if not str(dest).startswith(str(root) + os.sep):
                    return "ERROR: snapshot path outside the project."
                if not source.is_file():
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, dest)
                restored += 1
            return f"OK: restored {restored} files from snapshot '{sid}'."
        except Exception as e:
            return f"ERROR restore snapshot: {e}"

    # ----- 20. analyze_complexity -----
    def analyze_complexity(self, path: str) -> str:
        """Calcola una stima della complessità ciclotomatica di un file.

        Conta i punti di decisione (if, for, while, except, with, and, or).
        """
        try:
            full = safe_project_path(path, self.project_root)
            if not full.exists():
                return f"ERROR: file not found: {path}"

            content = full.read_text(encoding="utf-8", errors="replace")
            # Punti di decisione tipici in Python
            decision_points = [
                r"\bif\b", r"\belif\b", r"\bfor\b", r"\bwhile\b",
                r"\bexcept\b", r"\bwith\b", r"\band\b", r"\bor\b"
            ]

            total_complexity = 0
            details = []
            for line in content.splitlines():
                line_complexity = 0
                for p in decision_points:
                    line_complexity += len(re.findall(p, line))
                if line_complexity > 0:
                    total_complexity += line_complexity
                    details.append(f"L{content.splitlines().index(line)+1}: {line.strip()[:50]}...")

            return f"Estimated complexity: {total_complexity}\n" + \
                   ("\n".join(details[:10]) if details else "Linear code, low complexity.")
        except Exception as e:
            return f"ERROR analyzing complexity: {e}"

    # ----- 21. get_call_graph -----
    def get_call_graph(self, symbol: str) -> str:
        """Mappa chi chiama la funzione/classe specificata.

        Cerca nel progetto tutte le chiamate al simbolo fornito.
        """
        # In questo caso, find_references è già l'implementazione di base
        # ma lo specializziamo per mostrare chiaramente la relazione "chi chiama"
        return self.find_references(symbol)

    # ----- 21b. find_dead_code (report-only) -----
    def find_dead_code(self, path: str = ".") -> str:
        """Report di funzioni/classi/import non referenziati: NON modifica file.

        Analisi AST deterministico. L'utente deve verificare i candidati con
        ``find_references`` prima di qualsiasi rimozione (hook e dynamic
        dispatch possono dare falsi positivi).
        """
        try:
            from CORE.dead_code import format_report, scan
            target = path if isinstance(path, str) and path.strip() else "."
            full = safe_project_path(target, self.project_root)
            findings = scan(full)
            label = target if target != "." else "."
            return format_report(findings, label)
        except Exception as e:
            return f"ERROR: ricerca codice morto fallita: {e}"

    # ----- 22. extract_method -----
    def extract_method(self, path: str, old_block: str, new_method_name: str, new_method_body: str) -> str:
        """Sposta un blocco di codice in una nuova funzione e aggiorna la chiamata.

        Sostituisce `old_block` con la chiamata `new_method_name()` e aggiunge
        la definizione di `new_method_body` alla fine del file o prima della funzione corrente.
        """
        try:
            full = safe_project_path(path, self.project_root)
            if not full.exists():
                return f"ERROR: file not found: {path}"

            content = full.read_text(encoding="utf-8", errors="replace")
            if old_block not in content:
                return "ERROR: code block not found in the file."

            # 1. Sostituisci il blocco con la chiamata
            new_content = content.replace(old_block, f"{new_method_name}()")

            # 2. Aggiungi la definizione della nuova funzione alla fine del file
            # (In un'implementazione avanzata, cercheremmo il posto giusto per evitarne l'ombra)
            new_content += f"\n\ndef {new_method_name}():\n    {new_method_body}\n"

            if len(new_content) > self.max_write_bytes:
                return "ERROR: resulting file too large."

            tmp = full.parent / _tmp_name(full.name, ".extract")
            tmp.write_text(new_content, encoding="utf-8")
            os.replace(tmp, full)

            return f"OK: extracted '{new_method_name}' in {path}"
        except Exception as e:
            return f"ERROR extracting method: {e}"

    # ----- 15. analyze_project -----
    def analyze_project(self) -> str:
        """Genera una mappa strutturale del progetto (classi e funzioni).

        Scansiona i file .py in project/ e usa regex per identificare le definizioni.
        """
        results = []
        try:
            files = sorted(self.project_root.glob("**/*.py"))
            for f in files:
                rel_path = f.relative_to(self.project_root)
                content = f.read_text(encoding="utf-8", errors="replace")

                # Regex per classi e funzioni (via RegexController)
                classes = _REGEX.findall("py_class", content)
                funcs = _REGEX.findall("py_def", content)

                if classes or funcs:
                    entry = f"File: {rel_path}\n"
                    if classes: entry += f"  Classes: {', '.join(classes)}\n"
                    if funcs: entry += f"  Functions: {', '.join(funcs)}\n"
                    results.append(entry)

            if not results:
                return "No classes or functions found in the project."
            return "\n".join(results)
        except Exception as e:
            return f"ERROR analyzing project: {e}"

    # ----- 16. find_references -----
    def find_references(self, symbol: str) -> str:
        """Cerca tutte le occorrenze di un simbolo (funzione/variabile) nel progetto.

        Ritorna i file e le righe in cui il simbolo compare.
        """
        try:
            matches = []
            # Cerchiamo il simbolo come parola intera
            pattern = rf"\b{re.escape(symbol)}\b"
            files = sorted(self.project_root.glob("**/*.py"))
            for f in files:
                rel_path = f.relative_to(self.project_root)
                content = f.read_text(encoding="utf-8", errors="replace")
                for i, line in enumerate(content.splitlines(), 1):
                    if re.search(pattern, line):
                        matches.append(f"{rel_path}:{i} -> {line.strip()}")

            if not matches:
                return f"No occurrences of '{symbol}' found."
            return "\n".join(matches)
        except Exception as e:
            return f"ERROR finding references: {e}"

    # ----- 17. run_test_suite -----
    def list_symbols(self, path: str = "", query: str = "", limit: int = 50) -> str:
        """Elenca simboli dal code_map (opzionale filtro per file/query)."""
        try:
            from CORE.code_map import rebuild, symbols as _symbols
            rebuild(self.project_root)
            rows = _symbols(self.project_root)
            q = str(query or "").lower().strip()
            p = str(path or "").replace("\\", "/").strip()
            out = []
            for r in rows:
                filep = str(r.get("file", ""))
                if p and not filep.replace("\\", "/").endswith(p) and filep != p:
                    continue
                name = str(r.get("name", ""))
                qual = str(r.get("qualname", ""))
                if q and q not in name.lower() and q not in qual.lower():
                    continue
                out.append(f"{filep}:{r.get('line')} {r.get('kind')} {qual or name}{r.get('signature','')}")
                if len(out) >= max(1, min(int(limit or 50), 200)):
                    break
            if not out:
                return "(no symbols)"
            return "SYMBOLS:\n" + "\n".join(out)
        except Exception as e:
            return f"ERROR list_symbols: {e}"

    def open_symbol(self, name: str, path: str = "") -> str:
        """Mostra definizione simbolo usando code_map + read slice."""
        if not name:
            return "ERROR: missing symbol name"
        try:
            from CORE.code_map import rebuild, symbols as _symbols
            rebuild(self.project_root)
            rows = _symbols(self.project_root)
            want = str(name).strip()
            p = str(path or "").replace("\\", "/").strip()
            candidates = []
            for r in rows:
                qual = str(r.get("qualname", ""))
                nm = str(r.get("name", ""))
                filep = str(r.get("file", ""))
                if p and not filep.replace("\\", "/").endswith(p) and filep != p:
                    continue
                if want == qual or want == nm or qual.endswith("." + want):
                    candidates.append(r)
            if not candidates:
                return f"ERROR: symbol not found: {name}"
            r = candidates[0]
            filep = str(r.get("file"))
            line = int(r.get("line") or 1)
            start = max(1, line - 5)
            end = line + 60
            snippet = self.read_file_slice(filep, start, end)
            return f"SYMBOL {r.get('qualname') or r.get('name')} @ {filep}:{line}\n{snippet}"
        except Exception as e:
            return f"ERROR open_symbol: {e}"

    def run_tests(self, target: str = "") -> str:
        """Esegue pytest su un target specifico dentro project/ (test mirato)."""
        root = Path(self.project_root)
        target = str(target or "").strip().replace("\\", "/")
        if not target:
            return self.run_test_suite()
        # consenti solo path relativi semplici sotto project/
        if target.startswith("/") or ".." in Path(target).parts:
            return "ERROR: invalid target path"
        # limita a tests/ o file .py dentro project
        try:
            full = safe_project_path(target, self.project_root, for_write=False)
        except SecurityError as exc:
            return f"ERROR: {exc}"
        if not full.exists():
            return f"ERROR: target not found: {target}"
        try:
            rel = full.relative_to(root).as_posix()
        except Exception:
            return "ERROR: invalid target"
        cmd, env = sandbox.build_command(
            self._sandbox_argv([sys.executable, "-m", "pytest", "-q", rel]),
            self.project_root,
        )
        try:
            proc = subprocess.Popen(
                cmd, cwd=str(root),
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding="utf-8", errors="replace",
                env=env, start_new_session=True, preexec_fn=self._preexec(90),
            )
            stdout, stderr = proc.communicate()
            out = (stdout or "") + (("\n" + stderr) if stderr else "")
            out = out.strip()
            if len(out) > 6000:
                out = out[:6000] + "\n...[truncated]"
            status = "PASS" if proc.returncode == 0 else "FAIL"
            return f"TEST TARGET {rel}: {status} (exit {proc.returncode})\n{out or '(no output)'}"
        except Exception as e:
            return f"ERROR run_tests: {e}"

    def run_test_suite(self) -> str:
        """Esegue i test del PROGETTO del worker e restituisce un report.

        Il worker lavora su project_root (es. project/): la suite da
        eseguire è quella DEL PROGETTO, non quella del repo host (mai
        visibile dentro il sandbox). Ordine:
          1. <project_root>/tests/run_tests.py (runner JSON) se esiste
          2. altrimenti `python -m pytest -q` su <project_root>/tests
          3. altrimenti errore istruttivo
        """
        try:
            root = Path(self.project_root)
            runner_path = root / "tests" / "run_tests.py"

            if runner_path.exists():
                # 1. Runner JSON del progetto (output strutturato)
                cmd, env = sandbox.build_command(
                    self._sandbox_argv(
                        [sys.executable, str(runner_path), "--json"]),
                    self.project_root,
                )

                proc = subprocess.Popen(
                    cmd,
                    cwd=str(self.project_root),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    env=env,
                    start_new_session=True,
                    preexec_fn=self._preexec(60),
                )
                stdout, stderr = proc.communicate()

                if proc.returncode != 0 and not stdout:
                    return f"ERROR executing tests: {stderr}"

                # Parsing del report JSON
                raw = stdout.strip()
                start, end = raw.find("{"), raw.rfind("}")
                if start < 0 or end <= start:
                    return f"ERROR: invalid test report\n{stdout[:500]}"

                data = json.loads(raw[start:end+1])
                summary = data.get("summary", {})

                report = (
                    f"TEST REPORT: {summary.get('passed', 0)}/{summary.get('total', 0)} PASS\n"
                    f"FAIL: {summary.get('failed', 0)} | ERR: {summary.get('errors', 0)}\n"
                    "---"
                )

                # Aggiungi solo i test falliti per non saturare il contesto
                for t in data.get("tests", []):
                    if t["status"] in ("FAIL", "ERROR"):
                        report += f"\n[{t['status']}] {t['name']}: {t['detail']}"

                return report if len(report) > 15 else report + "\nAll tests passed!"

            # 2. Fallback: pytest diretto sulla suite del progetto
            tests_dir = root / "tests"
            if tests_dir.is_dir():
                out = self._run(
                    [sys.executable, "-m", "pytest", "-q",
                     str(tests_dir.relative_to(root))],
                    timeout=180, cwd=root,
                )
                # Sintesi per non saturare il contesto del worker
                lines = [ln for ln in out.splitlines() if ln.strip()]
                tail = "\n".join(lines[-12:])
                return f"PYTEST REPORT:\n{tail}"

            # 3. Nessuna suite nel progetto
            if not getattr(self, "test_generation_enabled", True):
                return (
                    "INFO: no tests/ directory in project "
                    f"({root.name}); test generation is disabled for this "
                    "task. Do not create test files. If the requested change "
                    "is complete, declare done."
                )
            return (
                "ERROR: no tests/ directory in project "
                f"({root.name}). Create tests/ before requesting "
                "the test suite run."
            )
        except Exception as e:
            return f"ERROR running test suite: {e}"

    # ----- 18. lint_code -----
    def lint_code(self, path: str) -> str:
        """Controlli statici su un file: py_compile + Bandit + Mypy.

        Bandit e Mypy girano SEMPRE nel sandbox (via `_run`). Se non sono
        installati vengono segnalati con un errore istruttivo, il gate
        sintattico resta comunque bloccante.
        """
        try:
            full = safe_project_path(path, self.project_root)
            if not full.exists():
                return f"ERROR: file not found: {path}"

            # 1. Sintassi (bloccante)
            import py_compile
            try:
                py_compile.compile(str(full), doraise=True)
            except SyntaxError as e:
                return f"SYNTAX ERROR in {path}:\n{str(e)}"

            report = [f"SYNTAX OK: {path}"]

            # 2. Bandit (analisi sicurezza statica)
            try:
                rel = str(full.relative_to(self.project_root))
                r = self._run(
                    [sys.executable, "-m", "bandit", "-q", "-f", "text", rel],
                    timeout=120, cwd=self.project_root,
                )
                if "No module named bandit" in r:
                    report.append(
                        "BANDIT: skipped (not installed). "
                        "Partial static gate: py_compile only."
                    )
                elif "No issues identified." in r or "Total issues: 0" in r:
                    report.append("BANDIT OK: no security issues.")
                else:
                    snippet = r.strip()[:800]
                    report.append(f"BANDIT ISSUES:\n{snippet}")
            except Exception as e:
                report.append(f"BANDIT: execution error: {e}")

            # 3. Mypy (tipi statici, best-effort)
            try:
                rel = str(full.relative_to(self.project_root))
                r = self._run(
                    [sys.executable, "-m", "mypy", "--no-error-summary", rel],
                    timeout=120, cwd=self.project_root,
                )
                if "No module named mypy" in r:
                    report.append(
                        "MYPY: skipped (not installed). "
                        "Type check not run."
                    )
                elif "Success: no issues found" in r or r.strip().endswith("exit_code=0"):
                    report.append("MYPY OK: no type errors.")
                else:
                    snippet = r.strip()[:800]
                    report.append(f"MYPY ISSUES:\n{snippet}")
            except Exception as e:
                report.append(f"MYPY: execution error: {e}")

            return "\n".join(report)
        except Exception as e:
            return f"ERROR linting {path}: {e}"

    # ----- 13.5. diary_llm (diario di bordo LLM) -----
    def diary_llm(self, task_id: str, content: str) -> str:
        """Diario di bordo LLM (Cycle 53): scrive l'apprendimento di un task.

        L'LLM usa questo tool al termine di un task per lasciare tutto il
        necessario per risolvere/ottimizzare (problem, context, attempts,
        failures, learnings, optimization). Persistenza: state/diary/<task>.md.
        """
        try:
            if not isinstance(content, str) or len(content) > self.max_output:
                return (f"ERROR: diary entry too long ({len(content) if isinstance(content, str) else 0} chars)."
                        f" Max {self.max_output}.")
            task_id_safe = "".join(
                c for c in str(task_id) if c.isalnum() or c in "-_"
            )[:64] or "task"
            diary_dir = Path(self.cfg["paths"]["state_dir"]).resolve() / "diary"
            diary_dir.mkdir(parents=True, exist_ok=True)
            p = diary_dir / f"{task_id_safe}.md"
            p.write_text(
                f"# LLM diary — task {task_id_safe}\n\n{content}\n",
                encoding="utf-8",
            )
            self.log.info(f"diary_llm: task {task_id_safe} saved to {p}")
            return f"OK: diary saved to {p}"
        except Exception as e:
            return f"ERROR: diary_llm failed: {e}"

    # ----- 14. patch_code -----

    def show_symbol(self, path: str, name: str) -> str:
        """Mostra il blocco di una funzione/classe (best-effort, python)."""
        try:
            full = safe_project_path(path, self.project_root)
        except SecurityError as exc:
            return f"ERROR: {exc}"
        if not full.exists() or full.is_dir():
            return f"ERROR: file not found: {path}"
        try:
            lines = full.read_text(encoding="utf-8", errors="replace").splitlines()
        except Exception as e:
            return f"ERROR: {e}"
        name = str(name).strip()
        if not name:
            return "ERROR: name is required"
        start = None
        indent = 0
        for i, line in enumerate(lines):
            m = re.match(r'^(\s*)(def|class)\s+' + re.escape(name) + r'\b', line)
            if m:
                start = i
                indent = len(m.group(1))
                break
        if start is None:
            return f"ERROR: symbol not found: {name}"
        end = len(lines)
        for j in range(start + 1, len(lines)):
            line = lines[j]
            if not line.strip():
                continue
            cur = len(line) - len(line.lstrip(' '))
            if cur <= indent and re.match(r'^\s*(def|class)\s+\w+', line):
                end = j
                break
        block = "\n".join(lines[start:end]).rstrip()
        return block[:8000]

    def add_docstring(self, path: str, function_name: str, docstring: str) -> str:
        """Inserisce una docstring in una funzione Python (deterministico)."""
        try:
            full = safe_project_path(path, self.project_root)
        except SecurityError as exc:
            return f"ERROR: {exc}"
        if not full.exists() or full.is_dir():
            return f"ERROR: file not found: {path}"
        try:
            text = full.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            return f"ERROR: {e}"
        lines = text.splitlines()
        fn = str(function_name).strip()
        doc = str(docstring).strip().strip(chr(34) + chr(39))
        if not fn:
            return "ERROR: function_name is required"
        # Rifiuta "docstring" che sono in realta' codice (il 3B passa
        # l'intera funzione): verrebbe inserita una docstring con dentro
        # def/return, file corrotto ma sintatticamente valido (minimal-02).
        _code_like = any(
            re.match(r"^\s*(?:def|class|return|import|from|@)\b", ln)
            for ln in doc.splitlines()
        ) or (chr(34) * 3 in doc) or (chr(39) * 3 in doc)
        if not doc or _code_like:
            return (
                "ERROR: docstring must be a plain-text description "
                f"(e.g. add_docstring(path, '{fn}', 'Describe {fn}.')), "
                "not code or another function definition.")
        idx = None
        def_indent = ""
        for i, line in enumerate(lines):
            m = re.match(r'^(\s*)def\s+' + re.escape(fn) + r'\b', line)
            if m:
                idx = i
                def_indent = m.group(1)
                break
        if idx is None:
            return f"ERROR: function not found: {fn}"
        j = idx + 1
        while j < len(lines) and lines[j].strip() == "":
            j += 1
        if j < len(lines):
            s = lines[j].lstrip()
            if s.startswith(chr(34)*3) or s.startswith(chr(39)*3):
                return "OK: docstring already present"
        body_indent = def_indent + "    "
        doc_line = body_indent + chr(34)*3 + doc + chr(34)*3
        new_lines = lines[:idx+1] + [doc_line] + lines[idx+1:]
        new_text = "\n".join(new_lines) + ("\n" if text.endswith("\n") else "")
        try:
            full.write_text(new_text, encoding="utf-8")
        except Exception as e:
            return f"ERROR: {e}"
        extra = self._track_python(path)
        msg = f"OK: docstring added to {fn} in {path}"
        if extra:
            msg += "\n" + extra
        return msg

    def verify_file_contains(self, path: str, marker: str):
        """Verifica se un file contiene marker. Ritorna True/False."""
        try:
            full = safe_project_path(path, self.project_root)
        except SecurityError as exc:
            return f"ERROR: {exc}"
        if not full.exists() or full.is_dir():
            return False
        try:
            text = full.read_text(encoding="utf-8", errors="replace")
        except Exception:
            return False
        return str(marker) in text

    def patch_code(self, path: str, old_text: str, new_text: str) -> str:
        """Modifica una porzione specifica di un file (alias atomico di edit_file)."""
        result = self.edit_file(path, old_text, new_text, replace_all=False)
        if result.startswith("OK: edited "):
            return result.replace("OK: edited ", "OK: patch applicata a ", 1)
        return result


    # ----- diagnose_file (diagnostica rapida post-edit) -----
    def diagnose_file(self, path: str) -> str:
        """Diagnostica rapida: py_compile per .py + ruff se disponibile (best-effort)."""
        import py_compile
        try:
            full = safe_project_path(path, self.project_root)
        except SecurityError as exc:
            return f"ERROR: {exc}"
        if not full.exists() or not full.is_file():
            return f"ERROR: file not found: {path}"
        rel = full.relative_to(self.project_root).as_posix()
        lines = [f"DIAG {rel}"]
        if full.suffix == ".py":
            try:
                py_compile.compile(str(full), doraise=True)
                lines.append("PY_COMPILE OK")
            except py_compile.PyCompileError as e:
                return f"ERROR: PY_COMPILE FAILED for {rel}: {e.msg}"
            # ruff opzionale
            try:
                r = self._run(["ruff", "check", "--quiet", rel], timeout=30, cwd=self.project_root)
                if "not found" in r.lower() or "no such file" in r.lower():
                    lines.append("RUFF SKIP (not installed)")
                elif r.strip() == "" or r.startswith("OK"):
                    lines.append("RUFF OK")
                else:
                    lines.append("RUFF:\n" + r.strip()[:1200])
            except Exception as e:
                lines.append(f"RUFF SKIP ({e})")
            # pyright opzionale (LSP-like static typing)
            try:
                r = self._run(["pyright", rel], timeout=45, cwd=self.project_root)
                low = r.lower()
                if "not found" in low or "no such file" in low:
                    lines.append("PYRIGHT SKIP (not installed)")
                elif "0 errors" in low:
                    lines.append("PYRIGHT OK")
                else:
                    # estrai righe utili
                    keep = []
                    for ln in r.splitlines():
                        if "error:" in ln.lower() or "warning:" in ln.lower():
                            keep.append(ln.strip())
                        if len(keep) >= 12:
                            break
                    lines.append("PYRIGHT:\n" + ("\n".join(keep)[:1200] if keep else r.strip()[:1200]))
            except Exception as e:
                lines.append(f"PYRIGHT SKIP ({e})")
        else:
            lines.append("No python diagnostics (non-.py)")
        if lines and lines[-1].startswith("ERROR:"):
            pass
        if full.suffix == ".py":
            lines.append("ACTION: if errors remain, run run_tests(target='tests') or a specific test file.")
        return "\n".join(lines)

    # ----- web_fetch (opzionale, sicuro, sola lettura) -----
