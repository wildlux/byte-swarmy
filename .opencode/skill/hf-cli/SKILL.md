---
name: hf-cli
description: "Hugging Face Hub CLI (`hf`): download/upload, repo, cache, buckets, jobs, datasets/models/spaces. Usa per operazioni HF (sostituisce huggingface-cli)."
---

# hf-cli (Hugging Face)

## Regole

- Install: `curl -LsSf https://hf.co/cli/install.sh | bash -s`. Usa `hf` (non `huggingface-cli`).
- Help: `hf --help`; auth sotto `hf auth ...` (`login`, `whoami`, `token`).
- Core: `hf download REPO_ID [--type model|dataset|space] [--local-dir ...]`, `hf upload REPO_ID <path> [--type ...] [--private]`, `hf cp SRC DST`, `hf sync`.
- Repo/cache: `hf repos {list|create|delete|settings|branch|tag}`, `hf cache {list|prune|rm|verify}`.
- Dati/modelli: `hf datasets {list|info|card|parquet|sql}`, `hf models {list|info|card}`, `hf papers {search|read|info}`.
- Compute: `hf jobs {run|uv run|list|logs|cancel|scheduled ...}`, `hf endpoints ...`, `hf spaces ...`, `hf buckets ...`.
- Opzioni comuni: `--format json|table|quiet`, `-q`, `--revision`, `--type`. Token: preferire env `HF_TOKEN` (no `--token` in chiaro).
- Tip: `hf <cmd> --help` per opzioni reali; aggiorna con `hf update`.
