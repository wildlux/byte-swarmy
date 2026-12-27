#!/usr/bin/env python3
"""Router deterministico: task sistemistico -> skill/refs sysadmin (no LLM)."""
from __future__ import annotations
import argparse, json

KEYWORDS = [
    "systemd","systemctl","journalctl","service","servizio","daemon","nginx","apache",
    "ss ","netstat","ip a","ip r","dns","resolv","porta","port","permessi","chmod","chown",
    "fstab","mount","disk","disco","df ","lsblk","user","utente","group","gruppo","cron","timer",
    "firewall","ufw","iptables","log","dmesg","boot","failed","restart","hardening","sysadmin","linux"
]
REFS = ["systemd","journalctl","network_linux","storage_linux","users_perms"]

def route(text: str) -> dict:
    t = (text or "").lower()
    hits = [k.strip() for k in KEYWORDS if k.lower() in t]
    is_sys = len(hits) > 0
    return {
        "sysadmin": is_sys,
        "skill": "sysadmin-linux" if is_sys else None,
        "refs": REFS if is_sys else [],
        "hits": hits[:8],
        "prompt_hint": (
            "Usa solo comandi Linux reali; verifica con --help/man; preferisci L0 read-only; "
            "L1 con backup+verifica; L2 solo con conferma esplicita. Non inventare flag. "
            "Se il task chiede 'ritorna un comando...': ritorna una STRINGA con il comando shell (es. 'df -h', 'getent hosts ...'); "
            "NON chiamare tool/funzioni inesistenti (read_file, run...) dentro il codice; NON usare placeholder."
        ) if is_sys else "",
    }


def format_context_block(text: str) -> str:
    """Blocco CTX deterministico per task sistemistici ("" se non matcha).

    Una sola sorgente: riutilizza ``route()`` (skill/refs/hint) senza
    duplicare liste hardcoded. Fail-open: qualsiasi errore -> "".
    """
    try:
        r = route(text)
        if not r.get("sysadmin"):
            return ""
        hint = str(r.get("prompt_hint") or "")
        skill = str(r.get("skill") or "")
        refs = ",".join(str(x) for x in (r.get("refs") or []))
        return (
            "## SYSADMIN (L0/L1) — anti-allucinazione comandi\n"
            + hint
            + f"\nSkill: {skill}. Refs: {refs}"
        )
    except Exception:
        return ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", required=True)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    r = route(args.task)
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print("SYSADMIN" if r["sysadmin"] else "NO_MATCH")
        if r["sysadmin"]:
            print("skill:", r["skill"])
            print("refs:", ",".join(r["refs"]))
            print("hits:", ",".join(r["hits"]))
    return 0

if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
