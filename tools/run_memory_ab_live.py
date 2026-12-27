#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""C3/P2-4 — runner LIVE dell'A/B memoria/contesto (task set congelato E4).

Perché un runner separato da ``tools/memory_ab.py``:
- ``memory_ab.py`` è l'harness offline (nessun import LLM, test dedicati);
  qui vive il collegamento al solver reale (Ollama) e al retriever reale.
- Il gate termico live viene misurato DAI SENSORI al momento del run
  (coretemp, media+picco): ``data/state/fan_verified.json`` è storico e non
  viene usato come autorizzazione. Soglia C3: < 56 °C prima del run e prima
  di ogni chiamata (cooldown se caldo), stop su timeout o pericolo >= 90 °C;
  i picchi transitori post-call sono registrati in evidenza.
- Checkpoint atomico dopo ogni chiamata: ``--resume`` riprende un run
  parziale dallo stesso ``--out`` (stesso task_set_id/model_key), senza
  ripetere le chiamate già completate. Ogni sessione rifà il gate termico
  fresco < 56 °C.

Uso:
  # solo retriever reale, zero LLM / zero rete (verifica offline)
  .venv/bin/python tools/run_memory_ab_live.py --check-retriever

  # run live (1 runner alla volta, gate termico live < 56 °C)
  .venv/bin/python tools/run_memory_ab_live.py --live \
      --model-key worker_coder --out data/state/memory_ab_live.json

  # riprendere un run parziale (stessi task/modello, gate fresco)
  .venv/bin/python tools/run_memory_ab_live.py --live --resume \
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
        self.state_saved = False


class CheckpointError(ValueError):
    """Checkpoint assente/illeggibile o incompatibile con il run richiesto."""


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


ARM_NAMES = ("with_context", "without_context")


