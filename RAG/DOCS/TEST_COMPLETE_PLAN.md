# Piano test completo — Full suite + D2

**Stato:** `PREPARATO`, **non avviato**.
**Preparato il:** `2026-12-10 22:04:54 CET`
**Preparato il (UTC):** `2026-12-10 21:04:54 UTC`

Nessun test aggiuntivo è stato lanciato per preparare questo documento. Nessuna
sorgente, eval, scoring, soglia, `MAX_STEPS`, `WRITE_FIRST`, case o marker è
stato modificato. Nessun processo di test risulta attivo.

---

## 1. Obiettivo principale

Verificare, sullo **stesso commit e stesso profilo**, che:

1. la **full suite** sia verde, con `pyflakes + pytest`, `0 failed`, `0 errors`,
   `0 warning`;
2. **D2** sia verde con **3 run consecutive complete**.

### Scenario consigliato

```yaml
scenario: full_suite + D2
model_key: worker_coder
profile: power-saver
source: live
granularity: invariata
cases: evals/cases.json invariato
archived_tests_ignored: tests/archiviati
commit: HEAD == origin/main; nessuna modifica durante i run
results:
  - data/state/eval_live_results_run1.json
  - data/state/eval_live_results_run2.json
  - data/state/eval_live_results_run3.json
```

**Scelta:** partire dal verificare **D2 così com’è**, senza miglioramenti
aggiuntivi, perché due run validi precedenti mostrano già **7/11 + GUI 2/3**,
ma non sono consecutive. Qualsiasi modifica sorgente invalida i run precedenti
e richiede di ripartire su un nuovo commit.

---

## 2. Data iniziale e data/orario presunto

Fuso orario: **CET / Europe Rome**, salvo indicazione esplicita UTC.

### Data iniziale

```yaml
data_iniziale_pianificata_local: 2026-12-10 22:10:00 CET
data_iniziale_pianificata_utc: 2026-12-10 21:10:00 UTC
stato: proposta; test NON avviato
```

La data iniziale è **proposta**, non una misura di esecuzione. Se si avvia
“ora”, usare l’orario reale di checkout e aggiornare i valori sotto; le
stime per `2026-12-10 22:10 CET` non sono una promessa.

### Scenario consigliato — Full suite + D2

Base di stima reale verificata:

- Full suite S1 verde: **`54m07s`** (`3247 s`).
- D2-1 verificato: **`550.618 s`** = `9m11s`.
- D2-3 verificato: **`569.530 s`** = `9m29s`.
- Media delle due run D2 valide verificate: **`560.074 s`** = `9m20s`.
- Tre run D2 stimate: **`28m00s`**.
- Cooldown per run osservato dentro i run verificati: **90s** in D2-1,
  **100s** in D2-3; il limite per case nel codice è `COOLDOWN_MAX_S=900s`.
- Condizione temperatura: **`0 < temp_c/temp_max_c ≤ 60 °C`**.
- `aborted=false`.
- `fan_rpm_checked=false`; `fan_rpm` informativo.

| Campo | Valore |
|---|---:|
| Data iniziale pianificata | `2026-12-10 22:10 CET` |
| Durata Full suite misurata | `54m07s` |
| Durata D2 stimata | `28m00s` |
| Durata totale stimata | `82m07s` |
| **Data/orario presunto — scenario ottimistico** | `2026-12-10 23:32 CET` |
| **Data/orario presunto — con riserva** | `2026-12-10 23:40 CET` |
| Riserva consigliata | `~8 min` oltre stima; budget più sicuro `~90 min` se serve una ripartenza |
| Stato verdetto | **non ancora misurato in serie consecutive su questo piano** |

“Con riserva” non aumenta la soglia di successo: lascia solo spazio per
raffreddamento termico, overhead, run invalidate o scheduling. Una run invalida
può però richiedere ricominciare tutta la serie D2 da D2-1.

### Scenario Full suite only

Se l’obiettivo limitato è solo la full suite:

```yaml
data_iniziale_pianificata: 2026-12-10 22:10 CET
durata_misurata: 54m07s
data_fine_presunta_ottimistica: 2026-12-10 23:04 CET
data_fine_presunta_con_riserva: 2026-12-10 23:29 CET
stato: stima non avviata
```

