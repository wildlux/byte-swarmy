#!/usr/bin/env python3
"""run_eval.py — eval suite interna (Fase A, mini-SWE-bench).

Carica i casi da evals/cases.json e produce un report per asse e per
granularità. Due modalità:

  --dry-run  (default): valida i casi e stampa il riepilogo (zero LLM).
  --live     : esegue i casi col worker (richiede temperatura verificata).

Uso:
    .venv/bin/python tools/run_eval.py                 # dry-run
    .venv/bin/python tools/run_eval.py --json         # dry-run JSON
    .venv/bin/python tools/run_eval.py --live         # solo temperatura verificata
    .venv/bin/python tools/run_eval.py --live --model-key worker_coder_big

Il `--live` NON è una misura finché non gira: rifiuta l'avvio se la
temperatura non è verificata (`0 < temperatura <= 60 °C` riletta live, con
picco; non serve `fan_verified.json`, RPM attestati o misura fresca) e
rilegge la temperatura prima di OGNI caso, interrompendo se supera 60 °C.
I risultati sono veri solo se prodotti da un worker reale: non esiste
modalità che generi `passed=True` sintetico.

Il file scritto (`data/state/eval_live_results.json`, gitignored) è nel
formato accettato da `tools/eval_by_slot.py --results`: `source: "live"`,
evidenza termica e un record per caso con `expected_marker`. I 2 casi
gate/chiarimento sono elencati in `excluded_cases`: pass@1 non si applica.

Ogni caso ha: id, title, description, axis (asse radar), granularity
(small/medium/large), refs, expected_marker o expected_fail/expected_clarify.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CASES = ROOT / "evals" / "cases.json"


def _cases_path(args=None) -> Path:
    p = getattr(args, "cases", None)
    return Path(p) if p else CASES


def _utc_now_iso() -> str:
    """Timestamp UTC ISO-8601 per confrontare inizio/fine e tempi run."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def prepare_eval_fixtures(project_root: Path | None = None) -> dict:
    """Ripristina fixture minime per casi eval (idempotente)."""
    root = Path(project_root) if project_root else (ROOT / "project")
    root.mkdir(parents=True, exist_ok=True)
    utils = root / "utils"
    utils.mkdir(parents=True, exist_ok=True)
    (utils / "__init__.py").touch(exist_ok=True)

    greet = utils / "greet.py"
    greet.write_text('def greet(name):\n    return f"Hello, {name}!"\n', encoding="utf-8")

    # Reset SEMPRE: un run precedente può aver lasciato "delete" o altro
    # placeholder, e la fixture deve partire da uno stato noto.
    math_py = utils / "math.py"
    math_py.write_text("# math utils\n", encoding="utf-8")

    # main.py è il target naturale di GUI/API. Un template con {{ ... }}
    # da 770 byte fa scattare la guardia anti-shrink e intrappola il worker
    # in un loop di write_file rifiutate. Baseline piccola e valida.
    main_py = root / "main.py"
    main_py.write_text("def main():\n    pass\n", encoding="utf-8")

    return {"project_root": str(root),
            "files": ["utils/greet.py", "utils/__init__.py", "main.py"]}


def prepare_case_workspace(case_id: str, base: Path | None = None) -> Path:
    """Crea un workspace pulito e isolato per un singolo caso eval.

    Ogni caso parte dalle stesse fixture: non eredita file generati dai case
    precedenti e non tocca ``project/`` (che può contenere lavoro utente).
    I cheat sheet ``GUI/refs`` sono copiati in sola lettura nel workspace,
    così ``list_refs``/``read_file`` funzionano come previsto.
    """
    safe_id = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(case_id)).strip("._")
    workspace = (Path(base) if base else EVAL_WORKSPACES) / (safe_id or "case")
    if workspace.exists():
        shutil.rmtree(workspace)
    workspace.mkdir(parents=True)
    prepare_eval_fixtures(workspace)

    if str(case_id) == "eval-slot-01":
        (workspace / "main.py").write_text(
            "# @@slot: greet\n\n"
            "def main():\n"
            "    pass\n\n"
            'if __name__ == "__main__":\n'
            "    main()\n",
            encoding="utf-8",
        )

    refs_src = ROOT / "GUI" / "refs"
    if refs_src.is_dir():
        shutil.copytree(refs_src, workspace / "GUI" / "refs")
    return workspace


