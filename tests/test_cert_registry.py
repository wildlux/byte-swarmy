"""test_cert_registry.py — registry certificati: mapping famiglia->skill e skill esistenti."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import cert_registry as cr  # noqa: E402


def test_all_ids_sorted_unique():
    ids = cr.all_ids()
    assert ids == sorted(set(ids))
    for expected in ["CCNA", "AZ-900", "LPIC", "VMware", "ACP", "Android", "iOS", "A+"]:
        assert expected in ids


def test_family_of_unknown():
    assert cr.family_of("NOPE") is None


def test_skill_for():
    assert cr.skill_for("CCNA") == "networking-cisco"
    assert cr.skill_for("AZ-900") == "certification-microsoft"
    assert cr.skill_for("NOPE") is None


def test_skill_for_family():
    assert cr.skill_for_family("cisco") == "networking-cisco"
    assert cr.skill_for_family("microsoft") == "certification-microsoft"
    assert cr.skill_for_family("nope") is None


def test_plan_has_all_families():
    p = cr.plan()
    assert set(p) == {
        "cisco", "microsoft", "apple", "mobile-android", "mobile-ios",
        "linux", "comptia", "vmware",
    }
    assert p["cisco"] == "networking-cisco"
    assert p["linux"] == "linux-essentials"


def test_entry_for_unknown():
    assert cr.entry_for("NOPE") is None


def test_entry_for_known_has_url():
    e = cr.entry_for("AZ-900")
    assert e is not None
    assert e["id"] == "AZ-900"
    assert e["vendor"] == "Microsoft"
    assert e["family"] == "microsoft"
    assert e["skill"] == "certification-microsoft"
    assert e["domain"] == "Azure"
    assert e["url"].startswith("https://learn.microsoft.com")


def test_tutti_i_certificati_hanno_url():
    for c in cr.CERTIFICATIONS:
        assert c["url"].startswith("http"), c["id"]


def test_tutti_i_certificati_hanno_domain():
    for c in cr.CERTIFICATIONS:
        assert c.get("domain"), c["id"]


def test_domain_specifici():
    by_id = {c["id"]: c for c in cr.CERTIFICATIONS}
    assert by_id["AZ-900"]["domain"] == "Azure"
    assert by_id["DP-203"]["domain"] == "Data (in pensione 2025)"
    assert by_id["MD-102"]["domain"].startswith("Endpoint")


def test_skill_files_exist():
    for family, skill in cr.plan().items():
        path = ROOT / ".opencode" / "skill" / skill / "SKILL.md"
        assert path.is_file(), f"skill mancante: {skill}"
