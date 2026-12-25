# Piano d'azione — Senior + certificazioni nel harness

> Unificato: gap verso Senior + integrazione dei certificati citati nel todo.
> Tutti i numeri sono da output reali (vedi note); nessun numero sintetico.

## 1. Panoramica livelli (Junior / Middle / Quasi-Senior / Senior)

| Livello | % misurato | Soglia | Cosa copre | Deve coprire |
|---|---|---|---|---|
| **Junior** | **99,8%** (1749/1753; Full suite 2026-12-25: 1749 passed, 3 skipped, 1 xfailed, exit 0) | test target verde, pyflakes/compile, skill budget | base offline: unit, contract (tool/planner), skill budget, docs/refs | nessuna regressione |
| **Middle** | **73%** (M7 conferma 2026-12-22: 8/11) — serie D2/D4: **90,9%** (10/11) | ≥6/11 (**54,5%**) e GUI ≥2/3 (**66,7%**) | task reali (11 casi), stabilità api-01/02 3/3+3/3, per-slot D1, B4/B5/B6 | 3 run consecutivi ≥6/11 e GUI ≥2/3 |
| **Quasi-Senior** | n/d (nessun % unico; criterio: overall ≥60%, GUI ≥65%, 0 warning/API/gate) | ≥60%, GUI ≥65%, 0 warning/API/gate | D3 GUI 3/3, C5 ON 9/10 vs OFF 6/10 (+30pp), 3 run stabili (D2/D4 serie) | raggiunto (criteri soddisfatti, verificate) |
| **Senior** | **90,9%** (D4: 10/11) — GUI 3/3 (**100%**) | Senior: ≥8/11 (**72,7%**), GUI 3/3, 0 API/violazioni/gate/warning | D4 3 run consecutivi, 0 API inventate, 0 violazioni, hardening (CI, debt ledger, failure digest, L2) | Senior pieno (D4 verde: 3 run 10/11, GUI 3/3×3, 0 violazioni) |

Note: la label storica del piano è "Junior+ (2/4)"; i % sopra sono da output reali.
> **Chiarezza**: il % della riga Senior (90,9% = 10/11) è il tasso di passaggio
> della serie D4, non un punteggio di completamento del livello Senior pieno.
> "Senior pieno" = D4 verde + hardening residui (vedi §2).

## 2. Piano d'attacco (Senior)

Ordine: **1 leva per volta**, misura prima/dopo, niente promozione senza gate.

1. **Qualità statica** — pyflakes/compile sui file toccati; warning/import-check tracciati (D5) senza nuove regressioni. (Parzialmente verificato in questa sessione su tool/skill nuovi.)
2. **Recupero errori** — confermare retry per classe (syntax/runtime/api/gate) con evidenza da log (no loop).
3. **H4/H6 teacher** — attivare solo se A/B positivo e risorse/termico ok; altrimenti restare rule-based.
4. **Launcher Full + D2/D4** — review/applicare la patch `/tmp` (sha `7d4bd6b38ec00383631c8467e6d1fba`) e le verifiche sul patch (bash -n, patch -p1, cmp, STOP test reali).
5. **P2 rerun** — `eval-refactor-01` ×3 + `eval-api-01` ×3, 1 runner per volta, cooldown ≤52°C (attualmente bloccato: termica 58–63°C > gate 60°C).
6. **sysadmin >7/10** — baseline 7/10 (FAIL: sys-diag-03, sys-fix-02, sys-diag-06) → leva1+LevaB portano a 9/10 (solo sys-fix-02 FAIL residuo).
7. **Radar** — aggiornare valori "Junior (oggi/misurato)" per casistica; allineare barre/sezioni storiche del generatore; aggiungere asse sysadmin verticale; rigenerare SVG e verificarne il well-formed.

## 3. Certificazioni nel harness

Voce del todo "Roadmap competenze/certificazioni (NON eseguire ora)". Integrazione (skill per famiglia + tool registry):

| Famiglia | Skill | Note |
|---|---|---|
| cisco | `networking-cisco` (esistente) | copre CCNA, CCNP, CCIE, CyberOps, DevNet |
| linux | `linux-essentials` (esistente) | copre LPIC, RHCSA, RHCE |
| microsoft | `certification-microsoft` (nuova) | AZ-900/104/305, MS-900, SC-900/200/300, MD-102, DP-900/203, AI-900/102, PL-900 |
| apple | `certification-apple` (nuova) | ACP, ADS |
| mobile-android | `certification-android` (nuova) | Android (AOSP, ADB, Kotlin/Compose, Play Console) |
| mobile-ios | `certification-ios` (nuova) | iOS/iPadOS/watchOS (Xcode, signing, profiles) |
| comptia | `certification-comptia` (nuova) | A+, Network+, Security+, Linux+ |
| vmware | `certification-vmware` (nuova) | VMware |

Tool registry: `tools/cert_registry.py` (CLI: `--json`, `--family`, `--id`, `--plan`) e test `tests/test_cert_registry.py` (11 test). Ogni voce registry contiene `id`, `vendor`, `family`, `skill`, `domain` e `url`. I nuovi skill sono skill di routing: puntano a `tools/cert_registry.py` per l'elenco, il mapping famiglia→skill, il dominio per codice e gli URL ufficiali; non preparano l'esame.

## 4. Voce todo

La sezione "Roadmap competenze/certificazioni (NON eseguire ora)" è aggiornata: skill e registry integrati (vedi questa pagina).
