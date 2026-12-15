"""
weight_lab.py — Weight Lab: laboratorio locale per creare/migliorare LLM.

Integra in BYTE-SWARMY la ricetta QLoRA -> merge -> GGUF -> Ollama usata per
produrre un nuovo tag (`qwen2.5:1.5b-edit`) senza sovrascrivere l'originale.

Il modulo e' pure stdlib (nessun import pesante): serve da libreria per gli
script in `tools/weight_lab/`, per il CLI e per i test offline.
"""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_WORKSPACE = BASE_DIR / "state" / "weight_lab"
COMMITTED_RESULTS_DIR = BASE_DIR / "tools" / "weight_lab" / "results"
COMMITTED_DATASET = BASE_DIR / "tools" / "weight_lab" / "dataset" / "train.jsonl"

TRAIN_MODULES = (
    "torch",
    "transformers",
    "peft",
    "accelerate",
    "bitsandbytes",
    "safetensors",
    "sentencepiece",
    "gguf",
    "huggingface_hub",
    "numpy",
)
BINARIES = ("ollama", "llama-quantize", "git")


def workspace_path(workspace=None) -> Path:
    """Risolve il workspace del laboratorio (argomento > env > default)."""
    if workspace:
        return Path(workspace).expanduser()
    env = os.environ.get("BYTE_SWARMY_WEIGHT_LAB", "").strip()
    if env:
        return Path(env).expanduser()
    return DEFAULT_WORKSPACE


def lab_paths(workspace=None) -> dict:
    """Percorsi standard del laboratorio dentro il workspace."""
    ws = workspace_path(workspace)
    return {
        "workspace": ws,
        "dataset": ws / "data" / "train.jsonl",
        "models": ws / "models",
        "base_model": ws / "models" / "Qwen2.5-1.5B-Instruct",
        "merged_model": ws / "models" / "Qwen2.5-1.5B-Instruct-edit",
        "adapter": ws / "lora_adapter",
        "gguf_dir": ws / "gguf",
        "ollama_dir": ws / "ollama",
        "results": ws / "results",
        "tools": ws / "tools",
        "llama_cpp": ws / "tools" / "llama.cpp",
        "venv_python": ws / ".venv" / "bin" / "python",
    }


def _summary(report: dict) -> dict:
    return {
        "model": report.get("model"),
        "passed": int(report.get("passed", 0) or 0),
        "total": int(report.get("total", 0) or 0),
        "score": report.get("score"),
    }


def _rows_by_id(report: dict) -> dict:
    rows = report.get("results", []) if isinstance(report, dict) else []
    return {str(r.get("id")): r for r in rows if isinstance(r, dict)}


def compare_reports(before: dict, after: dict) -> dict:
    """Confronta due report eval (results[] con id/passed).

    Ritorna sintesi before/after, task guadagnati/persisi e delta passati.
    """
    b_rows = _rows_by_id(before)
    a_rows = _rows_by_id(after)
    common = [task_id for task_id in b_rows if task_id in a_rows]
    gained = sorted(
        task_id for task_id in common
        if not b_rows[task_id].get("passed") and a_rows[task_id].get("passed")
    )
    lost = sorted(
        task_id for task_id in common
        if b_rows[task_id].get("passed") and not a_rows[task_id].get("passed")
    )
    b_sum = _summary(before)
    a_sum = _summary(after)
    return {
        "before": b_sum,
        "after": a_sum,
        "gained": gained,
        "lost": lost,
        "delta_passed": a_sum["passed"] - b_sum["passed"],
        "unchanged_pass": sorted(
            task_id for task_id in common
            if b_rows[task_id].get("passed") and a_rows[task_id].get("passed")
        ),
        "unchanged_fail": sorted(
            task_id for task_id in common
            if not b_rows[task_id].get("passed")
            and not a_rows[task_id].get("passed")
        ),
        "only_before": sorted(set(b_rows) - set(a_rows)),
        "only_after": sorted(set(a_rows) - set(b_rows)),
    }


def format_comparison(comparison: dict) -> str:
    """Rende leggibile il risultato di compare_reports (Markdown)."""
    before = comparison["before"]
    after = comparison["after"]
    lines = [
        "| Modello | Passati | Totale | Score |",
        "|---|---|---|---|",
        f"| {before['model']} | {before['passed']} | {before['total']} "
        f"| {before['score']} |",
        f"| {after['model']} | {after['passed']} | {after['total']} "
        f"| {after['score']} |",
        "",
        f"Delta passati: {comparison['delta_passed']:+d}",
        "Guadagnati: " + (", ".join(comparison["gained"]) or "—"),
        "Persi: " + (", ".join(comparison["lost"]) or "—"),
        "Restano FAIL: " + (", ".join(comparison["unchanged_fail"]) or "—"),
    ]
    if comparison.get("only_before"):
        lines.append("Solo prima: " + ", ".join(comparison["only_before"]))
    if comparison.get("only_after"):
        lines.append("Solo dopo: " + ", ".join(comparison["only_after"]))
    return "\n".join(lines)


