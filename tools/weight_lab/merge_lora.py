#!/usr/bin/env python3
"""Unisce l'adapter LoRA al checkpoint base e salva un checkpoint HF merged.

Gli import pesanti (torch/peft/transformers) avvengono dentro main().
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE import weight_lab as wl  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workspace", default=None,
                    help="cartella laboratorio (default: $BYTE_SWARMY_WEIGHT_LAB "
                         "o state/weight_lab)")
    ap.add_argument("--base", default=None,
                    help="checkpoint HF base (default: <workspace>/models/...)")
    ap.add_argument("--adapter", default=None,
                    help="adapter LoRA (default: <workspace>/lora_adapter)")
    ap.add_argument("--out", default=None,
                    help="checkpoint merged (default: <workspace>/models/...-edit)")
    ap.add_argument("--cpu", action="store_true")
    args = ap.parse_args(argv)
    paths = wl.lab_paths(args.workspace)
    args.base = str(args.base or paths["base_model"])
    args.adapter = str(args.adapter or paths["adapter"])
    args.out = str(args.out or paths["merged_model"])
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer
    device = "cpu" if args.cpu or not torch.cuda.is_available() else "cuda"
    dtype = torch.float16 if device == "cuda" else torch.float32
    print(f"merge su {device} dtype={dtype}", flush=True)
    base = AutoModelForCausalLM.from_pretrained(
        args.base, torch_dtype=dtype, low_cpu_mem_usage=True,
        device_map={"": 0} if device == "cuda" else None,
        local_files_only=True,
    )
    model = PeftModel.from_pretrained(base, args.adapter)
    model = model.merge_and_unload()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(out, safe_serialization=True)
    AutoTokenizer.from_pretrained(
        args.base, local_files_only=True).save_pretrained(out)
    print(f"merged salvato in {out}", flush=True)
    return 0


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
