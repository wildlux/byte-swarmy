#!/usr/bin/env python3
"""CLI unico del Weight Lab (`python -m tools.weight_lab <comando>`).

Comandi: doctor, dataset, train, merge, export, eval, extra, smoke, report.
I moduli pesanti vengono importati solo quando serve il comando scelto.
"""

import argparse
import importlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE import weight_lab as wl  # noqa: E402

HANDLERS = {
    "dataset": "tools.weight_lab.build_dataset",
    "train": "tools.weight_lab.train_lora",
    "merge": "tools.weight_lab.merge_lora",
    "export": "tools.weight_lab.export_gguf",
    "eval": "tools.weight_lab.eval_harness",
    "extra": "tools.weight_lab.eval_extra",
    "smoke": "tools.weight_lab.smoke_cli",
}

HELP = """Weight Lab — crea e migliora LLM locali (QLoRA -> GGUF -> nuovo tag Ollama)

Uso: python -m tools.weight_lab <comando> [opzioni]

Comandi:
  doctor   ispeziona Python/moduli/binari/spazio del laboratorio
  dataset  genera il dataset di training (97 esempi)
  train    QLoRA/LoRA 4-bit sul checkpoint HF base
  merge    unisce l'adapter LoRA nel checkpoint base
  export   converte in GGUF Q4_K_M e registra un nuovo tag Ollama
  eval     valuta i 6 casi harness via API Ollama
  extra    valuta 12 task held-out via API Ollama
  smoke    esegue test via `ollama run <modello> <prompt>`
  report   riepiloga i risultati e confronta before/after

Comando: python -m tools.weight_lab <comando> --help
"""


def _cmd_doctor(argv) -> int:
    ap = argparse.ArgumentParser(prog="weight_lab doctor")
    ap.add_argument("--workspace", default=None)
    ap.add_argument("--python", default=None)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    info = wl.check_environment(workspace=args.workspace, python_exe=args.python)
    if args.json:
        print(json.dumps(info, indent=2, ensure_ascii=False))
    else:
        print(wl.format_environment(info))
    return 0


def _load_json(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _cmd_report(argv) -> int:
    ap = argparse.ArgumentParser(prog="weight_lab report")
    ap.add_argument("--results-dir", default=str(wl.COMMITTED_RESULTS_DIR))
    ap.add_argument("--before", default=None, help="JSON eval prima")
    ap.add_argument("--after", default=None, help="JSON eval dopo")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    if args.before and args.after:
        try:
            comparison = wl.compare_reports(
                _load_json(args.before), _load_json(args.after))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"errore lettura report: {exc}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps(comparison, indent=2, ensure_ascii=False))
        else:
            print(wl.format_comparison(comparison))
        return 0
    rows = wl.summarize_results(args.results_dir)
    if args.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        return 0
    print("| File | Modello | Passati | Loop |")
    print("|---|---|---|---|")
    for row in rows:
        print(f"| {row['file']} | {row['model']} | "
              f"{row['passed']}/{row['total']} | {row['loops_detected']} |")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help"):
        print(HELP, end="")
        return 0
    cmd, rest = args[0], args[1:]
    if cmd == "doctor":
        return _cmd_doctor(rest)
    if cmd == "report":
        return _cmd_report(rest)
    module_path = HANDLERS.get(cmd)
    if not module_path:
        print(f"comando sconosciuto: {cmd}\n\n{HELP}", file=sys.stderr)
        return 2
    module = importlib.import_module(module_path)
    return int(module.main(rest) or 0)


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