### Scenario Senior completo Full + D2 + D3 + D4

**Nessuna data/orario di completamento verificato.**

Non si può calcolare un ETA corretto perché:

- D2 `3/3` non è ancora verificato;
- **D3 non è stato misurato**;
- **D4 non è stato misurato**;
- C5, rendered checks, runtime probe, hardening e report D4 non hanno
  durate verificate in questo repo;
- D3/D4 dipendono da D2 e D3 verdi, non possono semplicemente essere
  accodati su run fallite;
- una modifica impone di ripartire le verifiche sul nuovo commit.

Come **stima teorica non verificata**, considerare almeno, solo per la parte
`run_eval`, tre run D3 + tre run D4 oltre Full suite + D2:

```text
Full suite:     54m07s misurati
D2 raw:         28m00s stimati da 2 run D2 verificate
D3 raw:         ~28m00s teorici, NON verificati
D4 raw:         ~28m00s teorici, NON verificati
--------------------------------------------
Lower-bound raw eval, NOT final ETA: ~138m + checks aggiuntivi + cooldown
```

Non usare questo lower-bound per promettere una data di Senior.

---

## 3. Criteri di successo

### Full suite

```text
pytest tests/ --ignore=tests/archiviati
pyflakes
```

Richiede:

- tutti i test colletti eseguiti;
- `0 failed`;
- `0 errors`;
- `0 warning`;
- `xfailed` eventuale confermato e non conteggiato come failure;
- subtest reali conteggiati correttamente;
- nessun test modificato per indebolire scoring;
- nessun test/case rimosso per far passare;
- nessun fallback;
- profilo `power-saver`;
- `QT_QPA_PLATFORM=offscreen`;
- nessuna modifica durante i test;
- full suite verde sullo stesso commit.

**Baseline verificata in precedenza:** `1523` test colletti; `1522 passed`,
`1 xfailed`, `1080 subtests passed`, `0 failed`, `0 errors`, `54m07s`.
La lista per-test è in `RAG/DOCS/TEST_D2_ATTEMPTS.md`.

### D2 — Middle

Per **ogni run**:

- `worker_coder`;
- `source="live"`;
- `model_key="worker_coder"`;
- profilo `power-saver`;
- stesso commit;
- stesso caso set;
- `evals/cases.json` invariato;
- `aborted=false`;
- `0 < temp_c/temp_max_c ≤ 60 °C`;
- `fan_rpm_checked=false`;
- `fan_rpm` informativo;
- `marker_found=true`;
- output reali;
- **passed ≥6/11**;
- **GUI passed ≥2/3**;
- `attempts` verificati;
- no `ERROR`;
- no fallback;
- no `COMPLETED` senza marker;
- no `source="simulation"`;
- no `passed` sintetici;
- no violazioni gate;
- no warning;
- `wait_for_thermal` rispettato per ogni case;
- `eval_by_slot` per slot, dimensione e plugin.

Per **D2**:

```text
3 run consecutive valide
stesso profilo
stesso commit
stesso modello worker_coder
stessi case
stessa granularità
stesso scoring

per run: passed >=6/11
per run: GUI passed >=2/3

nessuna run invalida in mezzo
nessuna modifica tra un run e il successivo
```

**Baseline D2 corrente:** `D2 0/3` per serie consecutiva.
**Run validi precedenti, non consecutive:** D2-1 e D2-3 su `4232921`, ciascuno
**7/11 + GUI 2/3**, sullo stesso commit e profilo; D2-2 era invalida per
temperatura `67 °C`. Il commit di questo piano, se committato, richiede di
misurare sul nuovo `HEAD`; i run precedenti non contano.

### D3 — Quasi-Senior, non incluso nel scenario consigliato

Richiede D2 verdi preservati, poi **3 run consecutive** sullo stesso
commit/profilo e:

- scelta definizione D3:
  - **GUI ≥2/3 + no warning/API/gate**; oppure
  - percorso più ambizioso **overall ≥60% + GUI ≥65%**; oppure
  - formula precisa `D3` in `todo.md`, senza inventarla;
