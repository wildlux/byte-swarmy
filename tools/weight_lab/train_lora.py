#!/usr/bin/env python3
"""QLoRA/LoRA training per Qwen2.5-1.5B-Instruct (GTX 1050 4GB / CPU fallback).

Gli import pesanti (torch/peft/transformers) avvengono dentro le funzioni di
training: `--help` e l'import del modulo restano possibili senza quelle deps.
"""

import argparse
import json
import math
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE import weight_lab as wl  # noqa: E402


class ChatJsonl:
    """Dataset JSONL di messaggi chat con labels solo sulla risposta."""
    def __init__(self, path: Path, tokenizer, max_len: int):
        self.rows = [
            json.loads(line)
            for line in Path(path).read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        self.tok = tokenizer
        self.max_len = max_len

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, idx):
        messages = self.rows[idx]["messages"]
        full_text = self.tok.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=False)
        prompt_text = self.tok.apply_chat_template(
            messages[:-1], tokenize=False, add_generation_prompt=True)
        full_ids = self.tok(full_text, add_special_tokens=False)["input_ids"]
        prompt_ids = self.tok(prompt_text, add_special_tokens=False)["input_ids"]
        n = min(len(full_ids), len(prompt_ids))
        while n > 0 and full_ids[:n] != prompt_ids[:n]:
            n -= 1
        labels = list(full_ids)
        for i in range(n):
            labels[i] = -100
        if len(full_ids) > self.max_len:
            full_ids = full_ids[: self.max_len]
            labels = labels[: self.max_len]
        return {"input_ids": full_ids, "labels": labels, "prompt_len": n}


def collate(batch, pad_id: int):
    import torch
    max_len = max(len(b["input_ids"]) for b in batch)
    ids, labels, attn = [], [], []
    for b in batch:
        pad = max_len - len(b["input_ids"])
        ids.append(b["input_ids"] + [pad_id] * pad)
        labels.append(b["labels"] + [-100] * pad)
        attn.append([1] * len(b["input_ids"]) + [0] * pad)
    return {
        "input_ids": torch.tensor(ids, dtype=torch.long),
        "labels": torch.tensor(labels, dtype=torch.long),
        "attention_mask": torch.tensor(attn, dtype=torch.long),
    }


def _build_parser():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workspace", default=None,
                    help="cartella laboratorio (default: $BYTE_SWARMY_WEIGHT_LAB "
                         "o state/weight_lab)")
    ap.add_argument("--model", default=None,
                    help="checkpoint HF base locale (default: <workspace>/models/...)")
    ap.add_argument("--data", default=None,
                    help="dataset JSONL (default: <workspace>/data/train.jsonl)")
    ap.add_argument("--out", default=None,
                    help="cartella adapter (default: <workspace>/lora_adapter)")
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--max-len", type=int, default=256)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--rank", type=int, default=16)
    ap.add_argument("--alpha", type=int, default=32)
    ap.add_argument("--grad-accum", type=int, default=2)
    ap.add_argument("--batch-size", type=int, default=1)
    ap.add_argument("--max-steps", type=int, default=0)
    ap.add_argument("--load-4bit", action="store_true",
                    help="usa bitsandbytes 4-bit (richiede GPU CUDA compatibile)")
    ap.add_argument("--cpu", action="store_true")
    ap.add_argument("--seed", type=int, default=42)
    return ap


def _prepare_model(args, device, dtype):
    from peft import (LoraConfig, get_peft_model,
                      prepare_model_for_kbit_training)
    from transformers import AutoModelForCausalLM
    load_kwargs = {
        "torch_dtype": dtype,
        "low_cpu_mem_usage": True,
        "trust_remote_code": False,
    }
    if args.load_4bit and device == "cuda":
        from transformers import BitsAndBytesConfig
        load_kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=dtype,
            bnb_4bit_use_double_quant=False,
        )
        load_kwargs["device_map"] = {"": 0}
        load_kwargs.pop("torch_dtype", None)
    else:
        load_kwargs["device_map"] = {"": 0} if device == "cuda" else None
    model = AutoModelForCausalLM.from_pretrained(
        args.model, local_files_only=True, **load_kwargs)
    model.config.use_cache = False
    if args.load_4bit and device == "cuda":
        model = prepare_model_for_kbit_training(
            model, use_gradient_checkpointing=True)
    else:
        for p in model.parameters():
            p.requires_grad = False
        if device == "cuda":
            model.gradient_checkpointing_enable(
                gradient_checkpointing_kwargs={"use_reentrant": False})
        model.enable_input_require_grads()
    if device == "cpu":
        model.to("cpu")
    lora = LoraConfig(
        r=args.rank,
        lora_alpha=args.alpha,
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=[
            "q_proj", "k_proj", "v_proj", "o_proj",
            "gate_proj", "up_proj", "down_proj",
        ],
    )
    return get_peft_model(model, lora)


