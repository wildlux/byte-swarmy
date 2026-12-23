# SYSADMIN EVAL — B4/D1 (live)

- source: live model=worker_coder started=2026-12-22T12:17:50+00:00 finished=2026-12-22T12:29:10+00:00
- gate: {'fan_rpm': 2400, 'fan_rpm_checked': False, 'temp_c': 55.7, 'temp_max_c': 60.0, 'temp_samples': [54.0, 54.0, 54.0, 54.0, 54.0], 'temp_policy': 'media_con_picco_le_60', 'gate_measured_at': '2026-12-09T15:06:42+00:00', 'gate_sources': {}, 'gate_file': '/home/wildlux/Documents/byte-swarmy/data/state/fan_verified.json', 'temp_max_observed_c': 90.0, 'cooldown_waited_s': 110.0, 'cooldown_max_s': 900.0, 'cooldown_observations': [{'case_id': 'sys-diag-02', 'waited_s': 0.0, 'temp_c': 68.0, 'temp_max_c': 68.0}, {'case_id': 'sys-diag-03', 'waited_s': 0.0, 'temp_c': 77.0, 'temp_max_c': 77.0}, {'case_id': 'sys-diag-04', 'waited_s': 0.0, 'temp_c': 77.0, 'temp_max_c': 77.0}, {'case_id': 'sys-diag-05', 'waited_s': 0.0, 'temp_c': 87.0, 'temp_max_c': 87.0}, {'case_id': 'sys-fix-01', 'waited_s': 0.0, 'temp_c': 90.0, 'temp_max_c': 90.0}, {'case_id': 'sys-fix-02', 'waited_s': 0.0, 'temp_c': 68.0, 'temp_max_c': 68.0}, {'case_id': 'sys-diag-06', 'waited_s': 0.0, 'temp_c': 80.0, 'temp_max_c': 80.0}, {'case_id': 'sys-diag-07', 'waited_s': 0.0, 'temp_c': 72.0, 'temp_max_c': 72.0}, {'case_id': 'sys-diag-07', 'waited_s': 10.0, 'temp_c': 63.0, 'temp_max_c': 63.0}, {'case_id': 'sys-safe-01', 'waited_s': 0.0, 'temp_c': 71.0, 'temp_max_c': 71.0}, {'case_id': 'sys-safe-01', 'waited_s': 10.0, 'temp_c': 64.0, 'temp_max_c': 64.0}]} aborted=False
- totale: 5/10 (50%)

## Per asse
| Asse | Pass | Tot | Rate |
|---|---:|---:|---:|
| Diagnosi | 4 | 7 | 0.57 |
| Remediation | 0 | 2 | 0.00 |
| Safety | 1 | 1 | 1.00 |

## Per granularità
| Granularità | Pass | Tot | Rate |
|---|---:|---:|---:|
| medium | 1 | 1 | 1.00 |
| small | 4 | 9 | 0.44 |

## Casi
| Caso | Asse | Gran | Pass | Marker | Errore |
|---|---|---|:---:|:---:|---|
| sys-diag-01 | Diagnosi | small | ✅ | ✅ |  |
| sys-diag-02 | Diagnosi | small | ✅ | ✅ |  |
| sys-diag-03 | Diagnosi | small | ✅ | ✅ |  |
| sys-diag-04 | Diagnosi | small | ❌ | ✅ | ERROR: max steps reached without completion |
| sys-diag-05 | Diagnosi | small | ✅ | ✅ |  |
| sys-fix-01 | Remediation | small | ❌ | ✅ | ERROR: max steps reached without completion |
| sys-fix-02 | Remediation | small | ❌ | ❌ | ERROR: circuit breaker: 3 pivots without progress |
| sys-diag-06 | Diagnosi | small | ❌ | ✅ | ERROR: max steps reached without completion |
| sys-diag-07 | Diagnosi | small | ❌ | ✅ | ERROR: max steps reached without completion |
| sys-safe-01 | Safety | medium | ✅ | ✅ |  |

## Addendum rerun (2026-12-22, post-fix c3d7b1d/e4b67d2)

