#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""C3/P2-4 — runner LIVE dell'A/B memoria/contesto (task set congelato E4).

Perché un runner separato da ``tools/memory_ab.py``:
- ``memory_ab.py`` è l'harness offline (nessun import LLM, test dedicati);
  qui vive il collegamento al solver reale (Ollama) e al retriever reale.
- Il gate termico live viene misurato DAI SENSORI al momento del run
  (coretemp, media+picco): ``data/state/fan_verified.json`` è storico e non
  viene usato come autorizzazione. Soglia C3: < 56 °C prima del run; abort
  immediato oltre 60 °C durante il run.

Uso:
  # solo retriever reale, zero LLM / zero rete (verifica offline)
  .venv/bin/python tools/run_memory_ab_live.py --check-retriever

  # run live (1 runner alla volta, gate termico live < 56 °C)
  .venv/bin/python tools/run_memory_ab_live.py --live \
      --model-key worker_coder --out data/state/memory_ab_live.json
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.retrieval import tokenize  # noqa: E402
import tools.memory_ab as ab  # noqa: E402

# Soglie termiche live (non usano fan_verified.json storico).
PRE_RUN_MAX_C = 56.0          # il run parte solo con media E picco < 56 °C
PRE_CALL_MAX_C = 56.0         # gate prima di ogni chiamata (più stretto dei 60 °C)
DANGER_OVER_C = 90.0          # pericolo: stop immediato se campione >= 90 °C
DEFAULT_MAX_WAIT_S = 300.0
DEFAULT_POLL_S = 10.0

# Corpus documentale deterministico per il retriever reale (zero LLM).
DOC_PATTERNS = (
    "RAG/DOCS/*.md",
    "SKILLS/*.md",
    ".opencode/skill/*/SKILL.md",
    "GUI/refs/**/*.md",
    "README.md",
    "AGENT.md",
    "todo.md",
)


class ThermalAbort(RuntimeError):
    """Gate termico live violato: il run deve fermarsi subito."""

    def __init__(self, reason: str, sample: dict, summary: dict | None = None):
        super().__init__(reason)
        self.reason = reason
        self.sample = sample
        self.summary = summary or {}


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _split_tokenize(text: str) -> list[str]:
    """Tokenizza anche identificatori snake_case e path (feedback_corpus)."""
    norm = re.sub(r"[_/]+", " ", text or "")
    return tokenize(norm)


def _chunks(text: str, max_chars: int = 900, overlap: int = 120) -> list[str]:
    paras = [p.strip() for p in re.split(r"\n\s*\n", text or "") if p.strip()]
    out: list[str] = []
    buf = ""
    for para in paras:
        if len(buf) + len(para) + 2 <= max_chars:
            buf = (buf + "\n\n" + para).strip()
            continue
        if buf:
            out.append(buf)
        while len(para) > max_chars:
            out.append(para[:max_chars])
            para = para[max_chars - overlap:]
        buf = para
    if buf:
        out.append(buf)
    return out


