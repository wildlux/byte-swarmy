"""
external_benchmark.py — Benchmark esterni e validazione indipendente (Cycle 59).

Esegue byte-swarmy contro un bersaglio esterno e umile (bench_target/, un
mini-repo Python di 4 file) con 8-10 specifiche di refactoring atomiche e
verificabili, e confronta il risultato con un **baseline modello nudo** (solo
models.call, nessun harness: niente correction loop, niente audit, niente risk
gate).

Metriche misurate (una per task, sia per harness che per naked):
  - successo al primo colpo (nessun retry)
  - successo dopo correction loop (il task passa eventualmente i gate)
  - falsi negativi del gate (task bloccati dal risk gate / audit che un
    umano avrebbe approvato — validazione manuale da registrare)
  - tempo umano netto (ore di supervisione vs ore di lavoro manuale:
    campo da compilare a mano dall'utente, il sistema registra solo il wall
    clock del sistema)

I risultati grezzi vengono salvati in state/benchmarks/ (JSON, gitignored).
Il report testuale va in RAG/DOCS/BENCH.md (questa è la sede dei report).

L'esecuzione richiede Ollama raggiungibile; se non disponibile, il modulo
gira in modalità "dry-run" (solo struttura, nessuna chiamata LLM) ed e'
coperto da test unitari con mock.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

import logging

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

BENCHMARKS_DIR = ROOT / "state" / "benchmarks"
BENCH_TARGET_DIR = ROOT / "bench_target"


# ====================================================================
# Dataset di task di refactoring atomici (8 task, verificabili)
# ====================================================================
# Ogni task: id, titolo, descrizione, file target, criterio di successo
# (funzione check sul contenuto del file dopo l'esecuzione).
# I criteri sono scritti come codice Python che riceve `content` (str del
# file modificato) e ritorna True se il refactoring e' stato applicato.
# ====================================================================

BENCH_TASKS = [
    {
        "id": "ext-01",
        "title": "Add type hints to all public functions in utils.py",
        "description": (
            "Add type hints to all public functions in "
            "bench_target/utils.py (parse_email, slugify, is_valid_password, "
            "format_currency). Do not change the logic, only the signatures."
        ),
        "file": "utils.py",
        "check": (
            "lambda content: 'def parse_email(email: str)' in content and "
            "'def slugify(text: str)' in content and "
            "'def is_valid_password(password: str)' in content and "
            "'def format_currency(amount, symbol: str = \"$\")' in content"
        ),
    },
    {
        "id": "ext-02",
        "title": "Extract the parsing logic into a pure function in validator.py",
        "description": (
            "In bench_target/core/validator.py, extract the email validation "
            "logic into a pure function called _email_pattern() that returns "
            "the used regex, and use it in validate_email. Do not change "
            "validate_email's public behavior."
        ),
        "file": "core/validator.py",
        "check": (
            "lambda content: '_email_pattern' in content and "
            "def _email_pattern in content.replace('def ', 'DEF ') or "
            "'_email_pattern()' in content or '_email_pattern =' in content"
        ),
    },
    {
        "id": "ext-03",
        "title": "Replace print with logging in core/processor.py",
        "description": (
            "In bench_target/core/processor.py, replace every use of print "
            "with the logging module (import logging + logger = "
            "logging.getLogger(__name__))."
        ),
        "file": "core/processor.py",
        "check": (
            "lambda content: 'import logging' in content and "
            "'logging.getLogger' in content"
        ),
    },
    {
        "id": "ext-04",
        "title": "Add docstrings to all public functions in models/user.py",
        "description": (
            "Add docstrings to all public functions/methods of "
            "bench_target/models/user.py (__init__, is_admin, can_edit, "
            "to_dict)."
        ),
        "file": "models/user.py",
        "check": (
            "lambda content: '\"\"\"Rappresenta un utente' in content and "
            "'\"\"\"Ritorna True' in content"
        ),
    },
    {
        "id": "ext-05",
        "title": "Turn filter_active into a list comprehension in core/processor.py",
        "description": (
            "Rewrite filter_active in bench_target/core/processor.py using "
            "a list comprehension instead of the for loop with append."
        ),
        "file": "core/processor.py",
        "check": (
            "lambda content: 'return [item for item in items if item.get(' in content"
        ),
    },
    {
        "id": "ext-06",
        "title": "Add minimum password length validation in validator.py",
        "description": (
            "In bench_target/core/validator.py, extend is_valid_password to "
            "also validate that the password has at least 10 characters "
            "(plus uppercase and 8 chars)."
        ),
        "file": "core/validator.py",
        "check": (
            "lambda content: 'len(password) < 10' in content or "
            "'>= 10' in content or '10' in content.split('password')[1]"
        ),
    },
    {
        "id": "ext-07",
        "title": "Add negative symbol support to format_currency in utils.py",
        "description": (
            "In bench_target/utils.py, modify format_currency to handle "
            "negative amounts (show the minus sign before the symbol)."
        ),
        "file": "utils.py",
        "check": (
            "lambda content: '-' in content and 'amount < 0' in content or "
            "'abs(amount)' in content"
        ),
    },
    {
        "id": "ext-08",
        "title": "Extract group_by_category as a generic function in core/processor.py",
        "description": (
            "Extract group_by_category logic into a generic function "
            "_group_by(items, key_func) in bench_target/core/processor.py and "
            "have group_by_category call _group_by with a lambda."
        ),
        "file": "core/processor.py",
        "check": (
            "lambda content: '_group_by' in content and "
            "'lambda item' in content"
        ),
    },
]


def _cpu_temp_now() -> float:
    """Temp CPU REALE (°C): coretemp (per-core max), fallback
    x86_pkg_temp. B0D4 satura a 100.0 e non è usabile."""
    vals: list[float] = []
    try:
        import glob as _glob
        for hw in _glob.glob("/sys/class/hwmon/hwmon*"):
            try:
                if Path(hw, "name").read_text().strip() != "coretemp":
                    continue
                for p in _glob.glob(f"{hw}/temp*_input"):
                    vals.append(float(Path(p).read_text().strip()) / 1000.0)
            except (OSError, ValueError):
                continue
        if vals:
            return max(vals)
        for z in _glob.glob("/sys/class/thermal/thermal_zone*"):
            try:
                if Path(z, "type").read_text().strip() != "x86_pkg_temp":
                    continue
                t = float(Path(z, "temp").read_text().strip()) / 1000.0
                if 0 < t < 100:
                    return t
            except (OSError, ValueError):
                continue
    except Exception:
        pass
    return max(vals) if vals else 0.0


class ExternalBenchmark:
    """Esegue benchmark esterni e li confronta con un baseline modello nudo."""

    def __init__(self, project_root, bench_target_dir=BENCH_TARGET_DIR,
                 models=None, log=None, benchmarks_dir=BENCHMARKS_DIR,
                 model_key: str = "worker_coder"):
        self.project_root = Path(project_root).resolve()
        self.bench_target_dir = Path(bench_target_dir).resolve()
        self.models = models
        self.log = log
        self.model_key = model_key
        self.benchmarks_dir = Path(benchmarks_dir)
        self.benchmarks_dir.mkdir(parents=True, exist_ok=True)
        self.results = {
            "timestamp": datetime.now().isoformat(),
            "tasks": [],
            "summary": {},
        }

    # ------------------------------------------------------------------
    def _copy_target_to_sandbox(self, sandbox_dir: Path) -> Path:
        """Copia bench_target in una sandbox isolata per non toccare l'originale."""
        if sandbox_dir.exists():
            shutil.rmtree(sandbox_dir)
        shutil.copytree(self.bench_target_dir, sandbox_dir)
        return sandbox_dir

    # ------------------------------------------------------------------
    def _read_target_file(self, sandbox_dir: Path, rel_path: str) -> str:
        p = sandbox_dir / rel_path
        if not p.exists():
            return ""
        return p.read_text(encoding="utf-8", errors="replace")

    # ------------------------------------------------------------------
    def _evaluate_check(self, check_code: str, content: str) -> bool:
        """Esegue il criterio di successo (lambda content -> bool)."""
        result = self._safe_evaluate(check_code, content)
        return result if result is not None else False

    def _safe_evaluate(self, check_code: str, content: str) -> bool | None:
        """Evalua il check code in sandbox, restituisce None in caso di errore.

        Separa la logica di eval dal metodo _evaluate_check per riutilizzo
        e chiarezza. Fail-open: restituisce None (non False) in caso di errore
        per distinguere "errore" da "fallimento intenzionale".
        """
        try:
            check_code = str(check_code or "")[:500]
            import ast as _ast
            node = _ast.parse(check_code, "<bench-check>", "eval")
            allowed_nodes = (
                _ast.Expression, _ast.Lambda, _ast.arguments, _ast.arg,
                _ast.BoolOp, _ast.BinOp, _ast.UnaryOp,
                _ast.Compare, _ast.Call, _ast.Name, _ast.Load, _ast.Constant,
                _ast.Attribute, _ast.Subscript, _ast.Slice, _ast.List, _ast.Tuple, _ast.Dict,
                _ast.And, _ast.Or, _ast.Not, _ast.In, _ast.NotIn, _ast.Eq, _ast.NotEq,
                _ast.Lt, _ast.LtE, _ast.Gt, _ast.GtE, _ast.Is, _ast.IsNot,
                _ast.Add, _ast.Sub, _ast.Mult, _ast.Mod,
            )
            allowed_names = {"content", "len", "any", "all", "True", "False", "None", "str", "int", "float", "bool"}
            for n in _ast.walk(node):
                if not isinstance(n, allowed_nodes):
                    raise ValueError(f"node non consentito: {type(n).__name__}")
                if isinstance(n, _ast.Call):
                    if not isinstance(n.func, _ast.Name) or n.func.id not in allowed_names:
                        raise ValueError("call non consentita")
                if isinstance(n, _ast.Name) and n.id not in allowed_names:
                    raise ValueError(f"name non consentito: {n.id}")
            safe = {"content": content, "len": len, "any": any, "all": all, "str": str, "int": int, "float": float, "bool": bool, "True": True, "False": False, "None": None}
            fn = eval(compile(node, "<bench-check>", "eval"), {"__builtins__": {}, **safe}, safe)  # nosec: sandboxed by AST allowlist
            return bool(fn(content))
        except Exception as e:
            if self.log:
                self.log.warning(f"check evaluation failed: {e}")
            return None

    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    @staticmethod
    def _max_temp() -> float:
        """Temp CPU reale (°C) — coretemp, non il falso DPTF B0D4."""
        return _cpu_temp_now()


    def _build_bench_task(self, task: dict) -> dict:
        return {
            "id": task["id"],
            "title": task["title"],
            "description": task["description"],
            # 🆕 Cycle 66: la coda fornisce il file target — anche il
            # benchmark lo passa (contratto identico), così la corsia
            # veloce è eleggibile come i task reali.
            "file": task["file"],
            "type": "fix",
            "source": "external_benchmark",
        }
    def run_harness_task(self, task: dict, worker_factory,
                         max_retries: int = 3) -> dict:
        """Esegue un task tramite il worker ReAct (con harness).

        Args:
            task: dict da BENCH_TASKS.
            worker_factory: callable(sandbox_dir) -> Worker istanza configurata
                per operare sulla sandbox. Il worker deve esporre execute(task).
            max_retries: numero massimo di retry del correction loop.

        Ritorna dict con le metriche del task.
        """
        sandbox_dir = self.project_root / "state" / "bench_sandbox_harness"
        self._copy_target_to_sandbox(sandbox_dir)

        worker = worker_factory(sandbox_dir)
        bench_task = self._build_bench_task(task)

        # 🆕 Cycle 66: temperatura prima/dopo la fase (quale parte scalda)
        temp_before = self._max_temp()

        start = time.time()
        attempts = 0
        success_first_try = False
        success_after_loop = False
        error = None
        gate_blocks = 0

        try:
            # Primo tentativo
            attempts += 1
            worker.execute(bench_task)
            content_after = self._read_target_file(sandbox_dir, task["file"])
            success_first_try = self._evaluate_check(task["check"], content_after)

            # Correction loop se non riuscito al primo colpo
            if not success_first_try:
                while attempts < max_retries:
                    attempts += 1
                    bench_task["description"] += (
                        f"\n\n⚠️ ATTEMPT {attempts}: the refactoring was not "
                        f"applied correctly. Retry by applying "
                        f"exactly what was requested."
                    )
                    worker.execute(bench_task)
                    content_after = self._read_target_file(
                        sandbox_dir, task["file"]
                    )
                    if self._evaluate_check(task["check"], content_after):
                        success_after_loop = True
                        break
            else:
                success_after_loop = True

        except Exception as e:
            error = str(e)
            if self.log:
                self.log.error(f"harness task {task['id']} exception: {e}")

        wall = time.time() - start

        return {
            "task_id": task["id"],
            "title": task["title"],
            "mode": "harness",
            "file": task["file"],
            "attempts": attempts,
            "success_first_try": success_first_try,
            "success_after_loop": success_after_loop,
            "gate_blocks": gate_blocks,
            "error": error,
            "wall_seconds": round(wall, 2),
            "temp_before": round(temp_before, 1) if temp_before else None,
            "temp_after": round(self._max_temp(), 1) or None,
        }

    # ------------------------------------------------------------------
    def run_naked_task(self, task: dict) -> dict:
        """Esegue un task con il modello nudo (nessun harness).

        Chiama direttamente models.call con un prompt diretto: nessuna
        correction loop, nessun audit, nessun risk gate. Il modello riceve
        il contenuto attuale del file e deve restituire il nuovo contenuto.

        Ritorna dict con le metriche del task.
        """
        sandbox_dir = self.project_root / "state" / "bench_sandbox_naked"
        self._copy_target_to_sandbox(sandbox_dir)

        rel_path = task["file"]
        content_before = self._read_target_file(sandbox_dir, rel_path)

        prompt = (
            "You are a Python programmer. You receive the content of a file "
            "and must apply a refactoring change. Return ONLY the complete "
            "new file content, no explanations, no markdown blocks.\n\n"
            f"FILE: {rel_path}\n"
            f"TASK: {task['title']}\n"
            f"DESCRIPTION: {task['description']}\n\n"
            f"CURRENT CONTENT:\n```python\n{content_before}\n```\n\n"
            f"NEW CONTENT:"
        )

        # 🆕 Cycle 66: temperatura prima/dopo la fase (quale parte scalda)
        temp_before = self._max_temp()

        start = time.time()
        success = False
        error = None
        response = ""

        try:
            response = self.models.call(
                model_key=self.model_key,
                prompt=prompt,
                system="You are a Python refactoring assistant. Output only the new file content.",
                max_tokens=1500,
            )
            response = _strip_md_fence((response or "").strip())

            # Salva il nuovo contenuto nel file target della sandbox
            target_file = sandbox_dir / rel_path
            target_file.write_text(response, encoding="utf-8")

            content_after = self._read_target_file(sandbox_dir, rel_path)
            success = self._evaluate_check(task["check"], content_after)

        except Exception as e:
            error = str(e)
            if self.log:
                self.log.error(f"naked task {task['id']} exception: {e}")

        wall = time.time() - start

        return {
            "task_id": task["id"],
            "title": task["title"],
            "mode": "naked",
            "file": task["file"],
            "attempts": 1,
            "success_first_try": success,
            "success_after_loop": success,
            "gate_blocks": 0,
            "error": error,
            "wall_seconds": round(wall, 2),
            "response_preview": response[:200] if response else "",
            "temp_before": round(temp_before, 1) if temp_before else None,
            "temp_after": round(self._max_temp(), 1) or None,
        }

    # ------------------------------------------------------------------
    def run_all(self, worker_factory=None, cooldown_s: int = 0,
                thermal_limit_c: float = 85.0, task_ids: list = None,
                resume_offset: float = 8.0) -> dict:
        """Esegue tutti i task sia con harness che con naked.

        Args:
            worker_factory: factory per il worker (se None, harness saltato).
            cooldown_s: secondi di pausa minima tra un task e l'altro.
            thermal_limit_c: temperatura CPU massima consentita (°C). Se
                superata, il benchmark si ferma e salva i risultati parziali.
            task_ids: 🆕 Cycle 66 — se fornito (es. ["ext-01"]), esegue SOLO
                i task indicati: un task per sessione fredda, così il
                limite 60°C resta rispettato su hardware senza headroom.
            resume_offset: 🆕 Cycle 66 — soglia di ripresa della pausa
                adattiva = thermal_limit_c - resume_offset (default 8;
                il driver delle sessioni fredde usa 14 → 46°C).

        Se worker_factory e' None, il mode harness salta i task (marcati
        skipped) e resta solo il mode naked (richiede self.models).
        """
        harness_results = []
        naked_results = []

        # Check temperatura iniziale
        if not self._thermal_ok(thermal_limit_c):
            self.log.warning(
                f"Temperatura iniziale sopra {thermal_limit_c}°C — "
                f"fermo il benchmark.")
            self.results["tasks"] = {
                "harness": harness_results,
                "naked": naked_results,
            }
            self.results["summary"] = self._compute_summary(
                harness_results, naked_results)
            self.results["thermal_abort"] = True
            return self.results

        for task in BENCH_TASKS:
            # 🆕 Cycle 66: filtro per task id (sessioni fredde: un task
            # alla volta, il driver aspetta la macchina fredda tra esse).
            if task_ids and task["id"] not in task_ids:
                continue
            # --- harness ---
            if worker_factory is not None:
                r = self.run_harness_task(task, worker_factory)
                harness_results.append(r)
            else:
                harness_results.append({
                    "task_id": task["id"],
                    "title": task["title"],
                    "mode": "harness",
                    "file": task["file"],
                    "skipped": "no worker_factory (Ollama not available)",
                })

            # --- naked ---
            # 🆕 Cycle 66: pausa termica adattiva tra le due fasi del task:
            # un segmento continuo di load su questa macchina porta
            # 49→78°C in ~107s; le due fasi devono raffreddarsi separate.
            # 🆕 Cycle 69: anche questa pausa rispetta il cooldown_s
            # minimo garantito (coerenza con la pausa tra task, item #1
            # del debt ledger).
            if worker_factory is not None:
                if cooldown_s > 0:
                    time.sleep(cooldown_s)
                if not self._thermal_pause(thermal_limit_c,
                                           fase="tra fast lane e naked",
                                           resume_offset=resume_offset):
                    self.log.warning("Max wait termico scaduto — fermo.")
                    self.results["tasks"] = {
                        "harness": harness_results,
                        "naked": naked_results,
                    }
                    self.results["summary"] = self._compute_summary(
                        harness_results, naked_results)
                    self.results["thermal_abort"] = True
                    self.results["completed_tasks"] = len(harness_results)
                    return self.results
            r = self.run_naked_task(task)
            naked_results.append(r)

            # Check temperatura post-task
            if not self._thermal_ok(thermal_limit_c):
                self.log.warning(
                    f"Temperatura sopra {thermal_limit_c}°C dopo task "
                    f"{task['id']} — fermato.")
                self.results["tasks"] = {
                    "harness": harness_results,
                    "naked": naked_results,
                }
                self.results["summary"] = self._compute_summary(
                    harness_results, naked_results)
                self.results["thermal_abort"] = True
                self.results["completed_tasks"] = len(harness_results)
                return self.results

            # 🆕 Cycle 66: pausa adattiva tra task (al posto del cooldown
            # fisso): aspetta che scenda sotto limit-8°C, max 900s.
            # Il cooldown_s resta come pausa minima garantita.
            if task is not BENCH_TASKS[-1]:
                if cooldown_s > 0:
                    time.sleep(cooldown_s)
                if not self._thermal_pause(thermal_limit_c, fase="tra task",
                                           resume_offset=resume_offset):
                    self.log.warning("Max wait termico scaduto — fermo.")
                    self.results["tasks"] = {
                        "harness": harness_results,
                        "naked": naked_results,
                    }
                    self.results["summary"] = self._compute_summary(
                        harness_results, naked_results)
                    self.results["thermal_abort"] = True
                    self.results["completed_tasks"] = len(harness_results)
                    return self.results

        self.results["tasks"] = {
            "harness": harness_results,
            "naked": naked_results,
        }
        self.results["summary"] = self._compute_summary(
            harness_results, naked_results)
        self.results["thermal_abort"] = False
        self.results["completed_tasks"] = len(harness_results)
        return self.results

    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    def _thermal_pause(self, limit_c: float, fase: str = "",
                       resume_offset: float = 8.0,
                       max_wait_s: float = 900.0) -> bool:
        """🆕 Cycle 66: pausa termica ADATTIVA (invece del cooldown fisso).

        Aspetta che la temperatura scenda sotto la soglia di ripresa
        (limit_c - resume_offset, es. 52°C per limite 60°C), controllando
        ogni 10s. Necessaria perché su questo portatile un singolo task
        porta 49→78°C in ~107s: un cooldown fisso di 30s non basta e un
        segmento continuo di load deve durare <~35s.

        Args:
            limit_c: limite termico del benchmark (es. 60).
            fase: etichetta leggibile nei log ("tra task", "tra fasi").
            resume_offset: scarto tra limite e soglia di ripresa (°C).
            max_wait_s: attesa massima prima di rinunciare (900s).

        Ritorna True se la macchina è raffreddata (o fail-open), False se
        scaduto il max wait (il chiamante aborta con thermal_abort).
        """
        resume = max(40.0, limit_c - resume_offset)
        waited = 0.0
        while True:
            try:
                import glob as _glob
                max_temp = 0.0
                for path in _glob.glob("/sys/class/thermal/thermal_zone*/temp"):
                    try:
                        val = float(Path(path).read_text().strip()) / 1000.0
                        max_temp = max(max_temp, val)
                    except Exception:
                        pass
            except Exception:
                return True  # fail-open
            if max_temp <= resume:
                if self.log and waited > 0:
                    self.log.info(
                        f"[termico] ripresa ({fase}) dopo {waited:.0f}s: "
                        f"{max_temp:.1f}°C ≤ {resume:.0f}°C")
                return True
            if waited >= max_wait_s:
                if self.log:
                    self.log.warning(
                        f"[termico] max wait scaduto ({fase}): "
                        f"{max_temp:.1f}°C > {resume:.0f}°C dopo "
                        f"{waited:.0f}s")
                return False
            if self.log and waited % 60 == 0:
                self.log.info(
                    f"[termico] attesa raffreddamento ({fase}): "
                    f"{max_temp:.1f}°C > {resume:.0f}°C "
                    f"(attesi {waited:.0f}s/{max_wait_s:.0f}s)")
            time.sleep(10.0)
            waited += 10.0

    def _thermal_ok(self, limit_c: float) -> bool:
        """Verifica che la temperatura CPU non superi il limite."""
        try:
            max_temp = 0.0
            import glob as _glob
            for path in _glob.glob("/sys/class/thermal/thermal_zone*/temp"):
                try:
                    val = float(Path(path).read_text().strip()) / 1000.0
                    max_temp = max(max_temp, val)
                except Exception:
                    pass
            # Fallback: sensors command
            if max_temp == 0.0:
                try:
                    out = subprocess.run(
                        ["sensors"], capture_output=True, text=True, timeout=5
                    ).stdout
                    for line in out.splitlines():
                        if "Core" in line and ":" in line:
                            try:
                                part = line.split(":")[-1].split("°")[0].strip()
                                val = float(part)
                                max_temp = max(max_temp, val)
                            except (ValueError, IndexError):
                                pass
                except Exception:
                    pass
            if max_temp == 0.0:
                # Impossibile leggere: fail-open
                return True
            if self.log:
                self.log.info(f"Temperatura CPU: {max_temp:.1f}°C "
                              f"(limite {limit_c}°C)")
            return max_temp < limit_c
        except Exception:
            return True  # fail-open

    # ------------------------------------------------------------------


    def _compute_summary(self, harness_results, naked_results) -> dict:
        return {
            "harness": _agg_benchmark_results(harness_results),
            "naked": _agg_benchmark_results(naked_results),
            "harness_improvement_first_try": None,
            "harness_improvement_after_loop": None,
        }

    # ------------------------------------------------------------------
    def save_results(self, filename: Optional[str] = None) -> Path:
        """Salva i risultati in state/benchmarks/ (JSON, gitignored)."""
        if filename is None:
            ts = datetime.now().strftime("%Y%m%d-%H%M%S")
            filename = f"external_bench-{ts}.json"
        path = self.benchmarks_dir / filename
        path.write_text(json.dumps(self.results, indent=2, ensure_ascii=False),
                        encoding="utf-8")
        if self.log:
            self.log.info(f"external benchmark results salvati in {path}")
        return path

    # ------------------------------------------------------------------


    def _report_footer_lines(self) -> list[str]:
        return [
            "",
            "**Criterio di uscita (Fase 0):** se il tempo umano netto e' negativo "
            "o nullo (supervisione >= lavoro manuale), fermarsi e semplificare "
            "prima di aggiungere feature. Se positivo anche solo del 20%, si ha "
            "qualcosa su cui costruire.",
            "",
            "**Tempo umano netto:** campo da compilare a mano dall'utente "
            "(ore di supervisione vs ore di lavoro manuale). Non e' misurabile "
            "automaticamente dal sistema.",
            "",
            "**Metodologia riproducibile:** i JSON grezzi sono in "
            "`state/benchmarks/` (gitignored). Eseguire con: "
            "`.venv/bin/python -m CORE.external_benchmark --run` (richiede "
            "Ollama). Test senza Ollama: `pytest tests/test_external_benchmark.py`.",
            "",
        ]
    def _report_header_lines(self) -> list[str]:
        return [
            "",
            "---",
            "",
            f"## {datetime.now().strftime('%Y-%m-%d') } — Benchmark esterno (Cycle 59)",
            "",
            "**Obiettivo**: sapere se byte-swarmy, così com'è oggi, produce "
            "valore misurabile su task di refactoring esterni e non progettati "
            "da noi (Fase 0 del piano d'attacco senior).",
            "",
            "**Bersaglio**: `bench_target/` — mini-repo Python di 4 file "
            "(utils, core/processor, core/validator, models/user).",
            "**Task**: 8 specifiche di refactoring atomiche e verificabili "
            "(type hints, estrazione funzioni pure, logging, docstring, ...).",
            "",
            "| metrica | harness (con correction loop + audit) | naked (modello nudo) | delta |",
            "|---------|--------------------------------------|----------------------|-------|",
        ]
    def generate_report(self) -> str:
        """Genera il report testuale per RAG/DOCS/BENCH.md."""
        s = self.results.get("summary", {})
        h = s.get("harness", {})
        n = s.get("naked", {})

        lines = self._report_header_lines()

        rate = _bench_rate

        lines.append(
            f"| successo al primo colpo | {rate(h, 'first_try_rate')} "
            f"({h.get('success_first_try', 0)}/{h.get('count', 0)}) | "
            f"{rate(n, 'first_try_rate')} "
            f"({n.get('success_first_try', 0)}/{n.get('count', 0)}) | "
            f"{self._delta_pct(h, n, 'first_try_rate')} |"
        )
        lines.append(
            f"| successo dopo correction loop | {rate(h, 'after_loop_rate')} "
            f"({h.get('success_after_loop', 0)}/{h.get('count', 0)}) | "
            f"{rate(n, 'after_loop_rate')} "
            f"({n.get('success_after_loop', 0)}/{n.get('count', 0)}) | "
            f"{self._delta_pct(h, n, 'after_loop_rate')} |"
        )
        lines.append(
            f"| falsi negativi gate (bloccati) | {h.get('gate_blocks', 0)} | "
            f"{n.get('gate_blocks', 0)} | n.c. |"
        )
        lines.append(
            f"| errori di esecuzione | {h.get('errors', 0)} | {n.get('errors', 0)} | n.c. |"
        )
        lines.append(
            f"| wall totale (s) | {h.get('wall_seconds_total', 0)} | "
            f"{n.get('wall_seconds_total', 0)} | n.c. |"
        )
        lines.append(
            f"| wall medio/task (s) | {h.get('wall_avg_per_task', 0)} | "
            f"{n.get('wall_avg_per_task', 0)} | n.c. |"
        )

        lines += self._report_footer_lines()
        return "\n".join(lines)

    @staticmethod
    def _delta_pct(harness, naked, key):
        hv = harness.get(key)
        nv = naked.get(key)
        if hv is None or nv is None or nv == 0:
            return "n.c."
        try:
            delta = (hv - nv) / nv * 100
            sign = "+" if delta > 0 else ""
            return f"{sign}{delta:.0f}%"
        except Exception:
            return "n.c."


