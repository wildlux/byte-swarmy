# Security policy (subprocess / file-open)

## Principi
- Fail-closed su controlli sicurezza/path.
- Minimo privilegio: nessun comando distruttivo non necessario.
- Nessun segreto/token in log, commit, config.

## Subprocess
- Preferire API/tool dedicate; subprocess solo quando serve.
- Comandi con argomenti a lista (no shell string) quando possibile.
- Allowlist tool esterni per GUI bridge (es. blender/freecad/kicad).
- Niente `sudo`, `curl|bash`, `rm -rf` indiscriminato, `chmod` ampio, `nc`/reverse shell.
- Timeout su processi esterni; catturare errori e loggare senza segreti.

## File open / path
- I tool devono operare dentro `project/` (sandbox).
- Bloccare path assoluti non consentiti, traversal (`..`), symlink esterni.
- `file-open`/desktop open solo su path validati; preferire apertura esplicita utente.
- Non seguire path da input non fidato senza validazione.

## Audit
- Eseguire `python tools/security_scan.py` per scan rapido.
- Usare `tools/internal_security_audit.py` per audit difensivo read-only.
- Ogni fix sicurezza: test/regressione + diffcheck.
