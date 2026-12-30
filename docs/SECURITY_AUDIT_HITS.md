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

## Triage rapido shell=True (6 hit)
| File | Classificazione | Nota |
|---|---|---|
| `tools/sysadmin_verify.py` | accettato (controllato) | esegue `verify_command` da casi eval interni; serve shell per pipe/&& |
| `tools/ollama_low_vram_check.py` | basso rischio (locale) | comandi diagnostici fissi; migliorabile a argv ma non critico |
| `tools/security_scan.py` | falso positivo (scanner) | pattern/testi dello scanner stesso |
| `tools/internal_security_audit.py` | falso positivo (scanner) | pattern regex di audit |
