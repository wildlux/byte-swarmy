"""Smoke/gate dei mixin di ToolSet (split di CORE/tools.py).

Verifica deterministica, zero LLM/UI:
- i moduli CORE/tool_*.py non contengono nomi indefiniti (gate import_check);
- ogni classe *Mixin dei moduli tool_*.py è importabile e wired in ToolSet;
- ToolSet espone tutti i metodi dei mixin e tutti i tool di TOOL_SIGNATURES;
- importare i mixin e costruire ToolSet non ha side effect su disco.
"""
from __future__ import annotations

import ast
import importlib
import inspect
import logging
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from CORE.import_check import blocking, check_path, format_issues  # noqa: E402
from CORE.tool_support import TOOL_SIGNATURES  # noqa: E402
from CORE.tools import ToolSet  # noqa: E402


def _tool_module_paths() -> list[Path]:
    return sorted((ROOT / "CORE").glob("tool*.py"))


def _mixin_modules() -> list[Path]:
    """Moduli CORE/tool_*.py che definiscono almeno una classe *Mixin."""
    found: list[Path] = []
    for path in sorted((ROOT / "CORE").glob("tool_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        if any(
            isinstance(node, ast.ClassDef) and node.name.endswith("Mixin")
            for node in tree.body
        ):
            found.append(path)
    return found


def _mixin_classes() -> list[tuple[Path, type]]:
    classes: list[tuple[Path, type]] = []
    for path in _mixin_modules():
        mod = importlib.import_module(f"CORE.{path.stem}")
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name.endswith("Mixin"):
                cls = getattr(mod, node.name)
                assert inspect.isclass(cls), f"{node.name} non è una classe"
                classes.append((path, cls))
    return classes


def _base_config(tmp: Path) -> dict:
    project = tmp / "project"
    project.mkdir()
    (tmp / "state").mkdir()
    return {
        "paths": {
            "project_root": str(project),
            "state_dir": str(tmp / "state"),
        },
        "routing": {
            "max_file_size_readable": 50_000,
            "timeout_bash": 2,
        },
        "security": {
            "enabled": True,
            "max_output_chars": 5000,
            "max_file_size_write": 10_000,
            "max_file_size_bytes": 1_000_000,
            "max_memory_mb": 512,
        },
    }


class TestMixinStaticGate(unittest.TestCase):
    def test_moduli_tool_senza_nomi_indefiniti(self):
        """Nessun undefined name/syntax error in CORE/tools.py e tool_*.py.

        Becca i pezzi di codice spostati in un mixin senza import (es.
        `_as_bool`, `sys`, `subprocess`, `sandbox`).
        """
        paths = _tool_module_paths()
        self.assertTrue(paths, "nessun modulo CORE/tool*.py trovato")
        by_path = {}
        for path in paths:
            issues = blocking(check_path(path))
            if issues:
                by_path[str(path.relative_to(ROOT))] = issues
        self.assertFalse(
            by_path,
            "nomi indefiniti/syntax error nei moduli tool:\n"
            + "\n".join(
                f"{name}:\n{format_issues(issues)}"
                for name, issues in by_path.items()
            ),
        )

    def test_toolset_espone_tutti_i_tool_di_tool_signatures(self):
        missing = [
            name for name in TOOL_SIGNATURES
            if not callable(getattr(ToolSet, name, None))
        ]
        self.assertEqual(missing, [], "tool registrati ma non esposti da ToolSet")

    def test_toolset_espone_tutti_i_metodi_dei_mixin(self):
        mixins = _mixin_classes()
        self.assertTrue(mixins, "nessun *Mixin trovato in CORE/tool_*.py")
        missing: list[str] = []
        for path, cls in mixins:
            self.assertTrue(
                inspect.isclass(cls),
                f"{path.name}: {cls!r} non è una classe",
            )
            for name, _member in inspect.getmembers(cls, inspect.isfunction):
                if not hasattr(ToolSet, name):
                    missing.append(f"{cls.__name__}.{name}")
        self.assertEqual(
            missing, [],
            "metodi definiti nei mixin ma assenti su ToolSet",
        )

    def test_mixin_wired_in_toolset_mro(self):
        for path, cls in _mixin_classes():
            self.assertIn(
                cls, ToolSet.__mro__,
                f"{cls.__name__} ({path.name}) non è una base di ToolSet",
            )

    def test_nessun_metodo_duplicato_tra_mixin_e_toolset(self):
        """Evita copie dimenticate in ToolSet (che shadowano il mixin)."""
        owner: dict[str, str] = {}
        duplicates: list[str] = []
        for _path, cls in _mixin_classes():
            for name, _member in inspect.getmembers(cls, inspect.isfunction):
                if name in owner:
                    duplicates.append(f"{name}: {owner[name]} vs {cls.__name__}")
                owner[name] = cls.__name__
                if name in ToolSet.__dict__:
                    duplicates.append(f"{name}: {cls.__name__} vs ToolSet")
        self.assertEqual(
            duplicates, [],
            "metodi definiti in più punti (estrazione incompleta?):\n"
            + "\n".join(duplicates),
        )

    def test_riferimenti_self_dei_mixin_risolvono_su_toolset(self):
        """Ogni self.<attr> letto nei mixin esiste su ToolSet o è assegnato."""
        assigned: set[str] = set()
        loaded: dict[str, set[str]] = {}
        paths = [ROOT / "CORE" / "tools.py"] + _mixin_modules()
        for path in paths:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Attribute)
                    and isinstance(node.value, ast.Name)
                    and node.value.id == "self"
                ):
                    if isinstance(node.ctx, ast.Store):
                        assigned.add(node.attr)
                    else:
                        loaded.setdefault(node.attr, set()).add(path.name)
        missing = {
            name: sorted(files)
            for name, files in loaded.items()
            if not hasattr(ToolSet, name) and name not in assigned
        }
        self.assertEqual(
            missing, {},
            f"attributi self.* usati dai mixin ma assenti su ToolSet: {missing}",
        )

    def test_import_mixin_senza_side_effect_su_cwd(self):
        """Import in processo pulito: nessun file creato nella cwd."""
        modules = [f"CORE.{p.stem}" for p in _mixin_modules()]
        self.assertTrue(modules)
        code = "import " + ", ".join(modules + ["CORE.tools"])
        with tempfile.TemporaryDirectory(prefix="bswarm-mixin-import-") as td:
            env = dict(os.environ)
            env["PYTHONPATH"] = str(ROOT) + (
                os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
            )
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            proc = subprocess.run(
                [sys.executable, "-c", code],
                cwd=td, env=env, capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(
                proc.returncode, 0,
                f"import fallito:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
            )
            created = sorted(p.name for p in Path(td).iterdir())
            self.assertEqual(
                created, [],
                f"l'import ha creato file nella cwd: {created}",
            )


class TestToolSetComposition(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="bswarm-mixin-"))
        self.tools = ToolSet(
            _base_config(self.tmp),
            logging.getLogger("test-tool-mixins"),
        )

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_costruttore_non_scrive_file(self):
        project = self.tmp / "project"
        state = self.tmp / "state"
        self.assertEqual(list(project.rglob("*")), [])
        self.assertEqual(list(state.rglob("*")), [])
        self.assertEqual(self.tools.project_root, project.resolve())

    def test_metodi_dei_mixin_callable_sull_istanza(self):
        for _path, cls in _mixin_classes():
            for name, _member in inspect.getmembers(cls, inspect.isfunction):
                self.assertTrue(
                    callable(getattr(self.tools, name)),
                    f"{cls.__name__}.{name} non callable su ToolSet",
                )

    def test_allowed_tools_contiene_tool_signatures(self):
        allowed = self.tools.allowed_tools()
        self.assertIsInstance(allowed, set)
        self.assertTrue(
            set(TOOL_SIGNATURES).issubset(allowed),
            f"tool mancanti da allowed_tools: {sorted(set(TOOL_SIGNATURES) - allowed)}",
        )

    def test_rename_symbol_apply_stringa_fa_solo_anteprima(self):
        """Regressione: apply arriva come stringa dai tool call ('false')."""
        src = "def foo():\n    return foo\n"
        (self.tmp / "project" / "m.py").write_text(src, encoding="utf-8")
        res = self.tools.rename_symbol("foo", "bar", apply="false")
        self.assertNotIn("ERROR", res)
        self.assertIn("PREVIEW", res)
        self.assertEqual(
            (self.tmp / "project" / "m.py").read_text(encoding="utf-8"), src,
        )


if __name__ == "__main__":
    unittest.main()