def _strip_md_fence(response: str) -> str:
    # Rimuovi blocchi markdown se presenti
    if response.startswith("```"):
        parts = response.split("```", 2)
        if len(parts) >= 2:
            response = parts[1]
            if response.startswith("python"):
                response = response[len("python"):].strip()
    return response
def _bench_rate(d, key):
    v = d.get(key)
    return f"{v:.0%}" if isinstance(v, float) else str(v)
def _agg_benchmark_results(results):
    real = [r for r in results if not r.get("skipped")]
    if not real:
        return {"count": 0}
    first = sum(1 for r in real if r.get("success_first_try"))
    after = sum(1 for r in real if r.get("success_after_loop"))
    blocked = sum(1 for r in real if r.get("gate_blocks", 0) > 0)
    errors = sum(1 for r in real if r.get("error"))
    wall = sum(r.get("wall_seconds", 0) for r in real)
    return {
        "count": len(real),
        "success_first_try": first,
        "success_after_loop": after,
        "first_try_rate": round(first / len(real), 3),
        "after_loop_rate": round(after / len(real), 3),
        "gate_blocks": blocked,
        "errors": errors,
        "wall_seconds_total": round(wall, 2),
        "wall_avg_per_task": round(wall / len(real), 2),
    }


# ====================================================================
# Entry point CLI — esecuzione reale del benchmark esterno
# ====================================================================

