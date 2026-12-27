#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Registry dei certificati citati nel todo e mapping famiglia -> skill.

I dati (famiglie, certificati, skill) derivano dalla voce
"Roadmap competenze/certificazioni (NON eseguire ora)" del todo:
- famiglia cisco -> skill `networking-cisco` (esistente)
- famiglia linux -> skill `linux-essentials` (esistente)
- famiglie microsoft, apple, mobile-android, mobile-ios, comptia, vmware ->
  skill dedicati (vedi RAG/DOCS/CERTIFICATIONS_PLAN.md)

Uso:
    tools/cert_registry.py --json
    tools/cert_registry.py --family microsoft
    tools/cert_registry.py --id AZ-900
    tools/cert_registry.py --plan
"""
from __future__ import annotations

import argparse
import json
import sys

# famiglia -> {"skill": ..., "certs": [...]}
FAMILIES: dict[str, dict] = {
    "cisco": {
        "skill": "networking-cisco",
        "certs": ["CCNA", "CCNP", "CCIE", "CyberOps", "DevNet Associate", "DevNet Professional"],
    },
    "microsoft": {
        "skill": "certification-microsoft",
        "certs": ["AZ-900", "AZ-104", "AZ-305", "MS-900", "SC-900", "SC-200", "SC-300", "MD-102", "DP-900", "DP-203", "AI-900", "AI-102", "PL-900"],
    },
    "apple": {
        "skill": "certification-apple",
        "certs": ["ACP", "ADS"],
    },
    "mobile-android": {
        "skill": "certification-android",
        "certs": ["Android"],
    },
    "mobile-ios": {
        "skill": "certification-ios",
        "certs": ["iOS"],
    },
    "linux": {
        "skill": "linux-essentials",
        "certs": ["LPIC", "RHCSA", "RHCE"],
    },
    "comptia": {
        "skill": "certification-comptia",
        "certs": ["A+", "Network+", "Security+", "Linux+"],
    },
    "vmware": {
        "skill": "certification-vmware",
        "certs": ["VMware"],
    },
}

# id -> url ufficiale (nessuna descrizione inventata: gli ID sono quelli del todo)
URLS: dict[str, str] = {
    "CCNA": "https://www.cisco.com/c/en/us/training/certifications/associate-level-c-networks-ccna.html",
    "CCNP": "https://www.cisco.com/c/en/us/training/certifications/associate-level-c-networks-ccnp.html",
    "CCIE": "https://www.cisco.com/c/en/us/training/certifications/expert-level-c-cie.html",
    "CyberOps": "https://www.cisco.com/c/en/us/training/certifications.html",
    "DevNet Associate": "https://developer.cisco.com/",
    "DevNet Professional": "https://developer.cisco.com/",
    "AZ-900": "https://learn.microsoft.com/en-us/certifications/exams/az-900/",
    "AZ-104": "https://learn.microsoft.com/en-us/certifications/exams/az-104/",
    "AZ-305": "https://learn.microsoft.com/en-us/certifications/exams/az-305/",
    "MS-900": "https://learn.microsoft.com/en-us/certifications/exams/ms-900/",
    "SC-900": "https://learn.microsoft.com/en-us/certifications/exams/sc-900/",
    "SC-200": "https://learn.microsoft.com/en-us/certifications/exams/sc-200/",
    "SC-300": "https://learn.microsoft.com/en-us/certifications/exams/sc-300/",
    "MD-102": "https://learn.microsoft.com/en-us/certifications/exams/md-102/",
    "DP-900": "https://learn.microsoft.com/en-us/certifications/exams/dp-900/",
    "DP-203": "https://learn.microsoft.com/en-us/certifications/exams/dp-203/",
    "AI-900": "https://learn.microsoft.com/en-us/certifications/exams/ai-900/",
    "AI-102": "https://learn.microsoft.com/en-us/certifications/exams/ai-102/",
    "PL-900": "https://learn.microsoft.com/en-us/certifications/exams/pl-900/",
    "ACP": "https://support.apple.com/en-us/certifications/",
    "ADS": "https://support.apple.com/en-us/certifications/",
    "Android": "https://developer.android.com/",
    "iOS": "https://developer.apple.com/",
    "LPIC": "https://www.linuxfoundation.org/lpic",
    "RHCSA": "https://www.redhat.com/en/certification/rhcsa",
    "RHCE": "https://www.redhat.com/en/certification/rhce",
    "A+": "https://www.comptia.org/certifications/a",
    "Network+": "https://www.comptia.org/certifications/network",
    "Security+": "https://www.comptia.org/certifications/security",
    "Linux+": "https://www.comptia.org/certifications/linux",
    "VMware": "https://www.vmware.com/certification",
}

# id -> dominio (dal todo: "AZ-900/104/305" -> Azure, ecc.)
DOMAIN: dict[str, str] = {
    "CCNA": "CCNA",
    "CCNP": "CCNP",
    "CCIE": "CCIE",
    "CyberOps": "CyberOps",
    "DevNet Associate": "DevNet (Associate)",
    "DevNet Professional": "DevNet (Professional)",
    "AZ-900": "Azure",
    "AZ-104": "Azure",
    "AZ-305": "Azure",
    "MS-900": "Microsoft 365",
    "SC-900": "Cybersecurity",
    "SC-200": "Cybersecurity",
    "SC-300": "Cybersecurity",
    "MD-102": "Endpoint (Intune, Windows Autopilot, co-management)",
    "DP-900": "Data",
    "DP-203": "Data (in pensione 2025)",
    "AI-900": "AI",
    "AI-102": "AI",
    "PL-900": "Power Platform",
    "ACP": "Apple Certified Support Professional",
    "ADS": "Apple Device Support",
    "Android": "Android (AOSP, ADB, Kotlin/Compose, Play Console)",
    "iOS": "iOS/iPadOS/watchOS (Xcode, signing, profiles)",
    "LPIC": "LPIC",
    "RHCSA": "RHCSA",
    "RHCE": "RHCE",
    "A+": "CompTIA A+",
    "Network+": "CompTIA Network+",
    "Security+": "CompTIA Security+",
    "Linux+": "CompTIA Linux+",
    "VMware": "VMware",
}

# id -> vendor (dai siti ufficiali)
VENDORS: dict[str, str] = {
    "CCNA": "Cisco",
    "CCNP": "Cisco",
    "CCIE": "Cisco",
    "CyberOps": "Cisco",
    "DevNet Associate": "Cisco",
    "DevNet Professional": "Cisco",
    "AZ-900": "Microsoft",
    "AZ-104": "Microsoft",
    "AZ-305": "Microsoft",
    "MS-900": "Microsoft",
    "SC-900": "Microsoft",
    "SC-200": "Microsoft",
    "SC-300": "Microsoft",
    "MD-102": "Microsoft",
    "DP-900": "Microsoft",
    "DP-203": "Microsoft",
    "AI-900": "Microsoft",
    "AI-102": "Microsoft",
    "PL-900": "Microsoft",
    "ACP": "Apple",
    "ADS": "Apple",
    "Android": "Google",
    "iOS": "Apple",
    "LPIC": "Linux Foundation",
    "RHCSA": "Red Hat",
    "RHCE": "Red Hat",
    "A+": "CompTIA",
    "Network+": "CompTIA",
    "Security+": "CompTIA",
    "Linux+": "CompTIA",
    "VMware": "VMware",
}


def _build_entries() -> list[dict]:
    entries = []
    for family, data in FAMILIES.items():
        for cid in data["certs"]:
            entries.append({
                "id": cid,
                "vendor": VENDORS[cid],
                "family": family,
                "skill": data["skill"],
                "domain": DOMAIN[cid],
                "url": URLS[cid],
            })
    return entries


CERTIFICATIONS: list[dict] = _build_entries()


def all_ids() -> list[str]:
    """Tutti gli ID, senza duplicati, in ordine alfabetico."""
    return sorted({c["id"] for c in CERTIFICATIONS})


def family_of(cid: str) -> str | None:
    """Famiglia di un certificato, o None se sconosciuto."""
    for family, data in FAMILIES.items():
        if cid in data["certs"]:
            return family
    return None


def skill_for(cid: str) -> str | None:
    """Skill associata a un certificato, o None se sconosciuto."""
    family = family_of(cid)
    if family is None:
        return None
    return FAMILIES[family]["skill"]


def skill_for_family(family: str) -> str | None:
    """Skill della famiglia, o None se famiglia sconosciuta."""
    data = FAMILIES.get(family)
    return data["skill"] if data else None


def plan() -> dict:
    """Piano: famiglia -> skill."""
    return {family: data["skill"] for family, data in sorted(FAMILIES.items())}


def entry_for(cid: str) -> dict | None:
    """Voce registry per un ID, o None se sconosciuto."""
    for c in CERTIFICATIONS:
        if c["id"] == cid:
            return c
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Registry certificati byte-swarmy")
    ap.add_argument("--json", action="store_true", help="stampa JSON")
    ap.add_argument("--family", default=None, help="filtra per famiglia")
    ap.add_argument("--id", default=None, help="voce per id")
    ap.add_argument("--plan", action="store_true", help="stampa piano famiglia->skill")
    args = ap.parse_args(argv)

    if args.plan:
        print(json.dumps(plan(), indent=2, sort_keys=True))
        return 0

    if args.id is not None:
        item = entry_for(args.id)
        if item is None:
            print(f"not found: {args.id}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(item, indent=2, sort_keys=True))
        else:
            print(f"{item['id']}\t{item['vendor']}\t{item['family']}\t{item['skill']}\t{item['domain']}\t{item['url']}")
        return 0

    items = [c for c in CERTIFICATIONS if args.family is None or c["family"] == args.family]
    if args.json:
        print(json.dumps(items, indent=2, sort_keys=True))
    else:
        for c in items:
            print(f"{c['id']}\t{c['vendor']}\t{c['family']}\t{c['skill']}")
    return 0


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