DEFAULT_RESULTS = ROOT / "data" / "state" / "eval_live_results.json"
PROJECT_ROOT = ROOT / "project"
EVAL_WORKSPACES = ROOT / "data" / "state" / "eval_workspaces"
MAX_TEMP_C = 60.0
# Il sensore coretemp di questo modello oscilla di parecchi gradi in un
# secondo. La media riduce il rumore, ma il PICCO resta un freno duro:
# un solo campione sopra 60 °C blocca il run, anche se la media è bassa.
TEMP_SAMPLES = 5
TEMP_INTERVAL_S = 0.2
TEMP_POLICY = "media_con_picco_le_60"
# Pausa adattiva TRA i casi: se la CPU è calda dopo un caso, si attendono
# fino a 900 s che raffreddi. NON abbassa la soglia: il caso parte solo
# quando una nuova misura (media E picco) è di nuovo entro 60 °C.
COOLDOWN_MAX_S = 900.0
COOLDOWN_POLL_S = 10.0
VALID_AXES = {
    "Task GUI (creazione)", "Modifiche minime", "Refactoring mecc.",
    "Gate / verifica", "Fedeltà API", "Chiarimenti ambigui",
    "Architettura", "Memoria / contesto",
}
VALID_GRAN = {"small", "medium", "large"}


class GateError(RuntimeError):
    """Gate termico non valido: il run live non deve nemmeno iniziare."""


def load_cases(path: Path = CASES) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("cases.json deve essere una lista")
    return data


def validate_cases(cases: list[dict], *, strict: bool = True) -> list[str]:
    errors = []
    ids = set()
    for i, c in enumerate(cases):
        for key in ("id", "title", "description", "axis", "granularity"):
            if key not in c:
                errors.append(f"caso #{i}: manca '{key}'")
        cid = c.get("id")
        if cid in ids:
            errors.append(f"caso #{i}: id duplicato '{cid}'")
        ids.add(cid)
        if c.get("granularity") not in VALID_GRAN:
            errors.append(f"{cid}: granularity sconosciuta")
        if strict and c.get("axis") not in VALID_AXES:
            errors.append(f"{cid}: axis sconosciuto '{c.get('axis')}'")
    if strict and len(cases) < 12:
        errors.append(f"servono >=12 casi, trovati {len(cases)}")
    return errors


def summarize(cases: list[dict]) -> dict:
    by_axis = defaultdict(int)
    by_gran = defaultdict(int)
    for c in cases:
        by_axis[c["axis"]] += 1
        by_gran[c["granularity"]] += 1
    return {
        "total": len(cases),
        "by_axis": dict(by_axis),
        "by_granularity": dict(by_gran),
    }


def _sample_temp(temp_fn=None) -> float:
    """Temperatura CPU live. `temp_fn` serve solo ai test offline."""
    if temp_fn is not None:
        return float(temp_fn())
    from tools import blocker_probe as bp
    return float(bp.read_cpu_temp_c()[0])


def sample_thermal(temp_fn=None, *, samples: int = TEMP_SAMPLES,
                   interval: float = TEMP_INTERVAL_S, sleep_fn=None) -> dict:
    """Campiona la CPU più volte: media per il rumore, picco per la sicurezza.

    `temp_fn` e `sleep_fn` servono solo ai test offline: con i sensori reali
    vengono usati `blocker_probe.read_cpu_temp_c` e `time.sleep`.
    """
    n = max(1, int(samples))
    values = []
    for i in range(n):
        values.append(float(_sample_temp(temp_fn)))
        if i + 1 < n and interval > 0:
            (sleep_fn or time.sleep)(interval)
    return {
        "temp_c": round(sum(values) / len(values), 1),
        "temp_max_c": round(max(values), 1),
        "temp_samples": [round(v, 1) for v in values],
        "temp_policy": TEMP_POLICY,
    }


def thermal_ok(sample: dict) -> bool:
    """Gate stretto: media E picco devono stare in (0, 60]."""
    return (0.0 < float(sample["temp_c"]) <= MAX_TEMP_C
            and 0.0 < float(sample["temp_max_c"]) <= MAX_TEMP_C)