- **C5:** planner on/off, nessuna regressione;
- no warning `pyflakes + pytest`;
- no API inesistenti;
- no violazioni gate;
- recovery syntax/runtime/api/gate con retry bounded;
- rendered checks se richieste;
- D2 verdi preservati.

### D4 — Senior, non incluso nel scenario consigliato

Richiede D2 + D3 + C5, poi **3 run consecutive** `worker_coder`, stesso
commit/profilo, con per run:

- **passed ≥8/11**;
- **GUI 3/3**;
- `aborted=false`;
- `source=live`;
- **0 API inesistenti**;
- **0 violazioni gate**;
- **0 warning `pyflakes + pytest`**;
- no fallback;
- no max-steps;
- no `COMPLETED` senza marker;
- no surrogati;
- marker veri;
- output reali reproducibili `d4_run1`, `d4_run2`, `d4_run3`;
- no regressioni;
- no pixel claim senza rendered check;
- hardening + report verificati.

---

## 4. Failure modes considerati

Sulle run D2 verificate i failure ricorrenti sono:

- `eval-memory-01`
- `eval-refactor-01`
- `eval-gui-03`
- `eval-slot-01`

Cause registrate:

```yaml
eval-memory-01:
  marker_found: true
  attempts: 3
  verification_status: not_tested
  reason: VERIFICATION_REQUIRED; run_test_suite non chiamato in tempo

eval-refactor-01:
  marker_found: true   # def validate_input
  attempts: 3
  verification_status: not_tested
  reason: VERIFICATION_REQUIRED; run_test_suite non chiamato in tempo

eval-gui-03:
  marker_found: false  # pyqtSignal
  attempts: 1
  reason: output non conforme; nessuna correzione inefficace contata come pass

eval-slot-01:
  marker_found: false  # def greet
  attempts: 1
  reason: ERROR write-first; nessun output scritto
```

Full suite verde **non** prova D2. Historical S0 `7/11 + GUI 1/3`, S1 subset
`2/4`, full S1 verde e `TEST_D2_ATTEMPTS` **non** sostituiscono le 3 run live.

---

## 5. Pre-check prima di avviare, NON eseguire adesso

```bash
cd /home/wildlux/Desktop/byte-swarmy

git status --short                  # deve essere vuoto
git fetch origin main
# verificare HEAD == origin/main; nessun pull che cambi commit a serie iniziata
git rev-parse HEAD
git rev-parse origin/main

powerprofilesctl set power-saver
powerprofilesctl get                # power-saver

# temperatura reale prima di ogni run:
# 0 < temp_c/temp_max_c <= 60; aborted=false
```

Condizioni aggiuntive:

```text
nessun processo pytest/run_eval già attivo
nessuna modifica repo durante full suite o D2
nessun commit/push durante una serie D2
nessuna modifica evals/cases.json
nessuna modifica scoring / soglie / marker / MAX_STEPS / WRITE_FIRST
niente force push
niente test sintetici
niente run contare come verdetto senza output completo
```

### A. Full suite, preparato non lanciato

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q --tb=short \
  tests/ --ignore=tests/archiviati \
  > data/state/pytest_full_complete.log 2>&1

.venv/bin/python -m pyflakes CORE GUI tools tests
```

Per non scontrarsi con il limite harness, se avviato servirà lanciarlo
**staccato**, con `setsid nohup`, e attendere il PID; non rilanciarlo mentre
il processo precedente è ancora attivo.

### B. D2 stretto, preparato non lanciato

```bash
commit=$(git rev-parse HEAD)
profile=power-saver
model=worker_coder

# run_one 1 / run_one 2 / run_one 3, sequenziali e consecutive
# wait_gate prima di ogni run
# nessuna run in più inserita in mezzo
# output run1 / run2 / run3

.venv/bin/python tools/eval_by_slot.py \
  --results data/state/eval_live_results_run1.json --json
.venv/bin/python tools/eval_by_slot.py \
  --results data/state/eval_live_results_run2.json --json
.venv/bin/python tools/eval_by_slot.py \
  --results data/state/eval_live_results_run3.json --json
