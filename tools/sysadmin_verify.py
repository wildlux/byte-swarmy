#!/usr/bin/env python3
"""Esegue verify_command deterministico per i case sysadmin in un workspace."""
import argparse
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "evals" / "sysadmin_cases.json"
WS = ROOT / "data" / "state" / "eval_workspaces"


def load_cases():
    return {c["id"]: c for c in json.loads(CASES.read_text())}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True, help="case id (es. sys-fix-01)")
    ap.add_argument("--workdir", help="workspace dir (default: data/state/eval_workspaces/<case>)")
    ap.add_argument("--timeout", type=int, default=30)
    args = ap.parse_args()

    cases = load_cases()
    case = cases.get(args.case)
    if not case:
        print(f"UNKNOWN_CASE {args.case}")
        return 2
    cmd = (case.get("verify_command") or "").strip()
    if not cmd:
        print(f"NO_VERIFY_COMMAND {args.case}")
        return 2
    if len(cmd) > 500 or any(x in cmd for x in ("\n", "\r", "`")):
        print(f"UNSAFE_VERIFY_COMMAND {args.case}")
        return 2
    workdir = Path(args.workdir) if args.workdir else (WS / args.case)
    if not workdir.exists():
        print(f"MISSING_WORKDIR {workdir}")
        return 2

    r = subprocess.run(
        ["bash", "-lc", cmd], cwd=str(workdir), text=True,
        capture_output=True, timeout=args.timeout,
    )
    out = (r.stdout or "") + (("\n" + r.stderr) if r.stderr else "")
    ok = r.returncode == 0
    print(f"CASE {args.case}")
    print(f"WORKDIR {workdir}")
    print(f"RC {r.returncode}")
    print(f"OK {ok}")
    print("OUTPUT_START")
    print(out.rstrip())
    print("OUTPUT_END")
    return 0 if ok else 1


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
