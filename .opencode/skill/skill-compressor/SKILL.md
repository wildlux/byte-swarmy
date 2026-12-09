---
name: skill-compressor
description: Comprime le skill operative SKILLS/*.md sopra il cap di 1500 caratteri del corpo, preservando template e regole, con audit deterministico e gate. Usa quando una skill viene troncata nel prompt, quando tools/skill_budget.py --check è rosso, o quando l'utente chiede di comprimere/accorciare le skill.
---

# Skill Compressor — budget delle skill operative

Scopo: riportare **ogni** `SKILLS/*.md` sotto `MAX_SKILL_BODY_CHARS`
(1500 caratteri, frontmatter escluso) senza perdere template o regole.
Il Worker inietta il corpo della skill nel prompt: oltre il cap il template
viene tagliato a metà e il modello riceve una ricetta incompleta.

## 1. Misura (zero LLM)

```bash
cd /home/wildlux/Desktop/byte-swarmy
.venv/bin/python tools/skill_budget.py --check
.venv/bin/python tools/skill_budget.py --over
```

`--check` esce 1 se almeno una skill supera il cap; `--over` mostra solo
quelle da comprimere. Il cap è `CORE.skills.MAX_SKILL_BODY_CHARS`.

## 2. Comprimi una skill per volta

1. Leggi `SKILLS/<id>.md`.
2. Conserva il frontmatter (`id`, `title`, `keywords`): non cambiarli per
   far passare un test di matching; il matching si corregge separatamente.
3. Conserva **STEPS**, **TEMPLATE** e **RULES**. Il template deve restare
   completo, bilanciato e compilabile; tutti i placeholder `{{...}}` devono
   restare.
4. Taglia solo ridondanze: prosa ripetuta, commenti ovvi, righe vuote,
   spiegazioni già presenti nelle RULES, esempi duplicati.
5. Non usare troncamento automatico, `...`, né "resto invariato": il file
   deve essere autonomo.
6. Se il template è troppo lungo, semplifica il codice mantenendo la stessa
   API e gli stessi marker (es. sostituisci un drain manuale con un `for`).
7. Dopo ogni file: `tools/skill_budget.py --check`.

## 3. Gate prima del commit

```bash
.venv/bin/python tools/skill_budget.py --check
.venv/bin/python -m pytest -q tests/test_skill_budget.py \
  tests/test_skills_matching.py tests/test_worker_prompt_retention.py
.venv/bin/python -m py_compile CORE/skills.py tools/skill_budget.py
```

Se la skill ha un test dedicato (es. `tests/test_py_arch_decision.py`),
eseguilo. Verde solo quando il budget è 0 over **e** i test passano.

## 4. Commit

Un commit per il blocco compresso, messaggio tipo
`Skills: compress <id> under 1500-char budget`. Non committare skill
troncate o test rossi.
