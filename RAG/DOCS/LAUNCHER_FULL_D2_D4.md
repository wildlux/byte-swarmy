# Launcher Full + D2/D4 — archivio

Snapshot del launcher resiliente preparato nella sessione OpenCode
"Analisi test byteswarmy" (`ses_d9889abdfffecUEZAyT9h9xlpJ`,
`seaglass-alpha-free`) e verificato in questa sessione.

- Data snapshot: 2026-12-12 (ora locale).
- Commit repo al salvataggio: `29afa77`.
- Stato: launcher **non applicato al repo**; test fermi su richiesta utente.
- Full suite su `cd51e4c` interrotta a 88% con SIGTERM: nessun verdetto
  D2/D4, run non conteggiata.

## File archiviati

| File | SHA-256 |
|---|---|
| `RAG/DOCS/LAUNCHER_FULL_D2_D4.sh` | `d68f4de537babedf2fc1c917c215949300ad47819e262b14f7e88ce6f7a84c87` |
| `RAG/DOCS/LAUNCHER_FULL_D2_D4.orig.sh` | `0bbc4cf4993c0aae045bfc0d2052a697645c8d74b7f668dd4f0cbc6ed89ec2d2` |
| `RAG/DOCS/LAUNCHER_FULL_D2_D4.diff` | `7d4bd6b38ec00383631c8467b159f08f4209e3c1e59d6b5bb93e82677e6d1fba` |

Verifiche eseguite sui file archiviati:

- `bash -n` verde su script modificato e originale.
- `patch -p1` dal backup `.orig.sh` riproduce esattamente lo script
  modificato (`cmp` verde).
- Il diff è lo stesso artefatto condiviso dalla sessione amica
  (`sha256` combaciante).

## Ricostruzione in /tmp

```sh
mkdir -p /tmp/opencode/launcher-restore
cp RAG/DOCS/LAUNCHER_FULL_D2_D4.orig.sh \
   /tmp/opencode/launcher-restore/run_full_d2_simple.sh
cd /tmp/opencode/launcher-restore
patch -p1 < /home/wildlux/Desktop/byte-swarmy/RAG/DOCS/LAUNCHER_FULL_D2_D4.diff
bash -n run_full_d2_simple.sh
```

In alternativa si può usare direttamente lo snapshot già patchato
`RAG/DOCS/LAUNCHER_FULL_D2_D4.sh`, copiandolo in `/tmp` prima di eseguirlo.

## Cosa aggiunge rispetto all'originale

- `test_already_active`: da STOP immediato a attesa bounded
  (`WAIT_TEST_TIMEOUT_SEC=900`, poll 10 s), con diagnostica e STOP su timeout.
- `repo_not_clean_after_tests`: attesa bounded
  (`WAIT_REPO_TIMEOUT_SEC=300`), nessun kill di processi.
- Scansione processi meno soggetta a falsi positivi (shell/grep con
  `pytest` o `run_eval` nel testo).
- Verdetto D2 e D4 separati: D2 richiede 3 run consecutive valide,
  almeno 6/11, GUI almeno 2/3; D4 richiede almeno 8/11, GUI 3/3,
  zero API inesistenti, zero violazioni gate, zero warning.
- I segnali di un case fallito (`WRITE FIRST`, `UNVERIFIED`, max-steps,
  fallback, API vietate) non invalidano D2 se i PASS reali hanno marker,
  `attempts=1` ed `error=None`; restano invece bloccanti per D4.
- Reuse della Full suite: con `FULL_SUITE_EXIT=0` e
  `FULL_SUITE_LOG=<file-esistente>` il launcher salta pytest, usa quel log
  come `FULL_LOG`, non lo sovrascrive e scrive l'exit in un file separato.
- Tutti gli STOP reali restano invariati: repo sporco iniziale, remote
  mismatch, commit cambiato, profilo non `power-saver`, Full/targeted
  pyflakes non verdi, run D2 invalida, `evals/cases.json` cambiato.

## Comando D2/D4 con Full già verde

Prerequisiti: repo pulito sul commit atteso, `origin/main` allineato,
profilo `power-saver`, nessun altro runner attivo, log Full realmente
verde già esistente.

```sh
FULL_SUITE_EXIT=0 \
FULL_SUITE_LOG=/home/wildlux/Desktop/byte-swarmy/data/state/full_only_20261211T234618Z_cd51e4c/full_suite.log \
bash /tmp/opencode/run_full_d2_simple.sh
```

`FULL_SUITE_EXIT=0` è un'attestazione del chiamante: il launcher non legge
automaticamente `full_suite.exit`. Va passato solo dopo aver verificato
exit 0 e summary verde del log indicato.

## Avvertenze

- `ROOT` è hardcoded a `/home/wildlux/Desktop/byte-swarmy`: se il repo
  cambia path, correggere lo script prima dell'uso.
- Lo script usa `.venv`, `powerprofilesctl`, `evals/cases.json` e i log in
  `data/state/`; non è pensato per l'esecuzione nei test automatici.
- Non avviare D2/D4 in parallelo a un'altra Full suite o a un altro
  `run_eval`: il launcher attende i test attivi, ma il vincolo resta un
  solo runner.
- Le run D2/D4 valgono solo se il commit, il profilo e il modello restano
  gli stessi per tutte e tre le run consecutive.
