# -*- coding: utf-8 -*-
"""Mixin ToolSet: read/write/edit/patch file operations (project/)."""

from __future__ import annotations

import os
from pathlib import Path

from CORE import advanced_edit
from CORE.ast_scanner import detect_artifacts, scanner as ast_scanner
from CORE.tool_support import (
    PROTECTED_FILES,
    PROTECTED_PATH_PREFIXES,
    _PLACEHOLDER_CONTENT,
    _PLACEHOLDER_PHRASES,
    _as_bool,
    _looks_like_placeholder_content,
    _tmp_name,
)
from SAFETY.security import SecurityError, log_security_event, safe_project_path


class ToolReadWriteMixin:
    def read_file(self, path: str) -> str:
        """Legge un file dal progetto. Rifiuta path fuori/sensibili e file grandi."""
        try:
            full = safe_project_path(path, self.project_root)
        except SecurityError as exc:
            self._audit("blocked_path", f'op=read path="{self._q(path)}" reason="{exc}"',
                        "WARNING")
            return f"ERROR: {exc}. You can only read files inside project/."

        if not full.exists():
            return f"ERROR: file not found: {path}"
        if full.is_dir():
            return f"ERROR: '{path}' is a directory. Use run_bash('ls {path}')."
        size = full.stat().st_size
        if size > self.cfg["routing"]["max_file_size_readable"]:
            return f"ERROR: file too large ({size} bytes). Read it in chunks with read_file_slice."
        try:
            return full.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            return f"ERROR reading {path}: {e}"

    # ----- 1b. read_document (testo/PDF/markdown -> estrazione + summary) -----
    def read_document(self, path: str) -> str:
        """Legge un documento di testo dal progetto.

        Supporta: .txt, .md, .py, .json, .csv, .log (testo diretto) e
        .pdf (via pdftotext se installato). Per i PDF restituisce il testo
        estratto (troncato a max_file_size_readable).
        """
        try:
            full = safe_project_path(path, self.project_root)
        except SecurityError as exc:
            self._audit("blocked_path",
                        'op=read_document path="%s" reason="%s"' % (self._q(path), exc),
                        "WARNING")
            return "ERROR: %s. You can only read files inside project/." % exc

        if not full.exists():
            return "ERROR: file not found: %s" % path
        if full.is_dir():
            return "ERROR: '%s' is a directory." % path

        suffix = full.suffix.lower()
        text_exts = {".txt", ".md", ".markdown", ".py", ".json", ".csv",
                     ".log", ".rst", ".yaml", ".yml", ".toml", ".ini",
                     ".cfg", ".html", ".xml"}
        try:
            if suffix == ".pdf":
                text, err = self._read_pdf_text(full)
                if err:
                    return err
            elif suffix in text_exts:
                text = full.read_text(encoding="utf-8", errors="replace")
            else:
                return ("ERROR: unsupported format '%s'. "
                        "Supported: %s, .pdf" % (suffix, ", ".join(sorted(text_exts))))
        except Exception as e:
            return "ERROR reading document %s: %s" % (path, e)

        size = len(text)
        if size > self.cfg["routing"]["max_file_size_readable"]:
            text = text[:self.cfg["routing"]["max_file_size_readable"]]
            text += "\n\n[... truncated to %d bytes]" % self.cfg["routing"]["max_file_size_readable"]
        return text

    def _read_pdf_text(self, full: Path) -> tuple[str, str | None]:
        """Estrae testo PDF con pdftotext DENTRO il sandbox (fail-closed).

        SECURITY: il contenuto del PDF non è fidato (può essere scritto o
        scaricato da un worker): poppler non deve girare con i privilegi
        dell'utente sull'host. Se bwrap non è disponibile l'estrazione
        fallisce, senza fallback sull'host.
        """
        import shutil, subprocess
        if not shutil.which("pdftotext"):
            return "", ("ERROR: pdftotext not installed. "
                        "Install poppler-utils (apt install poppler-utils).")
        try:
            from CORE import sandbox as _sandbox
            root = Path(getattr(self, "project_root", ".")).resolve()
            rel = Path(full).resolve().relative_to(root)
            cmd, _env = _sandbox.build_command(
                ["pdftotext", "-layout", rel.as_posix(), "-"], root)
            proc = subprocess.run(
                cmd, capture_output=True, text=True, timeout=60)
        except _sandbox.SandboxError as exc:
            return "", "ERROR pdftotext sandbox (fail closed): %s" % exc
        except ValueError as exc:
            # path fuori project_root: nessuna esecuzione
            return "", "ERROR pdftotext: path fuori dal progetto: %s" % exc
        except subprocess.TimeoutExpired:
            return "", "ERROR pdftotext: timeout (60s)"
        except Exception as e:
            return "", "ERROR pdftotext: %s" % e
        if proc.returncode != 0:
            return "", "ERROR pdftotext: %s" % proc.stderr[:300]
        return proc.stdout, None

    # ----- 1c. list_refs — elenco dei cheat sheet in GUI/refs/ -----
    def list_refs(self) -> str:
        """Elenca i file di riferimento (cheat sheet) disponibili in
        GUI/refs/. Il worker puo' leggerli con read_file/read_document
        per ridurre le allucinazioni su API comuni."""
        try:
            refs_dir = safe_project_path("GUI/refs", self.project_root)
        except SecurityError as exc:
            return "ERROR: %s" % exc
        if not refs_dir.exists() or not refs_dir.is_dir():
            return "No refs available (GUI/refs/ folder missing)."
        files = sorted(p.name for p in refs_dir.iterdir()
                       if p.is_file() and p.suffix in (".md", ".txt", ".py"))
        if not files:
            return "No refs available."
        return "AVAILABLE REFS (read with read_file):\n" + "\n".join(
            "  - GUI/refs/%s" % f for f in files)

    # ----- api_lookup: introspezione runtime di un pacchetto installato -----

    @staticmethod
    def _resolve_api_symbol(mod, module: str, sym: str, blocked):
        # Supporta "module.sub" o "Class.method"
        obj = mod
        for part in sym.split("."):
            if not hasattr(obj, part):
                return None, blocked(
                    f"symbol '{sym}' not found in '{module}'. "
                    f"Use api_lookup('{module}') to list symbols.")
            obj = getattr(obj, part)
        return obj, None
    def api_lookup(self, module: str, symbol: str = "",
                   strict: bool = False) -> str:
        """Introspezione runtime di un pacchetto installato (anti-allucinazione).

        Restituisce la firma + docstring di `symbol` in `module`, oppure
        l'elenco dei simbodo pubblici se `symbol` è vuoto. Funziona per
        qualsiasi pacchetto installato, incluse API nuove. Con `strict=True`
        import falliti, simboli assenti e firme non introspettabili di
        callabili bloccano la generazione; le costanti reali sono verificate
        come valori via getattr (nessun simbolo inventato passa).
        """
        strict = _as_bool(strict)

        def blocked(msg: str) -> str:
            if strict:
                return (f"ERROR: {msg} — API NOT VERIFIED (strict): "
                        "generation blocked.")
            return f"ERROR: {msg}"

        if not isinstance(module, str) or not module.strip():
            return blocked("module required (e.g. 'json', 'pathlib').")
        mod_name = module.strip()
        import re as _re
        if not _re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*", mod_name):
            return blocked(f"invalid module name: {mod_name!r}")
        sym = str(symbol or "").strip()
        if sym and not _re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*", sym):
            return blocked(f"invalid symbol name: {sym!r}")

        # SEC-004: introspezione in subprocess isolato (no import nel processo orchestratore).
        import subprocess, sys, json
        code = r"""
import importlib, inspect, json, sys
module, symbol, strict = sys.argv[1], sys.argv[2], sys.argv[3] == '1'
def sig_line(obj, name, strict):
    if isinstance(obj, type):
        try:
            s = str(inspect.signature(obj))
        except (TypeError, ValueError):
            return f"  signature: class {name}(...)" if not strict else (_ for _ in ()).throw(ValueError(f"signature not introspectable for class: {name}"))
        return f"  signature: class {name}{s}"
    if not callable(obj):
        t = type(obj).__name__
        try:
            r = repr(obj)
            if len(r) > 120: r = r[:117] + '...'
        except Exception:
            r = '<unrepresentable>'
        return f"  type: {t} (value: {r})"
    try:
        s = str(inspect.signature(obj))
        return f"  signature: {name}{s}"
    except (TypeError, ValueError):
        if strict:
            raise ValueError(f"signature not introspectable for: {name}")
        return "  signature: (unavailable)"
try:
    mod = importlib.import_module(module)
except Exception as e:
    print(json.dumps({"err": f"cannot import '{module}': {e}"})); raise SystemExit(0)
if not symbol:
    if strict:
        print(json.dumps({"err": "a public listing does not verify a signature: specify a symbol."})); raise SystemExit(0)
    names = [n for n in dir(mod) if not n.startswith('_')]
    print(json.dumps({"names": names[:120], "total": len(names), "module": module})); raise SystemExit(0)
obj = mod
missing = None
for part in symbol.split('.'):
    if not hasattr(obj, part):
        missing = part; obj = None; break
    obj = getattr(obj, part)
if obj is None:
    pub = [n for n in dir(mod) if not n.startswith('_')]
    sug = [n for n in pub if n.lower() == missing.lower() or missing.lower() in n.lower() or n.lower() in missing.lower()][:5]
    hint = f" Did you mean: {', '.join(sug)}?" if sug else ''
    print(json.dumps({"err": f"symbol '{symbol}' not found in '{module}'.{hint}"})); raise SystemExit(0)
try:
    line = sig_line(obj, symbol, strict)
except ValueError as e:
    print(json.dumps({"err": str(e)})); raise SystemExit(0)
doc = inspect.getdoc(obj) or ''
doc = doc.splitlines()[0][:200] if doc else ''
print(json.dumps({"module": module, "symbol": symbol, "line": line, "doc": doc, "strict": strict}))
"""
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-c", code, mod_name, sym, "1" if strict else "0"],
                capture_output=True, text=True, timeout=10,
                env={"PATH": os.environ.get("PATH", ""), "PYTHONIOENCODING": "utf-8"},
            )
        except Exception as e:
            return blocked(f"api_lookup failed: {e}")
        raw = (proc.stdout or "").strip()
        if not raw:
            err = (proc.stderr or "").strip()[-200:]
            return blocked(f"api_lookup failed: {err or 'no output'}")
        try:
            data = json.loads(raw.splitlines()[-1])
        except Exception:
            return blocked("api_lookup failed: invalid output")
        if data.get("err"):
            return blocked(str(data["err"]))
        if "names" in data:
            names = data.get("names") or []
            total = data.get("total") or len(names)
            return ("PUBLIC SYMBOLS of %s (%d):\n" % (mod_name, total) +
                    ", ".join(names[:80]) +
                    ("\n... (truncated)" if total > 80 else ""))
        lines = [f"{mod_name}.{sym}", str(data.get("line") or "")]
        doc = str(data.get("doc") or "").strip()
        if doc:
            lines.append("  doc: " + doc)
        if strict:
            lines.append(f"  status: VERIFIED via inspect on {mod_name}")
        return "\n".join(lines)



    def _resolve_write_target(self, path: str, content: str):
        if len(content) > self.max_write_bytes:
            return None, (f"ERROR: content too large ({len(content)} bytes, "
                          f"max {self.max_write_bytes}). Write smaller files.")
        try:
            full = safe_project_path(path, self.project_root, for_write=True)
        except SecurityError as exc:
            self._audit("blocked_path", f'op=write path="{self._q(path)}" reason="{exc}"',
                        "WARNING")
            return None, (f"ERROR: {exc}. Write only inside project/ "
                          f"(e.g. 'project/main.py').")
        return full, None
    def _artifact_write_error(self, path: str, content: str) -> str | None:
        # Gate anti-corruzione (todo 9c/M1): artefatti di escape su QUALSIASI
        # file di testo (il bug più costoso del progetto colpiva anche .py/.md).
        if detect_artifacts(content):
            self._audit("blocked_escape_artifact",
                        f'path="{self._q(path)}"', "CRITICAL")
            return ("ERROR: write_file rejected: the content contains escape "
                "artifacts (e.g. \\\" at line start). Do NOT use patch_code "
                "to fix it: rewrite the whole clean file with write_file.")
        return None






    def _prewrite_fs_error(self, path: str, full) -> str | None:
        # M7: quota disco — non permettere scritture con project/ già saturo.
        guard = self._disk_guard()
        if guard:
            return guard
        if full.exists() and full.is_dir():
            return f"ERROR: '{path}' is a directory."
        return None
    def _existing_placeholder_write_error(self, path: str, full, content: str) -> str | None:
        # Guardia anti-placeholder: se il file esiste e il "contenuto" è
        # solo il nome di un tool o un segnaposto, non sovrascrivere.
        _existing = ""
        if full.exists():
            try:
                _existing = full.read_text(encoding="utf-8", errors="replace")[:2000]
            except OSError:
                _existing = ""
        if full.exists() and _looks_like_placeholder_content(content, _existing):
            self._audit("blocked_placeholder_content",
                        f'path="{self._q(path)}"', "CRITICAL")
            return ("ERROR: write_file blocked: the content looks like a "
                    "placeholder, not code. Read the file with read_file and "
                    "write the complete content, or use patch_code / "
                    "add_docstring for a targeted change.")
        return None
    def _suspicious_shrink_error(self, path: str, full, content: str) -> str | None:
        # 🆕 Cycle 79: guardia anti-shrink sospetto. Se un file esistente
        # e' grande (>500 byte) e il nuovo contenuto e' <20% delle
        # dimensioni originali, blocca: e' il pattern esatto del danno
        # (requirements.txt 203 righe -> 9 byte, main.py 53 righe -> 1).
        try:
            if full.exists():
                old_size = full.stat().st_size
                if (old_size >= 500
                        and len(content) < max(50, old_size // 5)):
                    self._audit("blocked_suspicious_shrink",
                                f'path="{self._q(path)}" old={old_size} '
                                f'new={len(content)}', "CRITICAL")
                    return ("ERROR: write_file blocked: suspicious shrink "
                            "(%d bytes -> %d bytes, <20%% of the original). "
                            "If you really mean to reduce the file, use "
                            "patch_code or edit it manually." % (old_size, len(content)))
        except OSError:
            pass
        return None
    def _protected_file_write_error(self, path: str, full, _allow_protected_edit: bool) -> str | None:
        # 🆕 Cycle 79: file di infrastruttura critica — mai sovrascrivibili
        # con write_file (il danno a requirements.txt: 203 righe -> 9 byte).
        # patch_code resta permesso (edit mirati). delete_file/move_file
        # hanno la stessa guardia.
        if (not _allow_protected_edit
                and os.path.basename(path).lower() in PROTECTED_FILES
                and full.exists()):
            self._audit("blocked_protected_write",
                        f'path="{self._q(path)}"', "CRITICAL")
            return ("ERROR: write_file blocked: '%s' is a critical "
                    "infrastructure file (protected). Use edit_file/patch_code for "
                    "targeted changes, or edit the file manually." % path)
        return None
    def _stub_overwrite_error(self, path: str, content: str) -> str | None:
        # Anti-regressione (S6/B): blocca overwrite distruttivo di file .py.
        # Se il file esistente ha almeno una def/class con corpo reale e il nuovo
        # contenuto NON ha nessuna def/class con corpo reale (import/stub/pass),
        # rifiuta. Permette stub iniziale -> implementazione reale e reale -> reale.
        if not (str(path).endswith('.py') and str(content).strip().lower() not in _PLACEHOLDER_CONTENT):
            return None
        try:
            import ast as _ast

            def _real_defs(tree):
                out = []
                for n in tree.body:
                    if isinstance(n, _ast.ClassDef):
                        out.append(n.name); continue
                    if not isinstance(n, (_ast.FunctionDef, _ast.AsyncFunctionDef)):
                        continue
                    body = list(n.body)
                    if (body and isinstance(body[0], _ast.Expr) and isinstance(getattr(body[0], 'value', None), _ast.Constant) and isinstance(body[0].value.value, str)):
                        body = body[1:]
                    trivial = (len(body) == 0) or all(
                        isinstance(b, _ast.Pass) or
                        (isinstance(b, _ast.Expr) and isinstance(getattr(b, 'value', None), _ast.Constant) and b.value.value is Ellipsis)
                        for b in body
                    )
                    if not trivial:
                        out.append(n.name)
                return out

            try:
                new_tree = _ast.parse(content)
                new_real = _real_defs(new_tree)
            except Exception:
                return None  # syntax invalid: handled elsewhere

            if len(new_real) != 0:
                return None
            has_code_intent = any(isinstance(n, (_ast.Import, _ast.ImportFrom, _ast.FunctionDef, _ast.AsyncFunctionDef, _ast.ClassDef)) for n in new_tree.body)
            if not has_code_intent:
                return None
            full_for_check = safe_project_path(path, self.project_root, for_write=False)
            if not full_for_check.exists():
                return None
            try:
                old_real = _real_defs(_ast.parse(full_for_check.read_text(encoding='utf-8', errors='ignore')))
            except Exception:
                old_real = []
            if old_real:
                self._audit("blocked_stub_overwrite",
                            f'path="{self._q(path)}"', "CRITICAL")
                return (
                    "ERROR: write_file blocked: target file already contains real code; "
                    "write_file cannot erase it with only imports/stub. "
                    "Use patch_code for a targeted change, or write the complete file with the implementation. "
                    "If the task is complete, answer done=true."
                )
        except Exception:
            return None
        return None
    def _protected_ref_write_error(self, path: str) -> str | None:
        # 🆕 Cycle 80: cartelle di riferimento curate — mai sovrascrivibili.
        norm = path.replace("\\", "/").lower().lstrip("./")
        if any(norm.startswith(p) for p in PROTECTED_PATH_PREFIXES):
            self._audit("blocked_protected_ref",
                        f'path="{self._q(path)}"', "CRITICAL")
            return ("ERROR: write_file blocked: '%s' is inside a curated "
                    "reference folder (GUI/refs, SKILLS, .opencode/skill). "
                    "Refs are read-only." % path)
        return None
    def _ast_write_error(self, path: str, content: str) -> str | None:
        # DETERMINISTIC SECURITY CHECK (AST)
        # Prima di scrivere, analizziamo se il contenuto è codice Python
        # e se contiene chiamate vietate.
        if path.endswith(".py"):
            safe, reason = ast_scanner.scan(content)
            if not safe:
                self._audit("blocked_ast", f'path="{self._q(path)}" reason="{self._q(reason)}"',
                            "CRITICAL")
                return f"ERROR: Security Violation. The code contains forbidden elements: {reason}."
        return None

    def _placeholder_write_error(self, path: str, content: str) -> str | None:
        # Placeholder noti ("delete", "docstring_added", "code..."): rifiuta
        # prima dell'AST, perché "code..." non è nemmeno sintassi Python.
        if (str(content).strip().lower() in _PLACEHOLDER_CONTENT):
            self._audit("blocked_placeholder_content",
                        f'path="{self._q(path)}"', "CRITICAL")
            return ("ERROR: write_file blocked: the content looks like a "
                    "placeholder, not code. Read the file with read_file and "
                    "write the complete content, or use patch_code / "
                    "add_docstring for a targeted change.")

        # Frasi segnaposto copiate da template/prompt dentro file .py lunghi.
        # Non sono codice: se passano, il marker GUI risulta presente senza
        # che l'app funzioni (successo falso nell'eval).
        if str(path).endswith(".py"):
            _low = str(content).lower()
            _phrase = next((p for p in _PLACEHOLDER_PHRASES
                            if p in _low), "")
            if _phrase:
                self._audit("blocked_placeholder_phrase",
                            f'path="{self._q(path)}" phrase="{self._q(_phrase)}"',
                            "CRITICAL")
                return ("ERROR: write_file blocked: the content contains the "
                        f"placeholder phrase '{_phrase}', not real code. "
                        "Write the complete .py file (no template to "
                        "fill in) or use patch_code / add_docstring.")
        return None

    # ----- 2. write_file (transazionale: tmp nella stessa dir, poi rename) -----
    def write_file(self, path: str, content: str, _allow_protected_edit: bool = False) -> str:
        """Scrive in modo atomico dentro project/. Rifiuta path non sicuri.
        Inoltre, l'AST Scanner blocca l'esecuzione di codice pericoloso.
        """
        if not isinstance(content, str):
            content = str(content)
        gate = self._approval_gate("write_file", [path, content])
        if gate:
            return gate

        ph_err = self._placeholder_write_error(path, content)
        if ph_err:
            return ph_err


        ast_err = self._ast_write_error(path, content)
        if ast_err:
            return ast_err


        art_err = self._artifact_write_error(path, content)
        if art_err:
            return art_err

        full, size_err = self._resolve_write_target(path, content)
        if size_err:
            return size_err

        ref_err = self._protected_ref_write_error(path)
        if ref_err:
            return ref_err

        stub_err = self._stub_overwrite_error(path, content)
        if stub_err:
            return stub_err

        prot_err = self._protected_file_write_error(path, full, _allow_protected_edit)
        if prot_err:
            return prot_err

        shrink_err = self._suspicious_shrink_error(path, full, content)
        if shrink_err:
            return shrink_err

        ph2_err = self._existing_placeholder_write_error(path, full, content)
        if ph2_err:
            return ph2_err

        pre_err = self._prewrite_fs_error(path, full)
        if pre_err:
            return pre_err

        return self._atomic_write_verified(path, full, content)


    def _atomic_write_verified(self, path: str, full, content: str) -> str:
        # Robustezza #2: snapshot pre-write (solo se il file esiste).
        self.snapshot_before_write(path)
        original_content = None
        tmp = None
        try:
            full.parent.mkdir(parents=True, exist_ok=True)
            # SEC-005: no follow symlink on target
            if full.exists() and full.is_symlink():
                return f"ERROR: refusing to write symlink target: {path}"
            # Conserva il contenuto originale SE il file esiste gia'.
            if full.exists():
                original_content = full.read_text(encoding="utf-8")
            tmp = full.parent / _tmp_name(full.name)
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
            nofollow = getattr(os, "O_NOFOLLOW", 0)
            fd = os.open(str(tmp), flags | nofollow, 0o600)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    fh.write(content)
            except Exception:
                try:
                    os.close(fd)
                except Exception:
                    pass
                raise
            os.replace(tmp, full)
            # 🆕 Cycle 56: runtime verification smoke test sul file scritto.
            # Su fallimento: rollback (ripristino contenuto originale) + feedback.
            verify_msg = self.runtime.verify_task_files([str(full)])
            if verify_msg.startswith("ERROR"):
                try:
                    full.unlink(missing_ok=True)
                except Exception:
                    pass
                # Rollback: ripristina il contenuto originale
                if original_content is not None:
                    try:
                        full.parent.mkdir(parents=True, exist_ok=True)
                        with open(str(full), "w", encoding="utf-8") as fh:
                            fh.write(original_content)
                    except Exception:
                        pass
                self._audit("runtime_verify_failed",
                            f'path="{self._q(path)}" err="{self._q(verify_msg)}"',
                            "HIGH")
                log_security_event(
                    "runtime_verify_failed",
                    f'path="{self._q(path)}" err="{self._q(verify_msg)}"',
                    "HIGH", worker=self.worker,
                )
                self.log.warning(f"write_file runtime verify FAILED: {verify_msg}")
                # Ripristina l'errore originale (se rollback riuscito, restituisci OK con
                # messaggio di rollback; se rollback fallito, restituisci ERROR)
                if original_content is not None:
                    return f"ERROR: runtime verify failed, rollback executed for {path}"
                return verify_msg
            self.log.debug(f"wrote {len(content)} bytes -> {path}")
            extra = self._track_python(path)
            msg = f"OK: wrote {len(content)} bytes to {path}"
            return f"{msg}\n{extra}" if extra else msg
        except Exception as e:
            try:
                if tmp is not None:
                    tmp.unlink(missing_ok=True)
            except Exception:
                pass
            # In caso di errore prima di os.replace(), il file originale non e'
            # stato toccato (atomicita' di os.replace). Restituisci errore.
            return f"ERROR writing {path}: {e}"

    def _prepare_edit_replacement(self, path: str, old_string: str, new_string: str,
                                  replace_all: bool = False):
        if not isinstance(old_string, str) or not isinstance(new_string, str):
            return None, None, "ERROR: old_string and new_string must be strings"
        if old_string == new_string:
            return None, None, "ERROR: old_string and new_string must differ"
        if old_string == "":
            return None, None, "ERROR: old_string must not be empty"

        try:
            full = safe_project_path(path, self.project_root, for_write=False)
        except SecurityError as exc:
            self._audit("blocked_path", f'op=edit path="{self._q(path)}" reason="{exc}"',
                        "WARNING")
            return None, None, f"ERROR: {exc}. Edit only inside project/."

        if not full.exists() or not full.is_file():
            return None, None, f"ERROR: file not found: {path}"
        max_read = int(self.cfg.get("routing", {}).get("max_file_size_readable", 200000))
        if full.stat().st_size > max_read:
            return None, None, (f"ERROR: file too large to edit ({full.stat().st_size} bytes, "
                    f"max {max_read})")

        try:
            content = full.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            return None, None, f"ERROR reading {path}: {e}"

        count = content.count(old_string)
        if count == 0:
            preview = old_string[:120].replace("\n", "\\n")
            return None, None, (f"ERROR: old_string not found in {path}. "
                    f"Read the file and copy the exact text to replace (preview: {preview!r}).")

        if count > 1 and not replace_all:
            return None, None, (f"ERROR: old_string matches {count} times in {path}; "
                    "provide more context or set replace_all=true.")

        if replace_all:
            updated = content.replace(old_string, new_string)
        else:
            updated = content.replace(old_string, new_string, 1)
        return content, updated, None

    def _load_edit_multi_originals(self, specs):
        originals: dict[str, str] = {}
        rels: dict[str, str] = {}
        root = Path(self.project_root).resolve()
        max_read = int(self.cfg.get("routing", {}).get(
            "max_file_size_readable", 200000))
        for spec in specs:
            path = spec["path"]
            if path in originals:
                continue
            try:
                full = safe_project_path(path, self.project_root,
                                         for_write=False)
            except SecurityError as exc:
                self._audit("blocked_path",
                            f'op=edit_multi path="{self._q(path)}" '
                            f'reason="{exc}"', "WARNING")
                return None, None, f"ERROR: {exc}. Edit only inside project/."
            if not full.exists() or not full.is_file():
                return None, None, (f"ERROR: edit #{spec['index']} ({path}): "
                                    "file not found")
            if full.stat().st_size > max_read:
                return None, None, (f"ERROR: edit #{spec['index']} ({path}): file too "
                                    f"large to edit ({full.stat().st_size} bytes, "
                                    f"max {max_read})")
            try:
                originals[path] = full.read_text(encoding="utf-8",
                                                 errors="replace")
            except Exception as exc:
                return None, None, f"ERROR reading {path}: {exc}"
            try:
                rels[path] = full.resolve().relative_to(root).as_posix()
            except ValueError:
                return None, None, f"ERROR: {path} is outside project/."
        return originals, rels, None
    # ----- 2b. edit_file (patch atomica old->new, riusa i gate di write_file) -----
    def edit_file(self, path: str, old_string: str, new_string: str,
                  replace_all: bool = False, dry_run: bool = False) -> str:
        """Sostituisce testo in un file esistente dentro project/ (atomico).

        - `old_string` deve comparire nel file; se compare più volte e
          `replace_all` è False, l'edit fallisce (chiedendo contesto più preciso).
        - `new_string` deve essere diverso da `old_string`.
        - La scrittura passa dagli stessi controlli di sicurezza di write_file.
        - Con `dry_run=True` ritorna il diff unificato senza modificare nulla.
        """
        content, updated, err = self._prepare_edit_replacement(path, old_string, new_string, replace_all)
        if err:
            return err
        replaced = content.count(old_string) if replace_all else 1

        if _as_bool(dry_run):
            return advanced_edit.format_preview(
                {path: content}, {path: updated}, 1,
                hint="To apply: edit_file(path, old, new)")

        result = self.write_file(path, updated, _allow_protected_edit=True)
        if result.startswith("ERROR"):
            return result
        return f"OK: edited {path} ({replaced} replacement{'s' if replaced != 1 else ''})"

    # ----- 2c. edit_multi / edit_range (multi-hunk, range, preview, rollback) -----
    def edit_multi(self, edits, dry_run: bool = False) -> str:
        """Applica più edit (testuali o per range) in modo atomico.

        `edits` è una lista di dict: {path, old, new, replace_all?} oppure
        {path, start, end, new} (righe 1-based, estremi inclusi). Con
        `dry_run=True` ritorna il diff unificato senza toccare i file.
        Su apply salva uno snapshot multi-file ripristinabile con
        `restore_snapshot(id)`; se una scrittura fallisce fa rollback.
        """
        try:
            dry = _as_bool(dry_run)
            specs = advanced_edit.normalize_edits(edits)
            originals, rels, err = self._load_edit_multi_originals(specs)
            if err:
                return err
            updated = advanced_edit.apply_edits(originals, specs)
            if dry:
                return advanced_edit.format_preview(
                    originals, updated, len(specs),
                    hint="To apply: edit_multi(edits, dry_run=False)")
        except advanced_edit.EditSpecError as exc:
            return f"ERROR: {exc}"
        except Exception as exc:
            return f"ERROR: edit_multi: {exc}"

        snapshot_originals = {rels[p]: originals[p] for p in updated}
        try:
            sid = advanced_edit.create_snapshot(
                self.project_root, snapshot_originals,
                kind="edit_multi", edits=len(specs))
        except Exception as exc:
            return f"ERROR: snapshot failed, no files modified: {exc}"

        for path, content in updated.items():
            res = self.write_file(path, content, _allow_protected_edit=True)
            if res.startswith("ERROR"):
                self.restore_snapshot(sid)
                return (f"ERROR: edit_multi failed on {path}: {res} "
                        f"(rollback snapshot '{sid}' ripristinato)")
        n_files = len(updated)
        n_edits = len(specs)
        return (f"OK: applied {n_edits} edit{'s' if n_edits != 1 else ''} "
                f"to {n_files} file{'s' if n_files != 1 else ''}: "
                f"{', '.join(updated)} (snapshot '{sid}'; "
                f"rollback: restore_snapshot('{sid}'))")

    def edit_range(self, path: str, start: int, end: int, new_text: str,
                   dry_run: bool = False) -> str:
        """Sostituisce le righe start..end (1-based, estremi inclusi)."""
        return self.edit_multi(
            [{"path": path, "start": start, "end": end, "new": new_text}],
            dry_run=dry_run)

    def apply_patch(self, edits: list, dry_run: bool = False) -> str:
        """Alias esplicito di edit_multi (preview/dry-run/rollback multi-file)."""
        return self.edit_multi(edits, dry_run=dry_run)

