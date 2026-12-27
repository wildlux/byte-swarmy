#!/usr/bin/env python3
"""run_agent_battery.py — batteria deterministica offline per tool/agente.

Zero LLM, zero rete esterna: esegue i casi dichiarati in
``evals/agent_battery_cases.json`` dentro sandbox temporanei isolati
(``project/`` + ``state/`` usa-e-getta), chiama il tool con gli argomenti del
caso e verifica marker/risultati/effetti collaterali in modo dichiarativo.

Uso:
    .venv/bin/python tools/run_agent_battery.py            # tabella + exit
    .venv/bin/python tools/run_agent_battery.py --json     # report JSON
    .venv/bin/python tools/run_agent_battery.py --cases evals/agent_battery_cases.json

Exit code: 0 tutti verdi, 1 almeno un caso fallito, 2 manifest non valido.

Nota: è un gate di regressione per i nuovi tool dell'agente, NON una misura
D2/D4 (vedi skill eval-slice: non promuovere una slice a benchmark ufficiale).
"""
from __future__ import annotations

import argparse
import json
import logging
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DEFAULT_CASES = ROOT / "evals" / "agent_battery_cases.json"

# Tool esercitabili dalla batteria (i nuovi tool dell'agente + base storica).
BATTERY_TOOLS = frozenset({
    "edit_file", "edit_multi", "edit_range", "patch_code",
    "plan_read", "plan_update", "diagnose_file", "web_fetch",
    "run_bash", "run_bash_bg", "bash_status", "bash_stop",
    "read_file", "restore_snapshot",
})

EXPECT_KEYS = frozenset({
    "result_contains", "result_not_contains", "result_startswith",
    "result_equals", "files_equal", "files_contains", "files_exist",
    "files_absent", "state_contains",
})


def _logger() -> logging.Logger:
    log = logging.getLogger("agent-battery")
    log.propagate = False
    if not log.handlers:
        log.addHandler(logging.NullHandler())
    return log


def _base_config(project: Path, state: Path) -> dict:
    return {
        "paths": {
            "project_root": str(project),
            "state_dir": str(state),
        },
        "routing": {
            "max_file_size_readable": 200_000,
            "max_file_size_write": 2_000_000,
            "timeout_bash": 10,
        },
        "security": {
            "enabled": True,
            "allowed_commands": ["python", "ls", "cat", "pytest"],
            "blocked_patterns": [],
            "max_bash_timeout": 30,
            "max_output_chars": 5_000,
            "max_file_size_write": 200_000,
            "max_file_size_bytes": 2_000_000,
            "max_memory_mb": 256,
        },
        "git": {"auto_commit": False},
    }


def _merge_cfg(base: dict, override: dict | None) -> dict:
    """Merge ricorsivo di override nel dizionario base (in place)."""
    if not isinstance(override, dict):
        return base
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _merge_cfg(base[key], value)
        else:
            base[key] = value
    return base


def load_battery(path: Path = DEFAULT_CASES) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("manifest batteria: atteso oggetto JSON")
    return data


def _validate_step(cid: str, step, j: int) -> list[str]:
    if not isinstance(step, dict):
        return [f"{cid}: step #{j} non oggetto"]
    errors: list[str] = []
    tool = step.get("tool")
    if tool not in BATTERY_TOOLS:
        errors.append(f"{cid}: tool sconosciuto '{tool}'")
    if "args" in step and not isinstance(step["args"], list):
        errors.append(f"{cid}: 'args' deve essere una lista")
    if "kwargs" in step and not isinstance(step["kwargs"], dict):
        errors.append(f"{cid}: 'kwargs' deve essere un oggetto")
    expect = step.get("expect")
    if expect is not None:
        if not isinstance(expect, dict):
            errors.append(f"{cid}: 'expect' deve essere un oggetto")
        else:
            for key in expect:
                if key not in EXPECT_KEYS:
                    errors.append(f"{cid}: expect sconosciuto '{key}'")
    return errors


