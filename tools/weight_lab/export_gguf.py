#!/usr/bin/env python3
"""Converte un checkpoint HF in GGUF Q4_K_M e lo registra come NUOVO tag Ollama.

Passi: convert_hf_to_gguf.py (f16) -> llama-quantize (Q4_K_M) ->
Modelfile derivato dal tag base (solo la riga FROM cambia) -> ollama create.
Guardia: rifiuta di usare come target il tag base e non sovrascrive un tag
esistente senza `--force`.
"""

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE import weight_lab as wl  # noqa: E402


def modelfile_from_base(base_text: str, q4_path: Path) -> str:
    """Sostituisce la prima riga FROM del Modelfile base con `q4_path`."""
    new_text, count = re.subn(
        r"(?m)^FROM\s+.*$", f"FROM {q4_path}", base_text or "", count=1)
    if count == 0:
        raise ValueError("Modelfile base senza riga FROM")
    return new_text


def ensure_safe_target(tag: str, base_tag: str, existing_tags=(),
                       force: bool = False) -> None:
    """Blocca target vuoto, tag base o tag gia' esistente senza force."""
    target = (tag or "").strip()
    if not target:
        raise ValueError("tag target vuoto")
    if target == (base_tag or "").strip():
        raise ValueError(
            f"il tag target '{target}' coincide col modello originale: "
            "scegli un nuovo tag")
    if not force and target in set(existing_tags or ()):
        raise RuntimeError(
            f"il tag '{target}' esiste gia': usa --force per sostituirlo")


def build_commands(python_exe, converter, src, f16_gguf, quantize_bin,
                   q4_gguf, quant, modelfile, tag, ollama_bin="ollama"):
    """Ritorna le 3 liste di comandi (senza shell) per export + registrazione."""
    return [
        [str(python_exe), str(converter), str(src),
         "--outfile", str(f16_gguf), "--outtype", "f16"],
        [str(quantize_bin), str(f16_gguf), str(q4_gguf), str(quant)],
        [str(ollama_bin), "create", str(tag), "-f", str(modelfile)],
    ]


def _run_command(cmd: list, runner=None):
    if runner is not None:
        return runner(cmd)
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=1800, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"comando fallito {cmd[0]}: {exc}") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()[-800:]
        raise RuntimeError(
            f"comando fallito (exit {result.returncode}): {cmd[0]}\n{detail}")
    return result


def _modelfile_base(args, base_tag: str, ollama_bin: str) -> str:
    if args.modelfile_base:
        return Path(args.modelfile_base).read_text(encoding="utf-8")
    result = _run_command(
        [ollama_bin, "show", base_tag, "--modelfile"])
    text = result.stdout or ""
    if not text.strip():
        raise RuntimeError(
            f"impossibile leggere il Modelfile di '{base_tag}' da Ollama")
    return text


def _parse_args(argv):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workspace", default=None)
    ap.add_argument("--src", default=None,
                    help="checkpoint HF merged da convertire "
                         "(default: <workspace>/models/Qwen2.5-1.5B-Instruct-edit)")
    ap.add_argument("--name", default="qwen2.5-1.5b-edit")
    ap.add_argument("--tag", default="qwen2.5:1.5b-edit")
    ap.add_argument("--base-tag", default="qwen2.5:1.5b")
    ap.add_argument("--modelfile-base", default=None,
                    help="file Modelfile base (altrimenti `ollama show --modelfile`)")
    ap.add_argument("--python", default=None,
                    help="python col pacchetto gguf/transformers per il convertitore")
    ap.add_argument("--converter", default=None,
                    help="path a convert_hf_to_gguf.py")
    ap.add_argument("--quantize-bin", default=None,
                    help="binario llama-quantize (default: PATH)")
    ap.add_argument("--quant", default="Q4_K_M")
    ap.add_argument("--ollama-bin", default="ollama")
    ap.add_argument("--force", action="store_true",
                    help="consenti di sostituire un tag target gia' esistente")
    ap.add_argument("--dry-run", action="store_true")
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    paths = wl.lab_paths(args.workspace)
    if args.python:
        python_exe = args.python
    elif paths["venv_python"].exists():
        python_exe = str(paths["venv_python"])
    else:
        python_exe = sys.executable
    converter = Path(args.converter) if args.converter else (
        paths["llama_cpp"] / "convert_hf_to_gguf.py")
    quantize_bin = (args.quantize_bin or shutil.which("llama-quantize")
                    or "llama-quantize")
    src = Path(args.src) if args.src else paths["merged_model"]
    f16_gguf = paths["gguf_dir"] / f"{args.name}-f16.gguf"
    q4_gguf = paths["gguf_dir"] / f"{args.name}-{args.quant.lower()}.gguf"
    modelfile = paths["ollama_dir"] / f"Modelfile.{args.name}"
    ollama_bin = args.ollama_bin

    base_text = _modelfile_base(args, args.base_tag, ollama_bin)
    new_modelfile = modelfile_from_base(base_text, q4_gguf)
    existing = [] if args.dry_run else wl.ollama_tags(ollama_bin)
    ensure_safe_target(args.tag, args.base_tag, existing, force=args.force)
    cmds = build_commands(
        python_exe, converter, src, f16_gguf, quantize_bin, q4_gguf,
        args.quant, modelfile, args.tag, ollama_bin=ollama_bin)
    if args.dry_run:
        print(f"Modelfile target: {modelfile}")
        for cmd in cmds:
            print("DRY-RUN:", " ".join(str(x) for x in cmd))
        return 0
    if not src.exists():
        raise FileNotFoundError(f"checkpoint HF non trovato: {src}")
    paths["gguf_dir"].mkdir(parents=True, exist_ok=True)
    paths["ollama_dir"].mkdir(parents=True, exist_ok=True)
    modelfile.write_text(new_modelfile, encoding="utf-8")
    for cmd in cmds:
        _run_command(cmd)
    print(f"CREATED {args.tag} from {q4_gguf}")
    return 0


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