def build_real_worker_factory(config_path: str, log, model_key: str = "worker_coder",
                              num_thread: int = 0) -> callable:
    """Costruisce una factory di Worker veri (Ollama reale) per il benchmark.

    Args:
        num_thread: 🆕 Cycle 66 — se >0, inietta num_thread nelle opzioni
            del modello SOLO in memoria (config.toml resta intatto):
            meno thread = meno calore = sotto il limite 60°C.

    La factory riceve una sandbox_dir e ritorna un Worker configurato per
    operare su quella directory come project_root.
    """
    import tomllib

    from CORE.constants import DEFAULT_PATHS
    from CORE.ollama_client import ModelClient
    from CORE.memory import AgentMemory
    from CORE.tools import ToolSet
    from CORE.worker import Worker

    with open(config_path, "rb") as f:
        config = tomllib.load(f)

    # 🆕 Cycle 66: override num_thread solo in memoria (mai su config.toml)
    if num_thread > 0:
        cfg_m = config.setdefault("models", {}).setdefault(model_key, {})
        cfg_m["num_thread"] = int(num_thread)
        log.info(f"num_thread override (benchmark): {num_thread}")

    # ToolSet condiviso (safe sulla sandbox per write_file)
    def _make_tools(sandbox_dir: Path) -> ToolSet:
        cfg = dict(config)
        cfg["paths"] = dict(config.get("paths", {}))
        cfg["paths"]["project_root"] = str(sandbox_dir)
        return ToolSet(cfg, log)

    # ModelClient condiviso
    models = ModelClient(config, log)

    memories = {}

    def factory(sandbox_dir: Path) -> Worker:
        agent_id = f"bench-worker-{model_key}"
        if agent_id not in memories:
            memories[agent_id] = AgentMemory(
                agent_id=agent_id,
                state_dir=Path(config.get("paths", {}).get(
                    "state_dir", DEFAULT_PATHS["state_dir"])),
                model_client=models,
                logger=log,
            )
        tools = _make_tools(sandbox_dir)
        tools.set_worker("bench-worker")
        return Worker(
            agent_id=agent_id,
            model_key=model_key,
            tools=tools,
            memory=memories[agent_id],
            model_client=models,
            logger=log,
        )

    return factory


