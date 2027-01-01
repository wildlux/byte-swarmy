#!/usr/bin/env python3
"""CLI guided per behavior profile (preview/apply/rollback)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE.behavior_profile import (  # noqa: E402
    apply_behavior_profile, get_behavior_profile, list_behavior_profiles,
    preview_behavior_diff, rollback_behavior_profiles, validate_behavior_profile,
)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--state-dir", default="state")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--get", action="store_true")
    ap.add_argument("--provider", default="ollama")
    ap.add_argument("--model", default="")
    ap.add_argument("--role", default="chat")
    ap.add_argument("--file", default="", help="JSON profilo proposto")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--rollback", action="store_true")
    args = ap.parse_args()
    state = ROOT / args.state_dir

    if args.list:
        print(json.dumps(list_behavior_profiles(state), ensure_ascii=False, indent=2))
        return 0
    if args.rollback:
        print(json.dumps(rollback_behavior_profiles(state), ensure_ascii=False, indent=2))
        return 0
    if args.get:
        print(json.dumps(get_behavior_profile(state, args.provider, args.model, args.role), ensure_ascii=False, indent=2))
        return 0
    if args.file:
        proposed = json.loads(Path(args.file).read_text(encoding="utf-8"))
        errs = validate_behavior_profile(proposed)
        if errs:
            print(json.dumps({"ok": False, "errors": errs}, ensure_ascii=False))
            return 2
        current = get_behavior_profile(state, proposed.get("provider", args.provider),
                                       proposed.get("model", args.model), proposed.get("role", args.role))
        if args.apply:
            print(json.dumps(apply_behavior_profile(state, proposed), ensure_ascii=False, indent=2))
            return 0
        # default: preview
        print(json.dumps(preview_behavior_diff(current, proposed), ensure_ascii=False, indent=2))
        return 0

    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