def _validate_case(i: int, case, seen: set[str]) -> list[str]:
    if not isinstance(case, dict):
        return [f"caso #{i}: atteso oggetto"]
    errors: list[str] = []
    cid = case.get("id")
    if not isinstance(cid, str) or not cid.strip():
        errors.append(f"caso #{i}: manca 'id'")
    elif cid in seen:
        errors.append(f"{cid}: id duplicato")
    else:
        seen.add(cid)
    if not isinstance(case.get("title"), str) or not case["title"].strip():
        errors.append(f"{cid or i}: manca 'title'")
    steps = case.get("steps")
    if steps is not None:
        if not isinstance(steps, list) or not steps:
            errors.append(f"{cid}: 'steps' deve essere una lista non vuota")
            return errors
    else:
        steps = [case]
    for j, step in enumerate(steps):
        errors.extend(_validate_step(str(cid or i), step, j))
    if "expect" in case and "steps" in case:
        errors.append(f"{cid}: usa 'expect' sul caso o sui singoli step, non entrambi")
    return errors


def validate_battery(data: dict) -> list[str]:
    """Validazione deterministica del manifest; ritorna lista errori."""
    if not isinstance(data, dict):
        return ["manifest: atteso oggetto JSON"]
    cases = data.get("cases")
    if not isinstance(cases, list) or not cases:
        return ["manifest: 'cases' deve essere una lista non vuota"]
    seen: set[str] = set()
    errors: list[str] = []
    for i, case in enumerate(cases):
        errors.extend(_validate_case(i, case, seen))
    return errors


def _subst(value, captures: dict):
    """Sostituisce i placeholder {nome} con i valori catturati."""
    if isinstance(value, str):
        out = value
        for name, repl in captures.items():
            out = out.replace("{" + name + "}", str(repl))
        return out
    if isinstance(value, list):
        return [_subst(v, captures) for v in value]
    if isinstance(value, dict):
        return {k: _subst(v, captures) for k, v in value.items()}
    return value


def _rel_safe(base: Path, rel: str) -> Path:
    p = (base / str(rel)).resolve()
    if p != base.resolve() and base.resolve() not in p.parents:
        raise ValueError(f"path fuori sandbox: {rel}")
    return p


def _contains(actual: str, needle: str) -> bool:
    if isinstance(needle, list):
        return all(str(x) in actual for x in needle)
    return str(needle) in actual


def _check_result(expect: dict, res: str) -> list[str]:
    errors: list[str] = []
    for needle in expect.get("result_contains", []) or []:
        if str(needle) not in res:
            errors.append(f"result manca {needle!r}")
    for needle in expect.get("result_not_contains", []) or []:
        if str(needle) in res:
            errors.append(f"result contiene vietato {needle!r}")
    start = expect.get("result_startswith")
    if start is not None and not res.startswith(str(start)):
        errors.append(f"result non inizia con {start!r}")
    equals = expect.get("result_equals")
    if equals is not None and res != str(equals):
        errors.append(f"result diverso da {equals!r}")
    return errors


def _safe_read(base: Path, rel: str, label: str, errors: list[str]) -> str | None:
    try:
        p = _rel_safe(base, rel)
    except ValueError as exc:
        errors.append(str(exc))
        return None
    if not p.exists():
        errors.append(f"{label} mancante: {rel}")
        return None
    return p.read_text(encoding="utf-8", errors="replace")


def _check_files(expect: dict, project: Path, state: Path) -> list[str]:
    errors: list[str] = []
    for rel, expected in (expect.get("files_equal") or {}).items():
        text = _safe_read(project, rel, "file", errors)
        if text is not None and text != str(expected):
            errors.append(f"contenuto diverso: {rel}")
    for rel, needles in (expect.get("files_contains") or {}).items():
        text = _safe_read(project, rel, "file", errors)
        if text is not None and not _contains(text, needles):
            errors.append(f"{rel}: manca {needles!r}")
    for rel in expect.get("files_exist", []) or []:
        try:
            p = _rel_safe(project, rel)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        if not p.exists():
            errors.append(f"file non creato: {rel}")
    for rel in expect.get("files_absent", []) or []:
        try:
            p = _rel_safe(project, rel)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        if p.exists():
            errors.append(f"file inatteso: {rel}")
    for rel, needles in (expect.get("state_contains") or {}).items():
        text = _safe_read(state, rel, "state file", errors)
        if text is not None and not _contains(text, needles):
            errors.append(f"state/{rel}: manca {needles!r}")
    return errors


def _check_expect(expect: dict | None, result: str, project: Path,
                  state: Path) -> list[str]:
    if not expect:
        return []
    return (_check_result(expect, str(result or ""))
            + _check_files(expect, project, state))