def _atomic_write_json(path: Path, data: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    tmp.replace(path)


def _task_pairs(task_list: list[dict]) -> list[tuple[str, dict]]:
    return [(arm, task) for arm in ARM_NAMES for task in task_list]


def _key(arm: str, task_id: str) -> tuple[str, str]:
    return (arm, task_id)


def _ordered_records(completed: dict[tuple[str, str], dict],
                     pairs: list[tuple[str, dict]]) -> list[dict]:
    out = []
    for arm, task in pairs:
        rec = completed.get(_key(arm, task["id"]))
        if rec is not None:
            out.append(dict(rec))
    return out


def _arms_json(records: list[dict],
               task_list: list[dict]) -> tuple[dict, float, float]:
    total = len(task_list)
    out = {}
    rates = {}
    for arm in ARM_NAMES:
        passed = sum(1 for r in records
                     if r.get("arm") == arm and r.get("pass"))
        rate = (passed / total) if total else 0.0
        rates[arm] = rate
        out[arm] = {
            "passed": passed,
            "total": total,
            "rate": round(rate, 4),
        }
    return out, rates["with_context"], rates["without_context"]


def _load_resume_state(path: Path, model_key: str,
                       task_list: list[dict]) -> dict:
    """Carica un checkpoint live; CheckpointError se non valido/incompatibile."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CheckpointError(
            f"checkpoint illeggibile/non JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise CheckpointError("checkpoint non valido: oggetto JSON atteso")
    if data.get("source") != "live" or not data.get("live"):
        raise CheckpointError("checkpoint non valido: non è un run live")
    if data.get("task_set_id") != ab.TASK_SET_ID:
        raise CheckpointError("checkpoint incompatibile: task_set_id diverso")
    if data.get("model_key") != model_key:
        raise CheckpointError("checkpoint incompatibile: model_key diverso")
    valid_arms = set(ARM_NAMES)
    valid_ids = {t["id"] for t in task_list}
    raw_tasks = data.get("tasks") or []
    if not isinstance(raw_tasks, list):
        raise CheckpointError("checkpoint non valido: tasks non è una lista")
    records = []
    seen = set()
    for rec in raw_tasks:
        if not isinstance(rec, dict):
            raise CheckpointError(
                "checkpoint non valido: record task non oggetto")
        arm = rec.get("arm")
        tid = rec.get("id")
        if arm not in valid_arms or tid not in valid_ids:
            raise CheckpointError(
                f"checkpoint incompatibile: task/arm sconosciuto {arm}:{tid}")
        if "pass" not in rec:
            continue
        key = (arm, tid)
        if key in seen:
            continue
        seen.add(key)
        try:
            ctx_chars = int(rec.get("context_chars", 0) or 0)
        except (TypeError, ValueError):
            ctx_chars = 0
        records.append({
            "id": tid,
            "arm": arm,
            "context_chars": ctx_chars,
            "pass": bool(rec.get("pass")),
            "answer_preview": str(rec.get("answer_preview", "")),
        })
    raw_sessions = data.get("sessions")
    sessions = list(raw_sessions) if isinstance(raw_sessions, list) else []
    if (sessions and isinstance(sessions[-1], dict)
            and sessions[-1].get("in_progress")):
        sessions[-1] = dict(sessions[-1])
        sessions[-1]["in_progress"] = False
        sessions[-1]["interrupted"] = True
    return {
        "records": records,
        "started_at": data.get("started_at"),
        "sessions": sessions,
    }


def _state_json(base: dict, task_list: list[dict],
                pairs: list[tuple[str, dict]],
                completed: dict[tuple[str, str], dict],
                monitor: LiveThermalMonitor, session_entry: dict, *,
                finished_at: str | None, aborted: bool = False,
                abort_reason: str | None = None,
                in_progress: bool = False) -> dict:
    records = _ordered_records(completed, pairs)
    arms, with_rate, without_rate = _arms_json(records, task_list)
    complete = (not aborted and not in_progress and bool(pairs)
                and len(records) == len(pairs))
    return {
        "source": base["source"],
        "live": True,
        "started_at": base["started_at"],
        "finished_at": finished_at,
        "task_set_id": base["task_set_id"],
        "model_key": base["model_key"],
        "thresholds": dict(base["thresholds"]),
        "arms": arms,
        "delta": round(with_rate - without_rate, 4) if complete else None,
        "verdict": ab.verdict(with_rate, without_rate) if complete else None,
        "retriever": dict(base["retriever"]),
        "tasks": records,
        "thermal": monitor.summary(),
        "sessions": list(base["sessions"]) + [dict(session_entry)],
        "aborted": bool(aborted),
        "abort_reason": abort_reason,
        "partial": not complete,
        "complete": complete,
        "in_progress": bool(in_progress),
        "completed_calls": len(records),
        "total_calls": len(pairs),
    }


def run_live_ab(solver, retriever, *, monitor: LiveThermalMonitor,
                tasks=ab.TASK_SET, model_key: str = "",
                answer_preview_chars: int = 240,
                state_path: Path | str | None = None,
                resume: bool = False) -> dict:
    """Esegue l'A/B vero (2 bracci x 10 task) con gate termico live.

    Con ``state_path`` scrive uno stato parziale atomico dopo ogni chiamata;
    ``resume=True`` ricarica i task già completati dallo stesso file (stesso
    task_set_id/model_key) e salta quelle chiamate. Ogni invocazione rifà
    comunque il preflight termico fresco.
    """
    task_list = list(tasks)
    pairs = _task_pairs(task_list)
    monitor.preflight()
    state_file = Path(state_path) if state_path is not None else None
    completed: dict[tuple[str, str], dict] = {}
    started_at = _utc()
    sessions_prev: list[dict] = []
    if resume and state_file is not None and state_file.exists():
        prev = _load_resume_state(state_file, model_key, task_list)
        for rec in prev["records"]:
            completed[_key(rec["arm"], rec["id"])] = rec
        if prev["started_at"]:
            started_at = str(prev["started_at"])
        sessions_prev = list(prev["sessions"])
    base = {
        "source": "live",
        "started_at": started_at,
        "task_set_id": ab.TASK_SET_ID,
        "model_key": model_key,
        "thresholds": {
            "min_with_rate": ab.MIN_WITH_RATE,
            "min_delta": ab.MIN_DELTA,
            "pre_run_max_c_exclusive": PRE_RUN_MAX_C,
            "pre_call_max_c_exclusive": PRE_CALL_MAX_C,
            "danger_over_c": DANGER_OVER_C,
        },
        "retriever": {
            "kind": type(retriever).__name__,
            "docs_chunks": len(getattr(retriever, "docs", []) or []),
            "top_k": getattr(retriever, "top_k", None),
        },
        "sessions": sessions_prev,
    }
    completed_before = len(completed)
    new_calls = 0
    session_entry = {
        "started_at": _utc(),
        "finished_at": None,
        "completed_before": completed_before,
        "completed_after": completed_before,
        "new_calls": 0,
        "aborted": False,
        "abort_reason": None,
        "in_progress": True,
        "thermal": None,
    }

    def snapshot(*, finished_at=None, aborted=False, abort_reason=None,
                 in_progress=False) -> dict:
        session_entry.update({
            "finished_at": finished_at,
            "completed_after": len(completed),
            "new_calls": new_calls,
            "aborted": bool(aborted),
            "abort_reason": abort_reason,
            "in_progress": bool(in_progress),
            "thermal": monitor.summary(),
        })
        data = _state_json(
            base, task_list, pairs, completed, monitor, session_entry,
            finished_at=finished_at, aborted=aborted,
            abort_reason=abort_reason, in_progress=in_progress)
        if state_file is not None:
            _atomic_write_json(state_file, data)
        return data

    snapshot(in_progress=True)
    try:
        for arm, task in pairs:
            key = _key(arm, task["id"])
            if key in completed:
                continue
            context = (retriever.context_for(task)
                       if arm == "with_context" else "")
            answer = solver(task["prompt"], context)
            ok = ab.check_answer(answer, task)
            completed[key] = {
                "id": task["id"],
                "arm": arm,
                "context_chars": len(context),
                "pass": ok,
                "answer_preview": str(answer)[:answer_preview_chars],
            }
            new_calls += 1
            snapshot(in_progress=True)
        final_state = snapshot(finished_at=_utc(), in_progress=False)
        out = dict(final_state)
        out["arms"] = {
            arm: ab.Arm(arm, final_state["arms"][arm]["passed"],
                        final_state["arms"][arm]["total"])
            for arm in ARM_NAMES
        }
        return out
    except ThermalAbort as exc:
        exc.summary = monitor.summary()
        snapshot(finished_at=_utc(), aborted=True,
                 abort_reason=str(exc), in_progress=False)
        exc.state_saved = state_file is not None
        raise


def _result_to_json(result: dict) -> dict:
    arms = {}
    for k, a in result.get("arms", {}).items():
        if isinstance(a, dict):
            arms[k] = {
                "passed": int(a.get("passed", 0)),
                "total": int(a.get("total", 0)),
                "rate": round(float(a.get("rate", 0.0)), 4),
            }
        else:
            arms[k] = {"passed": a.passed, "total": a.total,
                       "rate": round(a.rate, 4)}
    out = {
        "source": result.get("source"),
        "live": bool(result.get("live")),
        "started_at": result.get("started_at"),
        "finished_at": result.get("finished_at"),
        "task_set_id": result.get("task_set_id"),
        "model_key": result.get("model_key"),
        "thresholds": result.get("thresholds", {}),
        "arms": arms,
        "delta": result.get("delta"),
        "verdict": result.get("verdict"),
        "retriever": result.get("retriever", {}),
        "tasks": result.get("tasks", []),
        "thermal": result.get("thermal"),
        "sessions": result.get("sessions", []),
        "aborted": bool(result.get("aborted")),
        "abort_reason": result.get("abort_reason"),
        "partial": bool(result.get("partial", False)),
        "complete": bool(result.get("complete", False)),
        "in_progress": bool(result.get("in_progress", False)),
        "completed_calls": result.get("completed_calls"),
        "total_calls": result.get("total_calls"),
    }
    return out


def _write_aborted(out: Path, monitor: LiveThermalMonitor,
                   model_key: str, reason: str,
                   resume: bool = False) -> None:
    """Scrive un abort; con resume=True preserva i task del checkpoint."""
    if resume and out.exists():
        try:
            data = json.loads(out.read_text(encoding="utf-8"))
            if (isinstance(data, dict)
                    and data.get("source") == "live"
                    and data.get("task_set_id") == ab.TASK_SET_ID
                    and data.get("model_key") == model_key):
                tasks = data.get("tasks") if isinstance(data.get("tasks"), list) else []
                sessions = list(data.get("sessions") or [])
                if (sessions and isinstance(sessions[-1], dict)
                        and sessions[-1].get("in_progress")):
                    sessions[-1] = dict(sessions[-1])
                    sessions[-1]["in_progress"] = False
                    sessions[-1]["interrupted"] = True
                now = _utc()
                sessions.append({
                    "started_at": now, "finished_at": now,
                    "completed_before": len(tasks),
                    "completed_after": len(tasks), "new_calls": 0,
                    "aborted": True, "abort_reason": reason,
                    "in_progress": False, "thermal": monitor.summary(),
                })
                data["sessions"] = sessions
                data["thermal"] = monitor.summary()
                data["aborted"] = True
                data["abort_reason"] = reason
                data["finished_at"] = now
                data["partial"] = not bool(data.get("complete"))
                data["in_progress"] = False
                _atomic_write_json(out, data)
                return
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            pass
    now = _utc()
    data = {
        "source": "live",
        "live": True,
        "started_at": now,
        "aborted": True,
        "abort_reason": reason,
        "model_key": model_key,
        "task_set_id": ab.TASK_SET_ID,
        "finished_at": now,
        "thermal": monitor.summary(),
        "arms": {},
        "delta": None,
        "verdict": None,
        "tasks": [],
        "sessions": [{
            "started_at": now, "finished_at": now,
            "completed_before": 0, "completed_after": 0, "new_calls": 0,
            "aborted": True, "abort_reason": reason,
            "in_progress": False, "thermal": monitor.summary(),
        }],
        "partial": True,
        "complete": False,
        "in_progress": False,
        "completed_calls": 0,
        "total_calls": len(ab.TASK_SET) * 2,
    }
    _atomic_write_json(out, data)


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
    resume = bool(getattr(args, "resume", False))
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
        _write_aborted(out, monitor, args.model_key, str(exc),
                       resume=resume)
        print(f"🔒 {exc}", file=sys.stderr)
        return 2

    try:
        result = run_live_ab(
            solver, retriever, monitor=monitor, model_key=args.model_key,
            state_path=out, resume=resume)
    except CheckpointError as exc:
        print(f"❌ {exc}", file=sys.stderr)
        return 4
    except ThermalAbort as exc:
        if not exc.state_saved:
            _write_aborted(out, monitor, args.model_key, str(exc),
                           resume=resume)
        print(f"🔒 {exc}", file=sys.stderr)
        return 3
    data = _result_to_json(result)
    _atomic_write_json(out, data)
    print(json.dumps({
        "out": str(out),
        "arms": data["arms"],
        "delta": data["delta"],
        "verdict": data["verdict"],
        "complete": data.get("complete"),
        "completed_calls": data.get("completed_calls"),
        "total_calls": data.get("total_calls"),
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
    ap.add_argument("--resume", action="store_true",
                    help="riprende un run parziale da --out (stessi task/modello)")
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
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
