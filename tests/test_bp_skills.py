# -*- coding: utf-8 -*-
"""Gate delle skill di best practice ``BP_*`` (SKILLS/*.md).

Le ``BP_*`` sono checklist operative, non ricette con template: devono
restare sotto il cap del prompt, avere sezioni chiare e matchare solo
richieste esplicitamente di best practice/linee guida. Questo test
blocca due regressioni: hijack dei task eval (GUI/refactor) e checklist
troncata a metà. Zero LLM, zero rete.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from CORE import skills as skills_module  # noqa: E402
from CORE.skills import find_skill, list_skills  # noqa: E402

BP_IDS = {
    "BP_QT6", "BP_ANDROID_IOS", "BP_RETI", "BP_SICUREZZA",
    "BP_JS_WEB", "BP_JS_DESKTOP", "BP_PHP", "BP_CMS",
    "BP_DJANGO", "BP_GUI",
}


def _skills_by_id() -> dict:
    skills_module._reload()
    return {skill["id"]: skill for skill in list_skills()}


def test_tutte_le_bp_sono_presenti_e_ben_formate():
    by_id = _skills_by_id()
    missing = BP_IDS - set(by_id)
    assert not missing, f"skill BP mancanti: {sorted(missing)}"
    for sid in BP_IDS:
        skill = by_id[sid]
        assert skill["file"] == f"{sid}.md"
        assert skill["title"].strip()
        assert skill["keywords"], f"{sid}: keywords vuote"
        assert skill["body"].startswith("# Best practice"), sid


def test_bp_entro_il_cap_del_prompt():
    cap = skills_module.MAX_SKILL_BODY_CHARS
    over = [(sid, len(sk["body"])) for sid, sk in _skills_by_id().items()
            if sid in BP_IDS and len(sk["body"]) > cap]
    assert not over, over


def test_bp_hanno_checklist_con_sezioni():
    by_id = _skills_by_id()
    for sid in BP_IDS:
        body = by_id[sid]["body"]
        assert body.count("\n## ") >= 3, f"{sid}: servono almeno 3 sezioni"
        assert "## Done" in body, f"{sid}: manca la sezione Done"


@pytest.mark.parametrize("title,description,expected", [
    ("Best practice Qt6", "checklist per code review di un'app PyQt6",
     "BP_QT6"),
    ("Best practice app Android e iOS", "linee guida mobile per una nuova app",
     "BP_ANDROID_IOS"),
    ("Best practice reti", "progettazione rete aziendale con VLAN e firewall",
     "BP_RETI"),
    ("Sicurezza informatica", "checklist OWASP e threat modeling per l'API",
     "BP_SICUREZZA"),
    ("Best practice JavaScript web", "linee guida React e TypeScript",
     "BP_JS_WEB"),
    ("Best practice JavaScript desktop", "checklist Electron e Tauri",
     "BP_JS_DESKTOP"),
    ("Best practice PHP", "PHPUnit Composer e sicurezza",
     "BP_PHP"),
    ("Best practice CMS", "WordPress plugin e admin",
     "BP_CMS"),
    ("Best practice Django", "Django ORM admin e DRF",
     "BP_DJANGO"),
    ("Best practice GUI", "interfacce grafiche desktop mobile web",
     "BP_GUI"),
])
def test_bp_matchano_le_richieste_pertinenti(title, description, expected):
    skill = find_skill(title, description)
    assert skill is not None, (title, description)
    assert skill["id"] == expected


@pytest.mark.parametrize("title,description", [
    ("Crea finestra PyQt6 con pulsante e label",
     "Crea un file GUI/hello_qt.py con una finestra PyQt6 con pulsante "
     "e label."),
    ("Widget con layout verticale e segnali",
     "Crea un widget PyQt6 con QVBoxLayout, un QLineEdit e un QPushButton "
     "che aggiorna una QLabel."),
    ("Rete neurale in Python",
     "Implementa un percettrone semplice con numpy."),
    ("Scrivi un client HTTP",
     "Chiamata GET con timeout e retry."),
    ("Crea una pagina web", "HTML CSS JavaScript semplice."),
    ("Crea una funzione Django", "Implementa una funzione add."),
    ("Crea una finestra PyQt6", "Pulsante e label."),
])
def test_bp_non_rubano_i_task_operativi(title, description):
    skill = find_skill(title, description)
    assert skill is None or not skill["id"].startswith("BP_"), skill
