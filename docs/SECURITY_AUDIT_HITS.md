# Security audit hits (rapido)

Generato con: `python scripts/security_audit_report.py`

## Totale
- TOTAL_HITS=219 (scan 2026-12-30, include nuovi file; vedi triage sotto)

## Per categoria
| Categoria | Hit |
|---|---:|
| subprocess | 159 |
| eval_exec | 26 |
| socket | 7 |
| shell_true | 6 |
| os_system | 2 |
| requests | 0 |

## Nota
- Scan read-only (pattern grep/regex), **non** è prova di vulnerabilità.
- Serve triage hit-per-hit: distinguere uso consentito (tool sandboxati/allowlist) da rischio reale.
- Prossimi step: allowlist centrale, revisione `shell=True`/`eval/exec`, secret scanning CI.

## Triage rapido shell=True (6 hit)
| File | Classificazione | Nota |
|---|---|---|
| `tools/sysadmin_verify.py` | accettato (controllato) | esegue `verify_command` da casi eval interni; serve shell per pipe/&&; timeout presente |
| `tools/ollama_low_vram_check.py` | ✅ fixato (`bf5c0fd`) | argv + `shell=False`, no pipe shell |
| `tools/security_scan.py` | falso positivo (scanner) | pattern/testi dello scanner stesso |
| `tools/internal_security_audit.py` | falso positivo (scanner) | pattern regex di audit |

## Triage rapido requests/os_system
| Pattern | Classificazione | Nota |
|---|---|---|
| `requests` (2 ex-hit) | falso positivo | parole "requests" nel testo, non libreria HTTP; pattern audit stretto |
| `os_system` (2 hit) | falso positivo (scanner) | pattern negli scanner stessi |

## Triage eval_exec (2026-12-30, evidence)
| File | Classificazione | Nota |
|---|---|---|
| `CORE/external_benchmark.py` | ✅ hardening (`615854f`) | eval sandboxata con AST allowlist + builtins vuoti; blocca call/name non consentiti |
| `CORE/worker_prompt.py:44/84` | falso positivo | stringhe esempio prompt con `app.exec()` Qt |
| `CORE/auditor.py:42` | falso positivo | testo policy |
| `CORE/ast_scanner.py:34/35/137` | falso positivo | commenti/scanner |
| `GUI/*.py` (`exec()`) | falso positivo | Qt `QDialog.exec()/QMenu.exec()/app.exec()` (event loop), non Python `eval/exec` |
| `GUI/chat_panel.py:1340` | rischio controllato | eval AST-whitelist + builtins vuoti (grafico 3D) |
| `GUI/chat_panel.py:1863,1917` | rischio controllato | eval AST-whitelist + builtins vuoti (calc/chart) |

## Stato
- shell_true/os_system: triage iniziale fatto; `ollama_low_vram_check.py` fixato.
- eval_exec: triage aggiornato; `external_benchmark.py` hardenato. Residui reali vincolati: 3 eval in `GUI/chat_panel.py` (AST whitelist + no builtins) e `sysadmin_verify.py` shell=True controllato.