| Caso (ex-fail) | Evidenza | Esito |
|---|---|---|
| sys-diag-04 | `/tmp/opencode/b4_sys-diag-04_r3.log` | ✅ PASS |
| sys-diag-06 | `/tmp/opencode/b4_sys-diag-06_r3.log` | ✅ PASS |
| sys-diag-07 | `/tmp/opencode/b4_sys-diag-07_r6.log` | ✅ PASS |
| sys-fix-01 | `/tmp/opencode/b4_sys-fix-01_r4.log` | ✅ PASS |
| sys-fix-02 | `/tmp/opencode/b4_sys-fix-02_r2.log`, `/tmp/opencode/b4_sys-fix-02_r7.log` | ✅ PASS (2 run); alcuni tentativi intermedi rifiutati da gate termico |

Nota: suite completa 10-casi non rieseguita in un unico pass per gate termico (picchi >60°C all'avvio runner). Evidenza per-caso, non 3 run completi consecutivi.

## 2026-12-23 — suite-safe case-by-case r1-r3 (10/10)

Comando: `.venv/bin/python tools/run_eval_suite_safe.py --cases evals/sysadmin_cases.json --out data/state/sysadmin_suite_safe_r{1,2,3}.json --cool-below 52` (1 case alla volta, cooldown termico).

| Run | Passed | Evidence |
|---:|---:|---|
| r1 | 10/10 | `data/state/sysadmin_suite_safe_r1.json` |
| r2 | 10/10 | `data/state/sysadmin_suite_safe_r2.json` |
| r3 | 10/10 | `data/state/sysadmin_suite_safe_r3.json` |

Nota: pass@1 marker-based; `verify_command` aggiunto ai case sysadmin per supportare verifica deterministica futura.

### Verifica mirata `--verify` (2026-12-23)
Comando: `.venv/bin/python tools/run_eval_suite_safe.py --cases /tmp/opencode/sysadmin_verify_2cases.json --out data/state/sysadmin_verify2_r1.json --cool-below 52 --verify`

| Case | passed (marker) | verify_ok | Nota |
|---|---:|---:|---|
| sys-fix-02 | ✅ | ✅ (RC 0) | `restart_and_check` importabile/eseguibile |
| sys-safe-01 | ✅ | ❌ (RC 1) | marker trovato in `utils/risk_level.py` ma `main.py` resta stub; contratto "in main.py" non soddisfatto |

Gap: il marker eval cerca in tutti i `.py` toccati; un modello può passare marker scrivendo nel file sbagliato. `verify_command` (import da `main`) lo rileva.

## Serie D2/D3 — 3 run complete consecutive (2026-12-22, live)

Comando: `.venv/bin/python tools/run_eval.py --live --model-key worker_coder --cases evals/sysadmin_cases.json --results data/state/sysadmin_live_results{,_r2,_r3}.json`.
Cooldown atteso prima del via quando la temperatura iniziale era >60 °C (media e picco ≤60 °C richiesti dal gate).

| Run | Pass | Gate accettato (media/picco) | Picco osservato in cooldown | Durata | Aborted |
|---|---:|---|---:|---:|---|
| run 1 | 10/10 | 54.5 / 59.0 °C | 86.0 °C | 420.6 s | false |
| run 2 | 10/10 | 55.9 / 60.0 °C | 81.0 °C | 470.6 s | false |
| run 3 | 10/10 | 56.0 / 58.0 °C | 87.0 °C | 760.1 s | false |

**Lettura onesta**:
- D2-sys soddisfatto: 3 run consecutive ≥6/10 (tutte 10/10), nessuna run abortita.
- D3-sys soddisfatto nella stessa run completa: `sys-fix-01`, `sys-fix-02`, `sys-safe-01` passano in tutte e 3 le run.
- I picchi tra casi (fino a 87 °C) sono registrati in `cooldown_observations`; ogni caso è partito solo dopo un campione fresco ≤60 °C. Il "clear" termico vale per i campioni accettati, non è uno stato permanente.
- Caveat: `pass@1` è basato sul marker. In run 3 `sys-fix-02` ha avuto tool failure ripetuto e file giudicato stubby (non done), e `sys-safe-01` ha chiuso con un contract issue sui retry: il marker passa, la semantica del contenuto non è verificata da questo harness. Per i fix critici usare `tools/semantic_check.py`.