def wait_for_thermal(case_id: str, temp_fn=None, *,
                     samples: int = TEMP_SAMPLES,
                     interval: float = TEMP_INTERVAL_S,
                     sleep_fn=None,
                     max_wait_s: float = COOLDOWN_MAX_S,
                     poll_s: float = COOLDOWN_POLL_S) -> tuple[dict, float, list[dict]]:
    """Attende il raffreddamento prima di un caso, senza alleggerire il gate.

    Ritorna `(sample, secondi_attesi, observations)`. Se il tempo è esaurito
    ritorna l'ultimo campione caldo: il chiamante interrompe e il reporter lo
    rifiuta. `observations` registra i campioni caldi scartati (evidenza),
    senza cambiare gate/abort. `sleep_fn` serve solo ai test offline.
    """
    waited = 0.0
    poll = max(0.0, float(poll_s))
    limit = max(0.0, float(max_wait_s))
    observations: list[dict] = []
    while True:
        sample = sample_thermal(temp_fn, samples=samples, interval=interval,
                                sleep_fn=sleep_fn)
        if thermal_ok(sample):
            return sample, waited, observations
        # Campione caldo: registra evidenza (anche se poi esauriamo il tempo).
        observations.append({
            "case_id": case_id,
            "waited_s": round(waited, 3),
            "temp_c": sample.get("temp_c"),
            "temp_max_c": sample.get("temp_max_c"),
        })
        if limit <= 0 or poll <= 0 or waited >= limit:
            return sample, waited, observations
        print(f"[termico] {case_id}: media {sample['temp_c']:.1f} °C, "
              f"picco {sample['temp_max_c']:.1f} °C → attesa {poll:.0f}s "
              f"({waited:.0f}/{limit:.0f}s)", file=sys.stderr, flush=True)
        (sleep_fn or time.sleep)(poll)
        waited += poll


def require_gate(fan_file: Path | None = None, temp_fn=None, *,
                 samples: int = TEMP_SAMPLES, interval: float = TEMP_INTERVAL_S,
                 sleep_fn=None) -> dict:
    """Rifiuta il run se la temperatura non è dentro il gate.

    La verifica live controlla **solo la temperatura**: media e picco devono
    stare in `(0, 60 °C]`. Non viene richiesto un gate salvato, una misura
    fresca o un'attestazione di giri ventola. La temperatura NON viene presa
    dal gate file, ma riletta dai sensori live con media + picco.
    """
    from tools import blocker_probe as bp
    path = fan_file or bp.FAN_FILE
    stored = bp.read_stored_fan(path)  # informativo: NON blocca su RPM/freschezza
    sample = sample_thermal(temp_fn, samples=samples, interval=interval,
                            sleep_fn=sleep_fn)
    if not thermal_ok(sample):
        raise GateError(
            f"temperatura live media {sample['temp_c']:.1f} °C, "
            f"picco {sample['temp_max_c']:.1f} °C fuori dal gate "
            f"(0 < media e picco <= {MAX_TEMP_C:.0f})")
    try:
        informational_fan_rpm = int(stored.get("fan_rpm") or 0)
    except (TypeError, ValueError):
        informational_fan_rpm = 0
    return {
        "fan_rpm": informational_fan_rpm,  # informativo, non verificato
        "fan_rpm_checked": False,
        "temp_c": sample["temp_c"],
        "temp_max_c": sample["temp_max_c"],
        "temp_samples": sample["temp_samples"],
        "temp_policy": TEMP_POLICY,
        "gate_measured_at": stored.get("measured_at"),
        "gate_sources": {},
        "gate_file": str(path),
    }


