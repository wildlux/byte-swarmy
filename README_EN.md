# BYTE-SWARMY

<p align="center"><a href="README_EN.md">English</a> · <a href="README.md">Italiano</a></p>

<p align="center">
  <img src="IMG/documentazione.jpeg" alt="BYTE-SWARMY — Local autonomous swarm" width="720">
</p>

<p align="center">
  <strong>Local multi-agent system for coding tasks. No cloud required.</strong>
</p>

<p align="center">
  <img alt="Version" src="https://img.shields.io/badge/version-0.3.34-blue">
  <img alt="License" src="https://img.shields.io/badge/license-MIT-green">
  <img alt="Python" src="https://img.shields.io/badge/python-3.11%2B-yellow">
  <img alt="Ollama" src="https://img.shields.io/badge/Ollama-local-orange">
  <img alt="GUI" src="https://img.shields.io/badge/GUI-PyQt6-41b883">
  <img alt="RAM" src="https://img.shields.io/badge/RAM-32%20GB%20(tested)-blue">
  <img alt="VRAM" src="https://img.shields.io/badge/VRAM-4%20GB%20GTX%201050-red">
  <img alt="Platform" src="https://img.shields.io/badge/platform-Linux-lightgrey">
  <img alt="Cloud" src="https://img.shields.io/badge/cloud-no-success">
  <img alt="Tests" src="https://img.shields.io/badge/tests-pytest-informational">
</p>

## In short

- Give it a task in text.
- ByteSwarmy splits it and tries to solve it locally.
- Uses **Ollama + Python** (no cloud).
- Checks results with tests/gates.

**Tested on:** Ubuntu 26.04 LTS · Intel i7-7700HQ · 32 GB RAM · NVIDIA GTX 1050 Mobile 4 GB VRAM + Intel HD 630
**Version:** 0.3.34 · **License:** MIT

> Full Italian README (more details): [README.md](README.md)

## How it works (simple)

1. You write a task.
2. The system decides how to handle it.
3. A worker executes it.
4. Checks verify the result.
5. State is saved (can resume later).

<p align="center">
  <img src="IMG/come_si_dividono_i_compiti.svg" alt="How tasks are split" width="980">
</p>

## Quick start

```bash
# 1) install Python dependencies
pip install -r requirements.txt

# 2) start Ollama (in another terminal)
ollama serve

# 3) start GUI
python3 byte_swarmy_gui_3_original.py
```

## Screenshots (GUI)

<p align="center">
  <img src="IMG/SCHERMATE/Schermata_20261227_011351.png" alt="ByteSwarmy GUI - screenshot 1" width="900">
</p>
<p align="center">
  <img src="IMG/SCHERMATE/Schermata_20261227_015707.png" alt="ByteSwarmy GUI - screenshot 2" width="900">
</p>
<p align="center">
  <img src="IMG/SCHERMATE/Schermata_20261227_022411.png" alt="ByteSwarmy GUI - screenshot 3" width="900">
</p>
<p align="center">
  <img src="IMG/SCHERMATE/Schermata_20261229_155916.png" alt="ByteSwarmy GUI - screenshot 4" width="900">
</p>
<p align="center">
  <img src="IMG/SCHERMATE/Schermata_20261230_022925.png" alt="ByteSwarmy GUI - screenshot 5" width="900">
</p>


## Project status (simple)

| Done ✅ | To do ⏳ |
|---|---|
| Local multi-agent system (Ollama + Python + SQLite/JSON) | More real autonomy (less manual intervention) |
| Desktop GUI with panels/logs/controls | Stabilize full Qt/headless suite (non-GUI batch is now more stable) |
| Worker with tools, security gates, sandbox, AST checks | Deeper observability (dispatch/recovery/error tracing) |
| Model routing + escalation router (known procedure → direct, ambiguous → small LLM, hard → large LLM) | Automatic recovery after errors/crashes (resume/retry) |
| Incremental fixes with gates + atomic commits | Targeted remaining security hardening (subprocess/file/network/secrets) |
| Updated screenshots/README with real hardware | Real agent end-to-end smoke + repeatable evals (3+ runs with evidence) |

> **Quick status (2026-12-30):** `ci_quick.sh` PASS ✅ · non-GUI batch 222 pass / 0 hang · estimated work autonomy ~68% (runtime e2e still to prove).

## Useful docs

- [Miglioramenti](RAG/DOCS/MIGLIORAMENTI.md) — improvements / technical roadmap
- [Implemented](RAG/DOCS/IMPLEMENTED.md) — implementation log
- [Bench](RAG/DOCS/BENCH.md) — benchmarks
- [Weight Lab](RAG/DOCS/WEIGHT_LAB.md) — QLoRA/GGUF

## Hardware note

The old docs had a typo/confusion: the tested machine has **32 GB RAM** and **4 GB VRAM** (GTX 1050 Mobile), not 4 GB RAM.
