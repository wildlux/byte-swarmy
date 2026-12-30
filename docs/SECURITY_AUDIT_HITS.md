# Security audit hits (rapido)

Generato con: `python scripts/security_audit_report.py`

## Totale
- TOTAL_HITS=206

## Per categoria
| Categoria | Hit |
|---|---:|
| subprocess | 157 |
| eval_exec | 26 |
| socket | 7 |
| shell_true | 6 |
| requests | 2 |
| os_system | 2 |

## Nota
- Scan read-only (pattern grep/regex), **non** è prova di vulnerabilità.
- Serve triage hit-per-hit: distinguere uso consentito (tool sandboxati/allowlist) da rischio reale.
- Prossimi step: allowlist centrale, revisione `shell=True`/`eval/exec`, secret scanning CI.