def _setup_sandbox(case: dict, project: Path, state: Path) -> None:
    setup = case.get("setup") or {}
    if not isinstance(setup, dict):
        return
    for rel in setup.get("dirs", []) or []:
        _rel_safe(project, rel).mkdir(parents=True, exist_ok=True)
    for rel, content in (setup.get("files") or {}).items():
        p = _rel_safe(project, rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(str(content), encoding="utf-8")


def _cleanup_bg(tools) -> None:
    """Best-effort: ferma eventuali processi background rimasti del caso."""
    procs = getattr(tools, "_bg_processes", None) or {}
    for item in list(procs.values()):
        proc = item.get("proc")
        try:
            if proc is not None and proc.poll() is None:
                import os
                import signal
                os.killpg(proc.pid, signal.SIGKILL)
        except Exception:
            pass
        try:
            fh = item.get("fh")
            if fh is not None:
                fh.close()
        except Exception:
            pass


def run_case(case: dict) -> dict:
    """Esegue un singolo caso in sandbox temporaneo e ritorna l'esito."""
    from CORE.tools import ToolSet

    cid = str(case.get("id") or "?")
    title = str(case.get("title") or "")
    errors: list[str] = []
    tmp = Path(tempfile.mkdtemp(prefix="agent-battery-"))
    project = tmp / "project"
    state = tmp / "state"
    project.mkdir(parents=True, exist_ok=True)
    state.mkdir(parents=True, exist_ok=True)
    tools = None
    steps = case.get("steps") or [case]
    captures: dict[str, str] = {}
    try:
        _setup_sandbox(case, project, state)
        cfg = _merge_cfg(_base_config(project, state), case.get("config"))
        tools = ToolSet(cfg, _logger())
        for idx, step in enumerate(steps):
            tool = str(step.get("tool") or "")
            if tool not in BATTERY_TOOLS:
                errors.append(f"step #{idx}: tool sconosciuto '{tool}'")
                break
            args = _subst(list(step.get("args") or []), captures)
            kwargs = _subst(dict(step.get("kwargs") or {}), captures)
            expect = _subst(step.get("expect") or {}, captures)
            try:
                res = getattr(tools, tool)(*args, **kwargs)
            except Exception as exc:  # il tool non deve mai far crashare
                errors.append(f"step #{idx} {tool}: eccezione {type(exc).__name__}: {exc}")
                break
            res_str = res if isinstance(res, str) else str(res)
            for name, pattern in (step.get("capture") or {}).items():
                m = re.search(str(pattern), res_str)
                if not m:
                    errors.append(f"step #{idx} {tool}: capture '{name}' non trovata")
                else:
                    captures[str(name)] = m.group(0)
            errors.extend(f"step #{idx} {tool}: {e}"
                          for e in _check_expect(expect, res_str, project, state))
            if errors:
                break
    except Exception as exc:
        errors.append(f"setup/run: {type(exc).__name__}: {exc}")
    finally:
        if tools is not None:
            _cleanup_bg(tools)
        shutil.rmtree(tmp, ignore_errors=True)
    return {
        "id": cid,
        "title": title,
        "ok": not errors,
        "steps": len(steps),
        "errors": errors,
    }


def run_battery(cases_path: Path = DEFAULT_CASES) -> dict:
    path = Path(cases_path)
    data = load_battery(path)
    errors = validate_battery(data)
    if errors:
        raise ValueError("; ".join(errors))
    results = [run_case(c) for c in data["cases"]]
    passed = sum(1 for r in results if r["ok"])
    return {
        "battery": str(data.get("battery") or "agent-tools"),
        "source": str(path),
        "total": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "ok": passed == len(results),
        "cases": results,
    }


def format_report(report: dict) -> str:
    status = "VERDE" if report.get("ok") else "ROSSO"
    lines = [f"AGENT BATTERY [{status}] {report['passed']}/{report['total']} passati"]
    for row in report["cases"]:
        mark = "PASS" if row["ok"] else "FAIL"
        lines.append(f"  {mark} {row['id']:<14} {row['title']}")
        for err in row.get("errors", []):
            lines.append(f"       - {err}")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true",
                        help="stampa solo il report JSON")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES,
                        help="manifest JSON dei casi (default: evals/agent_battery_cases.json)")
    args = parser.parse_args(argv)
    try:
        report = run_battery(args.cases)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"ERROR: manifest batteria non valido: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_report(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