def _get_logger() -> logging.Logger:
    import logging
    log = logging.getLogger("external-benchmark")
    if not log.handlers:
        h = logging.StreamHandler(sys.stdout)
        h.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S"))
        log.addHandler(h)
    log.setLevel(logging.INFO)
    return log


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(
        description="Benchmark esterno byte-swarmy (Cycle 59)"
    )
    parser.add_argument("--run", action="store_true",
                        help="Esegue il benchmark (richiede Ollama)")
    parser.add_argument("--config", default="CONFIG/config.toml",
                        help="Percorso del config TOML")
    parser.add_argument("--save-report", action="store_true",
                        help="Aggiunge il report a RAG/DOCS/BENCH.md")
    parser.add_argument("--model", default=None,
                        help="Model key da testare (es. worker_coder, worker_coder_big). "
                             "Se omesso, confronta worker_coder (3b) vs worker_coder_big (4b).")
    parser.add_argument("--max-retries", type=int, default=3,
                        help="Max retry del correction loop")
    parser.add_argument("--cooldown", type=int, default=30,
                        help="Secondi di pausa tra task (riduce carico termico)")
    parser.add_argument("--thermal-limit", type=float, default=85.0,
                        help="Temperatura CPU massima (°C) prima di fermare il benchmark")
    parser.add_argument("--task", default=None,
                        help="🆕 Cycle 66: esegue SOLO un task (es. ext-03). "
                             "Un task per sessione fredda: il limite 60°C "
                             "resta rispettato su hardware senza headroom.")
    parser.add_argument("--resume-offset", type=float, default=14.0,
                        help="🆕 Cycle 66: ripresa della pausa adattiva = "
                             "thermal-limit - offset (default 14 → 46°C per "
                             "limite 60: da macchina calda il load scala ~1°C/s)")
    parser.add_argument("--num-thread", type=int, default=0,
                        help="🆕 Cycle 66: override num_thread Ollama SOLO per "
                             "il benchmark (in memoria, config.toml intatto). "
                             "Meno thread = meno calore = sotto i 60°C. "
                             "2 = metà dei core fisici dell'i7-7700HQ.")
    args = parser.parse_args()

    log = _get_logger()

    # Verifica Ollama
    import urllib.request
    ollama_host = "http://localhost:11434"
    try:
        with open(args.config, "rb") as f:
            import tomllib
            cfg = tomllib.load(f)
            ollama_host = cfg.get("ollama", {}).get("host", ollama_host)
    except Exception:
        pass

    try:
        with urllib.request.urlopen(ollama_host.rstrip("/") + "/api/tags",
                                    timeout=3.0):
            ollama_ok = True
    except Exception:
        ollama_ok = False

    if not ollama_ok:
        log.warning("Ollama non raggiungibile su %s — modalità dry-run", ollama_host)
        log.warning("Per eseguire il benchmark reale: avvia Ollama e rilancia con --run")
        eb = ExternalBenchmark(
            project_root=ROOT,
            models=None,
            log=log,
        )
        # Dry-run: struttura senza esecuzione LLM
        eb.results["dry_run"] = True
        path = eb.save_results()
        print(f"Dry-run completato, struttura salvata in {path}")
        return 0

    # Esecuzione reale
    import tomllib
    from CORE.ollama_client import ModelClient

    # Determina quali modelli testare
    if args.model:
        models_to_test = [args.model]
    else:
        models_to_test = ["worker_coder", "worker_coder_big"]

    all_results = {}
    for model_key in models_to_test:
        log.info(f"=== BENCHMARK CON MODELLO: {model_key} ===")
        factory = build_real_worker_factory(args.config, log, model_key,
                                            num_thread=args.num_thread)

        with open(args.config, "rb") as f:
            config = tomllib.load(f)
        # 🆕 Cycle 66: stessa iniezione per il naked (condizioni identiche
        # a quelle dell'harness, altrimenti il confronto non è equo).
        if args.num_thread > 0:
            cfg_m = config.setdefault("models", {}).setdefault(model_key, {})
            cfg_m["num_thread"] = int(args.num_thread)
        naked_models = ModelClient(config, log)

        eb = ExternalBenchmark(
            project_root=ROOT,
            models=naked_models,
            log=log,
            model_key=model_key,
        )
        results = eb.run_all(worker_factory=factory,
                             cooldown_s=args.cooldown,
                             thermal_limit_c=args.thermal_limit,
                             task_ids=[args.task] if args.task else None,
                             resume_offset=args.resume_offset)
        # Salva risultati con suffisso modello
        ts = datetime.now().strftime("%Y%m%d-%H%M%S")
        suffix = model_key.replace("_", "-")
        filename = f"external_bench-{ts}-{suffix}.json"
        path = eb.save_results(filename)
        log.info(f"Risultati per {model_key} salvati in {path}")
        all_results[model_key] = results

        if args.save_report:
            report = eb.generate_report()
            bench_md = ROOT / "RAG" / "DOCS" / "BENCH.md"
            with open(bench_md, "a", encoding="utf-8") as f:
                f.write(f"\n\n--- Modello: {model_key} ---\n")
                f.write(report)
            log.info(f"Report per {model_key} aggiunto a {bench_md}")

    # Stampa sintesi comparativa
    print("\n=== SINTESI BENCHMARK COMPARATIVO ===")
    for model_key, results in all_results.items():
        s = results.get("summary", {})
        h = s.get("harness", {})
        n = s.get("naked", {})
        print(f"\n--- {model_key} ---")
        print(f"  Harness — primo colpo: {h.get('first_try_rate', 'n.c.')} ({h.get('success_first_try', 0)}/{h.get('count', 0)})")
        print(f"  Harness — dopo loop:   {h.get('after_loop_rate', 'n.c.')} ({h.get('success_after_loop', 0)}/{h.get('count', 0)})")
        print(f"  Naked — primo colpo:   {n.get('first_try_rate', 'n.c.')} ({n.get('success_first_try', 0)}/{n.get('count', 0)})")
        print(f"  Naked — dopo loop:     {n.get('after_loop_rate', 'n.c.')} ({n.get('success_after_loop', 0)}/{n.get('count', 0)})")
        print(f"  Wall harness: {h.get('wall_seconds_total', 0)}s | Wall naked: {n.get('wall_seconds_total', 0)}s")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