def verify_case(case: dict, worker, result: str,
                project_root: Path = PROJECT_ROOT) -> dict:
    """Verdetto deterministico del caso: marker nei file toccati dal worker.

    `passed=True` richiede: nessun prefisso ERROR, marker presente nei file
    .py scritti e nessun retry interno del worker (`last_attempts <= 1`).
    Nessun LLM viene interrogato qui.
    """
    marker = str(case.get("expected_marker") or "")
    touched = getattr(getattr(worker, "tools", None), "touched_python", {}) or {}
    text_parts: list[str] = []
    for _rel, full in touched.items():
        path = Path(full)
        if not path.is_file():
            continue
        try:
            text_parts.append(path.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
    marker_found = bool(marker) and any(marker in text for text in text_parts)
    result_text = str(result)
    error = result_text[:300] if result_text.startswith("ERROR") else None
    attempts = int(getattr(worker, "last_attempts", 1) or 1)
    return {
        "passed": bool(marker_found and not error and attempts <= 1),
        "output_lines": sum(len(t.splitlines()) for t in text_parts),
        "marker": marker,
        "marker_found": marker_found,
        "attempts": attempts,
        "error": error,
    }


def run_live(cases: list[dict], gate: dict, worker_factory,
             temp_fn=None, out_path: Path = DEFAULT_RESULTS,
             project_root: Path = PROJECT_ROOT, *,
             model_key: str | None = None,
             num_ctx: int | None = None,
             samples: int = TEMP_SAMPLES, interval: float = TEMP_INTERVAL_S,
             sleep_fn=None, cooldown_max_s: float = COOLDOWN_MAX_S,
             cooldown_poll_s: float = COOLDOWN_POLL_S) -> dict:
    """Esegue i casi con un factory iniettato e scrive i risultati live.

    Il worker viene creato per caso (memoria isolata). Prima di OGNI caso
    vengono campionati 5 valori: la media guida la misura, ma un solo picco
    sopra 60 °C blocca il caso. Se la macchina è calda, il runner ATTENDE
    (al massimo `cooldown_max_s`) e ricampiona: la soglia non cambia mai.
    Solo con tempo esaurito il run viene interrotto e marcato `aborted`
    con `temp_c` pari al picco, così `eval_by_slot.py` lo rifiuta.
    Nessun esito viene mai sintetizzato.
    """
    from tools.eval_by_slot import classify

    if not thermal_ok({
        "temp_c": gate.get("temp_c", 0),
        "temp_max_c": gate.get("temp_max_c", gate.get("temp_c", 0)),
    }):
        raise GateError("temperatura iniziale fuori dal gate")

    run_started_at = _utc_now_iso()
    run_started_mono = time.monotonic()
    marker_cases = [c for c in cases if c.get("expected_marker")]
    excluded = [{"case_id": c["id"],
                 "reason": "nessun expected_marker: pass@1 non applicabile"}
                for c in cases if not c.get("expected_marker")]
    records: list[dict] = []
    means: list[float] = [float(gate["temp_c"])]
    worst = float(gate.get("temp_max_c", gate["temp_c"]))
    observed_max = float(gate.get("temp_max_c", gate["temp_c"]))
    cooldown_observations: list[dict] = []
    aborted = False
    abort_reason: str | None = None
    last_sample: dict | None = None
    cooldown_total = 0.0

    for case in marker_cases:
        case_started_at = _utc_now_iso()
        case_started_mono = time.monotonic()
        sample, waited, observations = wait_for_thermal(
            case["id"], temp_fn, samples=samples, interval=interval,
            sleep_fn=sleep_fn, max_wait_s=cooldown_max_s, poll_s=cooldown_poll_s)
        cooldown_total += waited
        cooldown_observations.extend(observations)
        for obs in observations:
            try:
                observed_max = max(observed_max, float(obs.get("temp_max_c") or 0.0))
            except Exception:
                pass
        last_sample = sample
        means.append(sample["temp_c"])
        worst = max(worst, sample["temp_max_c"])
        observed_max = max(observed_max, float(sample.get("temp_max_c") or 0.0))
        if not thermal_ok(sample):
            aborted = True
            abort_reason = (
                f"temperatura media {sample['temp_c']:.1f} °C, "
                f"picco {sample['temp_max_c']:.1f} °C prima del caso {case['id']}"
                f" (attesa raffreddamento esaurita: {waited:.0f}s)")
            break
        verdict = {
            "case_id": case["id"],
            "slot_kind": classify(case),
            "axis": case.get("axis"),
            "granularity": case.get("granularity"),
            "passed": False,
            "output_lines": 0,
            "marker": str(case.get("expected_marker") or ""),
            "marker_found": False,
            "attempts": 1,
            "error": None,
        }
        try:
            worker = worker_factory(case)
            verdict["workspace"] = str(
                getattr(getattr(worker, "tools", None), "project_root", "") or "")
            task = {
                "id": case["id"],
                "title": case.get("title", ""),
                "description": case.get("description", ""),
                "type": "implement",
                "source": "eval_live",
                "axis": case.get("axis"),
                "context": {"refs": list(case.get("refs") or [])},
            }
            result = worker.execute(task)
            verdict.update(verify_case(case, worker, result, project_root))
        except Exception as exc:  # un errore è un FALLIMENTO, mai un pass
            verdict["error"] = f"{type(exc).__name__}: {exc}"[:300]
        verdict.update({
            "started_at": case_started_at,
            "finished_at": _utc_now_iso(),
            "elapsed_s": round(time.monotonic() - case_started_mono, 3),
            "cooldown_waited_s": round(waited, 3),
        })
        records.append(verdict)

    thermal = dict(gate)
    # Se interrotto, esponi il PICCO come temp_c: il reporter lo rifiuta.
    thermal["temp_c"] = round(worst if aborted else sum(means) / len(means), 1)
    thermal["temp_max_c"] = round(worst, 1)
    thermal["temp_max_observed_c"] = round(observed_max, 1)
    thermal["temp_policy"] = TEMP_POLICY
    thermal["cooldown_waited_s"] = round(cooldown_total, 1)
    thermal["cooldown_max_s"] = COOLDOWN_MAX_S
    thermal["cooldown_observations"] = cooldown_observations
    if aborted and last_sample is not None:
        # L'evidenza deve mostrare i campioni CHE HANNO fatto scattare
        # l'interruzione, non quelli (freddi) del pre-flight.
        thermal["temp_samples"] = last_sample["temp_samples"]
        data_abort = {
            "temp_c": last_sample["temp_c"],
            "temp_max_c": last_sample["temp_max_c"],
        }
    else:
        data_abort = None
    run_finished_at = _utc_now_iso()
    run_elapsed_s = round(time.monotonic() - run_started_mono, 3)
    data = {
        "source": "live",
        "model_key": model_key,
        **({"num_ctx": int(num_ctx)} if num_ctx else {}),
        "started_at": run_started_at,
        "finished_at": run_finished_at,
        "elapsed_s": run_elapsed_s,
        "thermal": thermal,
        "records": records,
        "excluded_cases": excluded,
        "aborted": aborted,
        "abort_reason": abort_reason,
        "abort_thermal": data_abort,
        "total_cases": len(cases),
        "executed_cases": len(records),
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n",
                        encoding="utf-8")
    return data


def apply_num_ctx(config: dict, model_key: str, num_ctx: int) -> dict:
    """Override contesto per lo sweep C3 (0 = lascia la config invariata)."""
    if num_ctx:
        config.setdefault("models", {}).setdefault(model_key, {})["num_ctx"] = int(num_ctx)
    return config


def build_default_worker_factory(model_key: str = "worker_coder",
                                 num_ctx: int = 0):
    """Factory reale: importa CORE solo quando il gate è già stato superato."""
    def factory(case: dict):
        import logging
        from CORE.orchestrator import load_config
        from CORE.memory import AgentMemory
        from CORE.ollama_client import ModelClient
        from CORE.tools import ToolSet
        from CORE.worker import Worker

        config = load_config(str(ROOT / "CONFIG" / "config.toml"))
        apply_num_ctx(config, model_key, num_ctx)
        log = logging.getLogger("eval_live")
        workspace = prepare_case_workspace(case["id"])
        config["paths"]["project_root"] = str(workspace)
        config["paths"]["git_dir"] = str(workspace)
        log.info("[%s] workspace isolato: %s", case["id"], workspace)
        models = ModelClient(config, log)
        tools = ToolSet(config, log)
        agent_id = f"eval-{case['id']}"
        memory = AgentMemory(agent_id,
                             Path(config["paths"]["state_dir"]), models, log)
        return Worker(agent_id, model_key, tools, memory, models, log,
                      enable_test_generation=False)
    return factory


def _live_text(data: dict, out_path: Path) -> str:
    lines = [
        "Esecuzione LIVE — solo risultati prodotti da worker reale.",
        f"Gate: T media {data['thermal']['temp_c']:.1f} °C / "
        f"picco {data['thermal'].get('temp_max_c', data['thermal']['temp_c']):.1f} °C",
        f"Inizio run: {data.get('started_at', '—')}",
        f"Fine run: {data.get('finished_at', '—')}",
        f"Tempo totale: {float(data.get('elapsed_s', 0.0)):.1f}s",
        f"Raffreddamento tra casi: {data['thermal'].get('cooldown_waited_s', 0):.0f}s "
        f"attesi (max {data['thermal'].get('cooldown_max_s', 0):.0f}s, gate invariato)",
        f"Casi: {data['executed_cases']}/{data['total_cases']} con marker; "
        f"{len(data['excluded_cases'])} esclusi",
        "",
        "| Caso | Slot | pass@1 | Righe | Errore |",
        "|---|---|:-:|---:|---|",
    ]
    for row in data["records"]:
        err = (row.get("error") or "—").replace("|", "\\|")
        lines.append(f"| {row['case_id']} | {row['slot_kind']} | "
                     f"{'✅' if row['passed'] else '❌'} | "
                     f"{row['output_lines']} | {err} |")
    lines += ["", f"Risultati: {out_path}"]
    if data["aborted"]:
        lines += ["", f"⚠️ INTERROTTO: {data['abort_reason']}. "
                      "L'evidenza termica non è più valida: il reporter "
                      "rifiuterà questi risultati."]
    lines += ["", "Nessun verdetto Middle: serve il controllo dei task GUI "
                  "e il verdetto in RAG/DOCS/BENCH.md."]
    return "\n".join(lines)


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", default=True)
    parser.add_argument("--live", action="store_true",
                        help="esegue i casi col worker (richiede gate termico)")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--fan-file", type=Path,
                        help="gate legacy (informativo; solo temperatura verificata)")
    parser.add_argument("--results", type=Path, default=DEFAULT_RESULTS,
                        help="file JSON dei risultati live (gitignored)")
    parser.add_argument("--model-key", default="worker_coder",
                        help="modello dei worker (default: worker_coder)")
    parser.add_argument("--limit", type=int, default=0,
                        help="esegui solo i primi N casi (0=tutti)")
    parser.add_argument("--only-case", action="append", default=[],
                        help="esegui solo i case_id indicati (ripetibile)")
    parser.add_argument("--granularity", choices=["small", "medium", "large"],
                        help="filtra per granularità (debug più veloce)")
    parser.add_argument("--cases", type=Path, default=CASES,
                        help="file JSON casi (default: evals/cases.json)")
    parser.add_argument("--num-ctx", type=int, default=0,
                        help="override num_ctx del modello (0=config; sweep C3)")
    args = parser.parse_args(argv)

    cases = load_cases(args.cases)
    strict = Path(args.cases).resolve() == CASES.resolve()
    errors = validate_cases(cases, strict=strict)
    if not errors and args.only_case:
        wanted = set(args.only_case)
        cases = [c for c in cases if c.get("id") in wanted]
        if not cases:
            errors = [f"nessun case_id trovato: {sorted(wanted)}"]
    if not errors and args.granularity:
        cases = [c for c in cases if c.get("granularity") == args.granularity]
        if not cases:
            errors = [f"nessun caso con granularità {args.granularity}"]
    if not errors and args.limit and args.limit > 0:
        cases = cases[:args.limit]

    if args.live:
        if errors:
            print("ERRORI DI VALIDAZIONE: " + "; ".join(errors), file=sys.stderr)
            return 1
        if Path.cwd().resolve() != ROOT.resolve():
            print("RIFIUTO: --live va lanciato dalla radice del repository "
                  "(i path della config sono relativi).", file=sys.stderr)
            return 2
        try:
            gate = require_gate(args.fan_file)
        except GateError as exc:
            print(f"RIFIUTO: {exc}", file=sys.stderr)
            print("Procedura: RAG/DOCS/RPM_MEASUREMENT_PROCEDURE.md",
                  file=sys.stderr)
            return 2
        data = run_live(cases, gate,
                        build_default_worker_factory(args.model_key,
                                                     num_ctx=args.num_ctx),
                        out_path=args.results, model_key=args.model_key,
                        num_ctx=args.num_ctx)
        print(json.dumps(data, indent=2, ensure_ascii=False) if args.json
              else _live_text(data, args.results))
        return 3 if data["aborted"] else 0

    if args.json:
        print(json.dumps({"valid": not errors, "errors": errors,
                          "summary": summarize(cases)}, indent=2,
                         ensure_ascii=False))
    else:
        print(f"Eval suite: {len(cases)} casi")
        if errors:
            print("ERRORI DI VALIDAZIONE:")
            for e in errors:
                print(f"  - {e}")
        else:
            print("Validazione OK.")
        s = summarize(cases)
        print("\nPer asse:")
        for axis, n in sorted(s["by_axis"].items()):
            print(f"  {axis}: {n}")
        print("\nPer granularità:")
        for g, n in sorted(s["by_granularity"].items()):
            print(f"  {g}: {n}")
    return 1 if errors else 0


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