def summarize_results(results_dir=None) -> list:
    """Riepiloga i report JSON eval/extra/smoke presenti in una cartella."""
    directory = Path(results_dir) if results_dir else COMMITTED_RESULTS_DIR
    rows = []
    if not directory.is_dir():
        return rows
    for path in sorted(directory.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict) or "results" not in data:
            continue
        rows.append({
            "file": path.name,
            "kind": path.name.split("_", 1)[0],
            "model": data.get("model"),
            "tag": data.get("tag", ""),
            "passed": data.get("passed"),
            "total": data.get("total"),
            "loops_detected": data.get("loops_detected"),
            "ts": data.get("ts"),
        })
    return rows


def module_available(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def _existing_parent(path: Path) -> Path:
    cur = path
    while not cur.exists() and cur != cur.parent:
        cur = cur.parent
    return cur


def _probe_modules(python_exe: str) -> dict:
    """Verifica i moduli training senza importarli nel processo corrente."""
    try:
        same = Path(python_exe).resolve() == Path(sys.executable).resolve()
    except OSError:
        same = False
    if same:
        return {m: module_available(m) for m in TRAIN_MODULES}
    script = (
        "import importlib.util,json,sys\n"
        "mods=json.loads(sys.argv[1])\n"
        "print(json.dumps({m: importlib.util.find_spec(m) is not None "
        "for m in mods}))\n"
    )
    try:
        result = subprocess.run(
            [python_exe, "-c", script, json.dumps(list(TRAIN_MODULES))],
            capture_output=True, text=True, timeout=30, check=False,
        )
        if result.returncode == 0:
            data = json.loads(result.stdout)
            return {m: bool(data.get(m)) for m in TRAIN_MODULES}
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        pass
    return {m: module_available(m) for m in TRAIN_MODULES}


def check_environment(workspace=None, python_exe=None) -> dict:
    """Ispezione leggera dell'ambiente (senza importare torch/transformers)."""
    ws = workspace_path(workspace)
    anchor = _existing_parent(ws)
    try:
        free_bytes = shutil.disk_usage(anchor).free
    except OSError:
        free_bytes = -1
    venv_py = ws / ".venv" / "bin" / "python"
    if python_exe:
        py = str(python_exe)
    elif venv_py.exists():
        py = str(venv_py)
    else:
        py = sys.executable
    return {
        "python": py,
        "workspace": str(ws),
        "workspace_exists": ws.exists(),
        "modules": _probe_modules(py),
        "binaries": {b: shutil.which(b) for b in BINARIES},
        "disk_free_bytes": free_bytes,
        "disk_free_gb": round(free_bytes / (1024 ** 3), 2) if free_bytes >= 0 else None,
    }


def format_environment(info: dict) -> str:
    """Formatta l'output di check_environment per il CLI."""
    missing = [k for k, ok in info["modules"].items() if not ok]
    missing_bin = [k for k, where in info["binaries"].items() if not where]
    lines = [
        f"Python: {info['python']}",
        f"Workspace: {info['workspace']} (esiste: {info['workspace_exists']})",
        f"Spazio libero: {info['disk_free_gb']} GB",
        "Moduli training ok: "
        + (", ".join(k for k, ok in info["modules"].items() if ok) or "nessuno"),
        "Moduli training mancanti: " + (", ".join(missing) or "nessuno"),
        "Binari trovati: "
        + (", ".join(f"{k}={v}" for k, v in info["binaries"].items() if v) or "nessuno"),
        "Binari mancanti: " + (", ".join(missing_bin) or "nessuno"),
    ]
    return "\n".join(lines)


def ollama_tags(ollama_bin: str = "ollama", timeout: int = 30) -> list:
    """Elenca i nomi dei tag Ollama (lista vuota se ollama non risponde)."""
    try:
        result = subprocess.run(
            [ollama_bin, "list"],
            capture_output=True, text=True, timeout=timeout, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if result.returncode != 0:
        return []
    tags = []
    for line in result.stdout.splitlines()[1:]:
        parts = line.split()
        if parts:
            tags.append(parts[0])
    return tags
