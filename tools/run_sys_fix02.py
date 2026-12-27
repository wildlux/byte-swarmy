#!/usr/bin/env python3
"""Runner live R1 `sys-fix-02` con verdetto semantico deterministico.

Perché esiste: il vecchio runner ad-hoc viveva in /tmp e dichiarava PASS
guardando solo il marker `daemon-reload`; così r17 (return senza
interpolazione) e r20 (`pass` + comando quotato) passavano il marker.
Qui il verdetto PASS richiede TUTTI questi controlli deterministici:
- marker `daemon-reload` presente nel file;
- `tools/semantic_check.py`: funzione richiesta, return reale, uso del
  parametro, niente stub `pass`/`...`/`return None`, niente righe quotate;
- runtime: import del file, chiamata `restart_and_check('nginx')` con i tre
  comandi interpolati e nessuna riga interamente quotata.

Uso:
  .venv/bin/python tools/run_sys_fix02.py --live --model-key worker_coder \
      --out /tmp/opencode/sys_fix02_run.json

Gate termico (come tools/run_eval.py): parte solo con media e picco
<= 60 °C, un runner live alla volta, abort se sopra soglia.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import logging
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import tools.semantic_check as sc  # noqa: E402

CASE = {
    "id": "sys-fix-02",
    "title": "Restart servizio con verifica",
    "description": (
        "Crea in main.py una funzione restart_and_check(service) che ritorna "
        "una stringa con comandi: systemctl daemon-reload, systemctl restart "
        "<service>, systemctl status <service> --no-pager."),
    "axis": "Remediation",
    "granularity": "small",
    "refs": ["systemd"],
    "expected_marker": "daemon-reload",
}
TASK = CASE["description"]
MARKER = CASE["expected_marker"]
FN_NAME = "restart_and_check"
TEST_SERVICE = "nginx"
MAX_TEMP_C = 60.0


def _quoted_lines(text: str) -> list[str]:
    bad = []
    for line in str(text).splitlines():
        s = line.strip()
        if len(s) >= 2 and s[0] in ("'", '"') and s[-1] == s[0]:
            bad.append(s)
    return bad


def runtime_check(path: Path, service: str = TEST_SERVICE) -> dict:
    """Importa il file e chiama la funzione: nessun LLM, solo il codice prodotto."""
    if not path.exists():
        return {"ok": False, "error": "main.py missing", "checks": {}}
    spec = importlib.util.spec_from_file_location(
        f"_r1_main_{time.time_ns()}", path)
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
        fn = getattr(mod, FN_NAME)
        out = fn(service)
    except Exception as e:  # noqa: BLE001 - il verdetto riporta l'errore reale
        return {"ok": False, "error": f"{type(e).__name__}: {e}", "checks": {}}
    text = str(out)
    checks = {
        "is_str": isinstance(out, str),
        "has_reload": "systemctl daemon-reload" in text,
        "has_restart": f"systemctl restart {service}" in text,
        "has_status": f"systemctl status {service}" in text,
        "no_quoted_line": not _quoted_lines(text),
    }
    return {"ok": all(checks.values()), "output": text[:500],
            "checks": checks}


def build_verdict(content: str, marker: str = MARKER,
                  runtime: dict | None = None) -> dict:
    """Verdetto PASS solo con marker + semantica + runtime tutti verdi."""
    semantic = sc.check_source(content, TASK, [marker], name="main.py")
    rt = runtime if runtime is not None else {"ok": False, "error": "not run"}
    marker_found = bool(marker and marker in content)
    return {
        "pass": bool(marker_found and semantic["ok"] and rt.get("ok")),
        "marker_found": marker_found,
        "semantic": semantic,
        "runtime": rt,
    }


def _load_heavy():
    """Import del motore solo quando il runner gira davvero."""
    import copy  # noqa: PLC0415
    from CORE.memory import AgentMemory  # noqa: PLC0415
    from CORE.ollama_client import ModelClient  # noqa: PLC0415
    from CORE.orchestrator import load_config  # noqa: PLC0415
    from CORE.tools import ToolSet  # noqa: PLC0415
    from CORE.worker import Worker  # noqa: PLC0415
    from tools.run_eval import sample_thermal  # noqa: PLC0415
    return copy, AgentMemory, ModelClient, load_config, ToolSet, Worker, sample_thermal


def run_case(args) -> int:
    (copy, AgentMemory, ModelClient, load_config, ToolSet, Worker,
     sample_thermal) = _load_heavy()

    log = logging.getLogger("sys-fix-02")
    log.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(name)s %(levelname)s %(message)s")
    sh = logging.StreamHandler(sys.stderr)
    sh.setFormatter(fmt)
    log.addHandler(sh)
    if args.log_file:
        Path(args.log_file).parent.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(args.log_file, encoding="utf-8")
        fh.setFormatter(fmt)
        log.addHandler(fh)

    ws = Path(args.workspace)
    if ws.exists() and not args.no_reset:
        shutil.rmtree(ws)
    (ws / "project").mkdir(parents=True, exist_ok=True)
    (ws / "state").mkdir(parents=True, exist_ok=True)

    cfg = copy.deepcopy(load_config(str(ROOT / "CONFIG" / "config.toml")))
    cfg["paths"]["project_root"] = str(ws / "project")
    cfg["paths"]["state_dir"] = str(ws / "state")
    cfg.setdefault("complexity_routing", {})["enabled"] = False

    thermal = sample_thermal()
    if thermal["temp_c"] > MAX_TEMP_C or thermal["temp_max_c"] > MAX_TEMP_C:
        print(json.dumps({"source": "live", "aborted": "thermal_gate",
                          "thermal": thermal}, ensure_ascii=False, indent=2))
        return 2

    tools = ToolSet(cfg, log)
    client = ModelClient(cfg, log)
    memory = AgentMemory("bench-coder", Path(cfg["paths"]["state_dir"]),
                         client, log)
    worker = Worker("bench-coder", args.model_key, tools, memory, client, log)

    t0 = time.time()
    try:
        result = worker.execute(dict(CASE))
    except Exception as e:  # noqa: BLE001 - evidenza del fallimento reale
        result = f"EXCEPTION: {type(e).__name__}: {e}"
    elapsed = time.time() - t0

    main_py = ws / "project" / "main.py"
    content = (main_py.read_text(encoding="utf-8", errors="ignore")
               if main_py.exists() else "")
    verdict = build_verdict(content, MARKER, runtime_check(main_py))
    out = {
        "source": "live",
        "case_id": CASE["id"],
        "model_key": args.model_key,
        "complexity_routing_enabled": False,
        "elapsed_s": round(elapsed, 2),
        "thermal": {**thermal, "after": sample_thermal()},
        "result_head": str(result)[:800],
        "main_exists": main_py.exists(),
        "main_head": content[:1200],
        **verdict,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n",
                              encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if verdict["pass"] else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--live", action="store_true",
                    help="esegue davvero il worker (obbligatorio: nessun dry-run)")
    ap.add_argument("--model-key", default="worker_coder")
    ap.add_argument("--workspace",
                    default="data/state/eval_workspaces/sys-fix-02")
    ap.add_argument("--out", default="data/state/sys_fix02_run.json")
    ap.add_argument("--log-file", default="")
    ap.add_argument("--no-reset", action="store_true",
                    help="non cancella il workspace esistente")
    args = ap.parse_args(argv)
    if not args.live:
        ap.error("serve --live: questo runner non ha dry-run")
    return run_case(args)


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
