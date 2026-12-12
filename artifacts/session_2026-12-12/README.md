# Sessione 2026-12-12 — artefatti

Archivio del lavoro della sessione OpenCode "Analisi test byteswarmy"
(`ses_d9889abdfffecUEZAyT9h9xlpJ`) e della supervisione byte-swarmy.

Nessun test è stato avviato per produrre questi artefatti. La Full suite
in corso è stata fermata su richiesta utente.

## Contenuto

| File | Cosa contiene |
|---|---|
| `FULL_TEST_STOPPED.md` | Stato della Full suite interrotta |
| `eval_slot_01.patch` | Fix fixture `eval-slot-01` |
| `eval_slot_01_scratch.json` | Esito scratch del fix slot |
| `pytest_requirements.diff` | `pytest` dichiarato in `requirements.txt` |
| `eval_gui03_offline_measure.py` | Misura offline del prompt `eval-gui-03` |
| `eval_gui03_offline_measure.json` | Numeri e diagnosi `eval-gui-03` |
| `test_launcher_verdict_synthetic.py` | Sintetici D2/D4 del launcher |
| `run_full_d2_simple.sh.diff` | Diff canonico del launcher |
| `todo_fase3.patch.gz` | Patch `todo.md` Fase 3, compressa |
| `todo_fase3.patch.sha256` | Hash della patch non compressa |
| `sha256sums.txt` | Hash reali dei file, escluso se stesso |
| `README.md` | Questo file |

## Full suite interrotta

- Commit: `cd51e4c`.
- Avanzamento: 88%.
- Progress: **8 `F`**, 0 `E`, 1 `x`, 1369 `.`.
- Nessun summary `FAILED`, nessun `full_suite.exit`, nessun verdetto.
- La run **non è verde** e non viene conteggiata come prerequisito D2/D4.
- Il log completo resta locale in `data/state/full_only_20261211T234618Z_cd51e4c/`
  (gitignored) e non è incluso in questo archivio.

## Patch verificate

- `eval_slot_01.patch`: `git apply --reverse --check` verde sul commit
  corrente, cioè il fix è presente in `tools/run_eval.py`.
- `pytest_requirements.diff`: `git apply --reverse --check` verde,
  `pytest` è presente in `requirements.txt`.
- `todo_fase3.patch.gz`: `gzip -t` verde; decompressa in una patch con
  SHA-256 `10061e2a2415d83f725d1edbf3bb513872736a15beb68ae3bedbd503f1857302`,
  la stessa applicata in `29afa77`.

## Diff launcher

Il diff canonico e verificato è:

- SHA-256 `7d4bd6b38ec00383631c8467b159f08f4209e3c1e59d6b5bb93e82677e6d1fba`
- copia archiviata: `run_full_d2_simple.sh.diff`
- copia repo: `RAG/DOCS/LAUNCHER_FULL_D2_D4.diff`
- script completo e backup: `RAG/DOCS/LAUNCHER_FULL_D2_D4.sh` e
  `RAG/DOCS/LAUNCHER_FULL_D2_D4.orig.sh`

Una vecchia copia di lavoro aveva hash `c4d02549...` per differenze di
whitespace sulle righe di contesto. Non è stata archiviata: il canonico
è quello sopra. Il vecchio `sha256sums.txt` attribuiva per errore
`7d4bd6b3...` a quella variante; il file è stato rigenerato sui
contenuti reali.

## Fix `eval-slot-01`

Il caso descrive un template con `# @@slot: greet`, ma
`prepare_eval_fixtures()` scriveva `main.py` senza slot. Il workspace
`eval-slot-01` viene ora seedato con il template; gli altri workspace
restano invariati.

Verifiche eseguite:

- `pyflakes tools/run_eval.py`: 0.
- `py_compile tools/run_eval.py`: OK.
- scratch fixture: marker solo in `eval-slot-01`, controllo invariato.
- `assemble_slots`: `def greet` presente, marker rimosso, output compilabile.
- Nessuna modifica a `evals/cases.json`, marker, soglie, `MAX_STEPS`,
  `WRITE_FIRST_*` o scoring.

## Diagnosi `eval-gui-03`

- Skill selezionata: `pyqt6-signals`, corpo 1387 caratteri, non troncato.
- Prompt iniziale: circa 8104 caratteri, sotto `num_ctx=8192` per token stimati.
- Con `task_plan` il prompt supera il budget per caratteri ma resta sotto
  per token stimati.
- Plugin `py-gui`: espone `pyqt6-gui-window` e `py-gui-scaffold`, non
  `pyqt6-signals`; il worker inietta comunque la skill via `find_skill`.
- Il fallimento del caso resta quindi di aderenza del modello alla ricetta,
  non di skill mancante o troncamento.