def _run_epoch(epoch, args, model, loader, optimizer, scheduler,
               trainable, device, step, log, t0, total_steps):
    import torch
    model.train()
    running, micro = 0.0, 0
    optimizer.zero_grad(set_to_none=True)
    stop = False
    for i, batch in enumerate(loader, start=1):
        batch = {k: v.to(device) for k, v in batch.items()}
        outputs = model(**batch)
        loss = outputs.loss / args.grad_accum
        loss.backward()
        running += float(outputs.loss.detach().cpu())
        micro += 1
        if micro % args.grad_accum == 0 or i == len(loader):
            torch.nn.utils.clip_grad_norm_(trainable, 1.0)
            optimizer.step()
            scheduler.step()
            optimizer.zero_grad(set_to_none=True)
            step += 1
            avg = running / micro
            log.append({
                "step": step, "epoch": epoch, "loss": round(avg, 4),
                "elapsed_s": round(time.time() - t0, 1),
            })
            print(
                f"epoch={epoch} step={step}/{total_steps} loss={avg:.4f} "
                f"elapsed={time.time()-t0:.1f}s", flush=True)
            running, micro = 0.0, 0
            if args.max_steps and step >= args.max_steps:
                stop = True
                break
    return step, stop


def _train_loop(args, tok, dataset, total_steps):
    import torch
    from torch.utils.data import DataLoader
    from transformers import get_cosine_schedule_with_warmup
    device = "cpu" if args.cpu or not torch.cuda.is_available() else "cuda"
    dtype = torch.float16 if device == "cuda" else torch.float32
    model = _prepare_model(args, device, dtype)
    model.print_trainable_parameters()
    loader = DataLoader(
        dataset,
        batch_size=args.batch_size,
        shuffle=True,
        collate_fn=lambda b: collate(b, tok.pad_token_id),
        generator=torch.Generator().manual_seed(args.seed),
    )
    trainable = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(trainable, lr=args.lr, weight_decay=0.0)
    scheduler = get_cosine_schedule_with_warmup(
        optimizer,
        num_warmup_steps=max(1, total_steps // 10),
        num_training_steps=total_steps,
    )
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    log, t0, step, stop = [], time.time(), 0, False
    for epoch in range(1, args.epochs + 1):
        if stop:
            break
        step, stop = _run_epoch(
            epoch, args, model, loader, optimizer, scheduler,
            trainable, device, step, log, t0, total_steps)
        model.save_pretrained(out)
        tok.save_pretrained(out)
        print(f"adapter salvato in {out} (epoch {epoch})", flush=True)
    duration = round(time.time() - t0, 1)
    (out / "train_metrics.json").write_text(json.dumps({
        "args": vars(args),
        "device": device,
        "steps": log,
        "duration_s": duration,
    }, indent=2), encoding="utf-8")
    print(f"FINE training: {step} step in {duration}s -> {out}", flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    paths = wl.lab_paths(args.workspace)
    args.model = str(args.model or paths["base_model"])
    args.data = str(args.data or paths["dataset"])
    args.out = str(args.out or paths["adapter"])
    import torch
    from transformers import AutoTokenizer
    random.seed(args.seed)
    torch.manual_seed(args.seed)
    device = "cpu" if args.cpu or not torch.cuda.is_available() else "cuda"
    print(f"device={device} torch={torch.__version__} "
          f"cuda={torch.cuda.is_available()}", flush=True)
    if device == "cuda":
        print("gpu:", torch.cuda.get_device_name(0),
              "arch_list:", torch.cuda.get_arch_list(), flush=True)
    tok = AutoTokenizer.from_pretrained(args.model, local_files_only=True)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    dataset = ChatJsonl(Path(args.data), tok, args.max_len)
    print(f"esempi={len(dataset)}", flush=True)
    lengths = [len(dataset[i]["input_ids"]) for i in range(len(dataset))]
    print(f"token lengths: min={min(lengths)} max={max(lengths)} "
          f"media={sum(lengths)/len(lengths):.1f}", flush=True)
    steps_per_epoch = math.ceil(
        math.ceil(len(dataset) / args.batch_size) / args.grad_accum)
    total_steps = steps_per_epoch * args.epochs
    if args.max_steps:
        total_steps = min(total_steps, args.max_steps)
    return _train_loop(args, tok, dataset, total_steps)


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