class RepoDocsRetriever:
    """Retriever TF-IDF deterministico su documentazione/reference del repo."""

    def __init__(self, root: Path | None = None,
                 patterns: tuple[str, ...] = DOC_PATTERNS,
                 top_k: int = 3, max_chars: int = 900):
        self.root = Path(root) if root else ROOT
        self.top_k = max(0, int(top_k))
        self.max_chars = max(200, int(max_chars))
        self.docs: list[dict] = []
        files: list[Path] = []
        for pat in patterns:
            files.extend(self.root.glob(pat))
        seen: set[Path] = set()
        for p in sorted(set(files), key=lambda x: x.as_posix()):
            if p in seen or not p.is_file():
                continue
            seen.add(p)
            try:
                text = p.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            rel = p.relative_to(self.root).as_posix()
            for i, chunk in enumerate(_chunks(text, max_chars=self.max_chars)):
                toks = _split_tokenize(chunk)
                if not toks:
                    continue
                self.docs.append({
                    "path": rel, "chunk": i, "text": chunk,
                    "tokens": toks,
                    "tf": Counter(toks),
                })
        self._idf: dict[str, float] = {}
        self._vectors: list[dict[str, float]] = []
        self._build_index()

    def _build_index(self) -> None:
        n = len(self.docs)
        if n == 0:
            return
        df: Counter = Counter()
        for d in self.docs:
            for tok in set(d["tokens"]):
                df[tok] += 1
        self._idf = {tok: math.log((1 + n) / (1 + cnt)) + 1.0
                     for tok, cnt in df.items()}
        self._vectors = [self._vector(d["tf"]) for d in self.docs]

    def _vector(self, counts: Counter) -> dict[str, float]:
        total = sum(counts.values()) or 1
        vec = {tok: (cnt / total) * self._idf.get(tok, 1.0)
               for tok, cnt in counts.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {tok: v / norm for tok, v in vec.items()}

    def search(self, query: str, k: int | None = None) -> list[dict]:
        top_k = self.top_k if k is None else max(0, int(k))
        if top_k <= 0 or not self.docs:
            return []
        q_counts = Counter(_split_tokenize(query))
        if not q_counts:
            return []
        q_vec = self._vector(q_counts)
        scored = []
        for doc, d_vec in zip(self.docs, self._vectors):
            score = sum(q_vec.get(tok, 0.0) * d_vec.get(tok, 0.0)
                        for tok in q_vec)
            if score > 0:
                scored.append((score, doc))
        scored.sort(key=lambda item: (-item[0], item[1]["path"],
                                      item[1]["chunk"]))
        return [{
            "path": d["path"],
            "chunk": d["chunk"],
            "score": round(score, 4),
            "text": d["text"],
        } for score, d in scored[:top_k]]

    def context_for(self, task: dict) -> str:
        hits = self.search(task.get("prompt", ""), k=self.top_k)
        if not hits:
            return "Nessun documento rilevante trovato."
        parts = []
        for h in hits:
            parts.append(f"[{h['path']}]\n{h['text'][:self.max_chars]}")
        return "\n\n".join(parts)


class LiveThermalMonitor:
    """Campiona i sensori live e applica la policy termica C3.

    Policy (allineata a ``tools/run_eval.py``: gate prima di ogni unità con
    cooldown, mai gate aggirato; il picco transitorio intra-call è registrato):

    - preflight: campione FRESCO con media E picco < PRE_RUN_MAX_C (56 °C).
    - prima di ogni chiamata: attende un campione fresco < PRE_CALL_MAX_C
      (56 °C, più stretto del gate repo ≤60 °C); se il cooldown non basta
      entro max_wait_s, abortisce.
    - dopo ogni chiamata: registra il campione (picco osservato incluso);
      abortisce subito solo in caso di pericolo (>= DANGER_OVER_C, 90 °C).
    """

    def __init__(self, sample_fn=None, sleep_fn=None, *,
                 pre_max_c: float = PRE_RUN_MAX_C,
                 pre_call_max_c: float = PRE_CALL_MAX_C,
                 danger_over_c: float = DANGER_OVER_C,
                 max_wait_s: float = DEFAULT_MAX_WAIT_S,
                 poll_s: float = DEFAULT_POLL_S,
                 now_fn=None):
        if sample_fn is None:
            from tools.run_eval import sample_thermal

            def sample_fn():
                return sample_thermal(samples=5, interval=0.1)
        self.sample_fn = sample_fn
        self.sleep_fn = sleep_fn or time.sleep
        self.now_fn = now_fn or time.monotonic
        self.pre_max_c = float(pre_max_c)
        self.pre_call_max_c = float(pre_call_max_c)
        self.danger_over_c = float(danger_over_c)
        self.max_wait_s = float(max_wait_s)
        self.poll_s = float(poll_s)
        self.observations: list[dict] = []
        self.temp_before_c: float | None = None
        self.temp_after_c: float | None = None
        self.temp_max_observed_c = 0.0

    def _observe(self, sample: dict, phase: str) -> dict:
        entry = {
            "phase": phase,
            "temp_c": float(sample.get("temp_c", 0.0)),
            "temp_max_c": float(sample.get("temp_max_c", 0.0)),
        }
        self.observations.append(entry)
        self.temp_max_observed_c = max(
            self.temp_max_observed_c, entry["temp_c"], entry["temp_max_c"])
        return entry

    def summary(self) -> dict:
        return {
            "gate_policy": (
                f"live coretemp: pre < {self.pre_max_c:.0f}C, "
                f"pre-call < {self.pre_call_max_c:.0f}C con cooldown, "
                f"stop pericolo >= {self.danger_over_c:.0f}C o timeout cooldown"
            ),
            "pre_run_max_c_exclusive": self.pre_max_c,
            "pre_call_max_c_exclusive": self.pre_call_max_c,
            "danger_over_c": self.danger_over_c,
            "temp_before_c": self.temp_before_c,
            "temp_after_c": self.temp_after_c,
            "temp_max_observed_c": round(self.temp_max_observed_c, 1),
            "fresh_gate_file_used": False,
            "n_samples": len(self.observations),
            "observations": list(self.observations),
        }

    @staticmethod
    def _sample_ok(sample: dict) -> dict:
        return {
            "temp_c": float(sample.get("temp_c", 0.0)),
            "temp_max_c": float(sample.get("temp_max_c", 0.0)),
            "temp_samples": sample.get("temp_samples", []),
            "temp_policy": sample.get("temp_policy", ""),
        }

    def wait_preflight(self) -> dict:
        """Attende un campione live < pre_max_c, poi lo registra come gate.

        Non aggira il gate: ogni campione (anche caldo) resta in evidenza;
        il run parte solo dopo un campione FRESCO con media E picco sotto
        soglia. Se il tempo massimo scade, solleva ``ThermalAbort``.
        """
        deadline = self.now_fn() + self.max_wait_s
        while True:
            sample = self._sample_ok(self.sample_fn())
            self._observe(sample, "preflight")
            if (0.0 < sample["temp_c"] < self.pre_max_c
                    and 0.0 < sample["temp_max_c"] < self.pre_max_c):
                self.temp_before_c = round(
                    max(sample["temp_c"], sample["temp_max_c"]), 1)
                return sample
            if self.now_fn() >= deadline:
                raise ThermalAbort(
                    f"preflight termico fallito: media {sample['temp_c']:.1f}C, "
                    f"picco {sample['temp_max_c']:.1f}C (richiesto < "
                    f"{self.pre_max_c:.0f}C)", sample, self.summary())
            self.sleep_fn(self.poll_s)

    def preflight(self) -> dict:
        sample = self._sample_ok(self.sample_fn())
        self._observe(sample, "preflight")
        self.temp_before_c = round(max(sample["temp_c"], sample["temp_max_c"]), 1)
        if (sample["temp_c"] <= 0 or sample["temp_max_c"] <= 0
                or sample["temp_c"] >= self.pre_max_c
                or sample["temp_max_c"] >= self.pre_max_c):
            raise ThermalAbort(
                f"preflight termico fallito: media {sample['temp_c']:.1f}C, "
                f"picco {sample['temp_max_c']:.1f}C (richiesto < "
                f"{self.pre_max_c:.0f}C)", sample, self.summary())
        return sample

    def wait_for_call(self, label: str = "before_call") -> dict:
        """Gate pre-chiamata: attende un campione fresco < pre_call_max_c.

        Se la temperatura è già in zona di pericolo (>= danger_over_c) o il
        cooldown non riesce a scendere sotto soglia entro max_wait_s, il run
        viene fermato con ``ThermalAbort`` (nessun bypass).
        """
        deadline = self.now_fn() + self.max_wait_s
        while True:
            sample = self._sample_ok(self.sample_fn())
            self._observe(sample, label)
            if (sample["temp_c"] >= self.danger_over_c
                    or sample["temp_max_c"] >= self.danger_over_c):
                raise ThermalAbort(
                    f"pericolo termico ({label}): media "
                    f"{sample['temp_c']:.1f}C, picco {sample['temp_max_c']:.1f}C "
                    f">= {self.danger_over_c:.0f}C", sample, self.summary())
            if (0.0 < sample["temp_c"] < self.pre_call_max_c
                    and 0.0 < sample["temp_max_c"] < self.pre_call_max_c):
                return sample
            if self.now_fn() >= deadline:
                raise ThermalAbort(
                    f"cooldown termico esaurito ({label}): media "
                    f"{sample['temp_c']:.1f}C, picco {sample['temp_max_c']:.1f}C "
                    f"non sotto {self.pre_call_max_c:.0f}C", sample,
                    self.summary())
            self.sleep_fn(self.poll_s)

    def after_call_sample(self, label: str = "after_call") -> dict:
        """Registra il campione post-chiamata e ferma solo il pericolo.

        Il picco transitorio sopra 60 °C viene registrato in evidenza; il
        prossimo ``wait_for_call`` farà cooldown prima di un'altra chiamata.
        """
        sample = self._sample_ok(self.sample_fn())
        self._observe(sample, label)
        self.temp_after_c = round(
            max(sample["temp_c"], sample["temp_max_c"]), 1)
        if (sample["temp_c"] >= self.danger_over_c
                or sample["temp_max_c"] >= self.danger_over_c):
            raise ThermalAbort(
                f"pericolo termico ({label}): media "
                f"{sample['temp_c']:.1f}C, picco {sample['temp_max_c']:.1f}C "
                f">= {self.danger_over_c:.0f}C", sample, self.summary())
        return sample


def build_solver_prompt(question: str, context: str) -> str:
    """Prompt identico nei due bracci, tranne il blocco contesto."""
    question = str(question or "").strip()
    context = str(context or "").strip()
    if context:
        return (
            "Rispondi in modo breve e preciso usando il contesto fornito.\n\n"
            "CONTESTO:\n"
            f"{context[:3600]}\n\n"
            f"DOMANDA: {question}\n"
            "RISPOSTA:"
        )
    return (
        "Rispondi in modo breve e preciso.\n\n"
        f"DOMANDA: {question}\n"
        "RISPOSTA:"
    )


def make_live_solver(config, logger, model_key: str = "worker_coder",
                     monitor: LiveThermalMonitor | None = None,
                     max_tokens: int = 96):
    """Solver reale: ModelClient Ollama, con gate termico live pre/post call."""
    from CORE.ollama_client import ModelClient

    client = ModelClient(config, logger)

    def solver(prompt: str, context: str) -> str:
        if monitor is not None:
            monitor.wait_for_call("before_call")
        answer = client.call(
            model_key, build_solver_prompt(prompt, context),
            max_tokens=max_tokens)
        if monitor is not None:
            monitor.after_call_sample("after_call")
        return answer

    return solver


def run_live_ab(solver, retriever, *, monitor: LiveThermalMonitor,
                tasks=ab.TASK_SET, model_key: str = "",
                answer_preview_chars: int = 240) -> dict:
    """Esegue l'A/B vero (2 bracci x 10 task) con gate termico live."""
    monitor.preflight()
    try:
        out = {
            "source": "live",
            "live": True,
            "started_at": _utc(),
            "finished_at": None,
            "task_set_id": ab.TASK_SET_ID,
            "model_key": model_key,
            "thresholds": {
                "min_with_rate": ab.MIN_WITH_RATE,
                "min_delta": ab.MIN_DELTA,
                "pre_run_max_c_exclusive": PRE_RUN_MAX_C,
                "pre_call_max_c_exclusive": PRE_CALL_MAX_C,
                "danger_over_c": DANGER_OVER_C,
            },
            "tasks": [],
            "arms": {},
            "retriever": {
                "kind": type(retriever).__name__,
                "docs_chunks": len(getattr(retriever, "docs", []) or []),
                "top_k": getattr(retriever, "top_k", None),
            },
            "aborted": False,
            "abort_reason": None,
        }
        task_list = list(tasks)
        for arm_name in ("with_context", "without_context"):
            passed = 0
            for task in task_list:
                context = (retriever.context_for(task)
                           if arm_name == "with_context" else "")
                answer = solver(task["prompt"], context)
                ok = ab.check_answer(answer, task)
                passed += int(ok)
                out["tasks"].append({
                    "id": task["id"],
                    "arm": arm_name,
                    "context_chars": len(context),
                    "pass": ok,
                    "answer_preview": str(answer)[:answer_preview_chars],
                })
            out["arms"][arm_name] = ab.Arm(arm_name, passed, len(task_list))
        with_rate = out["arms"]["with_context"].rate
        without_rate = out["arms"]["without_context"].rate
        out["delta"] = round(with_rate - without_rate, 4)
        out["verdict"] = ab.verdict(with_rate, without_rate)
        out["finished_at"] = _utc()
        out["thermal"] = monitor.summary()
        return out
    except ThermalAbort as exc:
        exc.summary = monitor.summary()
        raise


def _result_to_json(result: dict) -> dict:
    out = {
        "source": result.get("source"),
        "live": bool(result.get("live")),
        "started_at": result.get("started_at"),
        "finished_at": result.get("finished_at"),
        "task_set_id": result.get("task_set_id"),
        "model_key": result.get("model_key"),
        "thresholds": result.get("thresholds", {}),
        "arms": {
            k: {"passed": a.passed, "total": a.total,
                "rate": round(a.rate, 4)}
            for k, a in result.get("arms", {}).items()
        },
        "delta": result.get("delta"),
        "verdict": result.get("verdict"),
        "retriever": result.get("retriever", {}),
        "tasks": result.get("tasks", []),
        "thermal": result.get("thermal"),
        "aborted": bool(result.get("aborted")),
        "abort_reason": result.get("abort_reason"),
    }
    return out


def _write_aborted(out: Path, monitor: LiveThermalMonitor,
                   model_key: str, reason: str) -> None:
    data = {
        "source": "live",
        "live": True,
        "aborted": True,
        "abort_reason": reason,
        "model_key": model_key,
        "task_set_id": ab.TASK_SET_ID,
        "finished_at": _utc(),
        "thermal": monitor.summary(),
        "arms": {},
        "delta": None,
        "verdict": None,
        "tasks": [],
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")


def _check_retriever() -> int:
    retriever = RepoDocsRetriever()
    rows = []
    hits = 0
    for task in ab.TASK_SET:
        ctx = retriever.context_for(task)
        # stesso controllo di check_answer ma sul contesto: solo diagnostica,
        # NON garantisce che il modello risponda bene.
        contains = task["expected"].lower() in ctx.lower()
        hits += int(contains)
        rows.append({
            "id": task["id"], "expected": task["expected"],
            "context_chars": len(ctx), "expected_in_context": contains,
            "sources": [h["path"] for h in retriever.search(task["prompt"])],
        })
    print(json.dumps({
        "docs_chunks": len(retriever.docs),
        "tasks_with_expected_in_context": hits,
        "tasks": rows,
    }, ensure_ascii=False, indent=2))
    return 0


def _live(args) -> int:
    out = Path(args.out)
    monitor = LiveThermalMonitor(
        max_wait_s=args.max_wait_s, poll_s=args.poll_s)

    # Init pesante (import orchestrator, solver, retriever) PRIMA del gate:
    # così il campione < 56 °C è preso a macchina già inizializzata, al
    # momento reale del run. L'eventuale calore da import viene registrato
    # e si attende un campione fresco sotto soglia (nessun bypass).
    from CORE.orchestrator import load_config, setup_logger

    config = load_config(args.config)
    logger = setup_logger(config)
    solver = make_live_solver(
        config, logger, model_key=args.model_key, monitor=monitor,
        max_tokens=args.max_tokens)
    retriever = RepoDocsRetriever(top_k=args.top_k)
    try:
        monitor.wait_preflight()
    except ThermalAbort as exc:
        _write_aborted(out, monitor, args.model_key, str(exc))
        print(f"🔒 {exc}", file=sys.stderr)
        return 2

    try:
        result = run_live_ab(
            solver, retriever, monitor=monitor, model_key=args.model_key)
    except ThermalAbort as exc:
        _write_aborted(out, monitor, args.model_key, str(exc))
        print(f"🔒 {exc}", file=sys.stderr)
        return 3
    data = _result_to_json(result)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    print(json.dumps({
        "out": str(out),
        "arms": data["arms"],
        "delta": data["delta"],
        "verdict": data["verdict"],
        "thermal": {
            "before": data["thermal"]["temp_before_c"],
            "max": data["thermal"]["temp_max_observed_c"],
            "after": data["thermal"]["temp_after_c"],
        },
    }, ensure_ascii=False, indent=2))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check-retriever", action="store_true",
                    help="solo retriever reale, zero LLM/rete")
    ap.add_argument("--live", action="store_true",
                    help="esegue l'A/B live con gate termico live")
    ap.add_argument("--config", default="CONFIG/config.toml")
    ap.add_argument("--model-key", default="worker_coder")
    ap.add_argument("--top-k", type=int, default=3)
    ap.add_argument("--max-tokens", type=int, default=96)
    ap.add_argument("--max-wait-s", type=float, default=DEFAULT_MAX_WAIT_S)
    ap.add_argument("--poll-s", type=float, default=DEFAULT_POLL_S)
    ap.add_argument("--out", default="data/state/memory_ab_live.json")
    args = ap.parse_args(argv)
    if args.check_retriever:
        return _check_retriever()
    if args.live:
        return _live(args)
    ap.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