```

Catena minima da implementare/adattare quando si vorrà avviare:

```bash
wait_gate && run_eval_1
wait_gate && run_eval_2   # non iniziare se run1 non è valida
wait_gate && run_eval_3   # non sostituire una run2 invalida
```

**Non saltare run2 per lanciare run3.** Se run2 viene rifiutata per
temperatura, serve ripartire da D2-1 per una serie consecutive vera, non
riciclare run1 + run3.

---

## 6. Cosa cambia la tempistica

Aumenta il tempo previsto se:

- la full suite ha failure/errori da correggere e rieseguire;
- i test sono più numerosi o più lenti;
- `power-saver` limita CPU/GPU;
- macchina sotto carico;
- temperatura non scende sotto `60 °C`;
- cooldown per case fino a `900s` viene esaurito;
- run vengono invalidate per `aborted`, `source`, `fan_rpm`, modello,
  profilo, commit, case, granularità, warning, API, gate o violazioni;
- una run non raggiunge score ma resta valida, serve una nuova serie;
- servono `C5`, rendered checks, runtime probe o hardening per D3/D4.

Riduce il tempo reale, senza truccare soglie, se:

- si verifica `run_test_suite` in tempo per ridurre `attempts=3`;
- si eliminano `WRITE FIRST`, `CIRCUIT BREAKER`, retry e tool invalidi;
- `eval-gui-03`, `eval-slot-01`, `eval-memory-01`, `eval-refactor-01`
  vengono risolti con test di regressione, una leva per volta;
- D2 rimane verde e si parte poi per D3/D4.

Qualsiasi modifica sorgente richiede **full suite verde sul nuovo commit** e
ripartenza delle run consecutive sullo stesso commit; i tempi `54m07s` e
`~28m` sono misure/stime, non garanzie.

---

## 7. Cosa NON si può modificare per accelerare

```text
evals/cases.json
marker attesi
scoring D2/D4
soglie D2/D3/D4
soglie termiche
fan_rpm requirement per tool che la richiedono
MAX_STEPS
WRITE_FIRST_WARN_AFTER
WRITE_FIRST_BLOCK_AFTER
source=simulation
passed sintetici
fallback contato come successo
COMPLETED senza marker
max-steps contato come verifica
warning ignorati
API inesistenti
test indeboliti per farli passare
records/log/test data cancellati per falsificare verdetto
commit/push senza richiesta
force push
```

Per un confronto A/B servono:

```text
stesso profilo
stesso commit base / candidato controllato
stesso modello worker_coder
stessi case
stessa granularità
una sola leva per volta
no scoring changes
risultati reali
```

---

## 8. Output attesi

### Full suite

```text
data/state/pytest_full_complete.log
```

### D2

```text
data/state/eval_live_results_run1.json
data/state/eval_live_results_run2.json
data/state/eval_live_results_run3.json
```

Snapshot esterni, se servono:

```text
/tmp/opencode/d2_strict_run1.log
/tmp/opencode/d2_strict_run2.log
/tmp/opencode/d2_strict_run3.log
```

### Verdetto

```text
Full suite: passed / failed / errors / xfailed / subtests / warnings
D2 per run: passed N/11, GUI N/3, attempts, aborted, violations
D2 serie: 3 consecutive, same commit/profile/model/case/granularity
eval_by_slot: per slot + size + plugin + run1/run2/run3
D3: misurato solo dopo D2, con output completo
D4: misurato solo dopo D3, con output completo
```

---

## Conclusione

```yaml
test_preparato: true
test_avviato: false
scenario_consigliato: full_suite + D2
data_iniziale_pianificata_local: 2026-12-10 22:10:00 CET
data_fine_presunta_local_scenario_consigliato_ottimistica: 2026-12-10 23:32 CET
data_fine_presunta_local_scenario_consigliato_con_riserva: 2026-12-10 23:40 CET
scenario_senior_completo_eta: NON VERIFICATA
full_suite_durata_verificata: 54m07s
full_suite_verde_verificata_su_commit_precedente: true
full_suite_verde_su_commit_corrente: false_modifica_doc_only_non_rimisurata
D2: 0/3 per serie consecutiva
D3: non misurato
D4: non misurato
repo_modifiche_sorgente: nessuna
evals_cases_json: invariato
scoring: invariato
soglie: invariate
MAX_STEPS: invariato
WRITE_FIRST: invariato
```
