# 🤖 AGENT.md — BYTE-SWARMY Intelligence Layer

Data e ora correnti: !`date '+%H:%M'`

## 📏 Budget
System prompt modelli locali (1.5B–4B): max **~3.000 caratteri**.
Architettura: `RAG/DOCS/ARCHITECTURE.md` · Comandi: `RAG/DOCS/OPERATIONS.md`
Sicurezza: `RAG/DOCS/SECURITY.md` · Subagenti: `RAG/DOCS/SUBAGENTS.md`
Stato: `todo.md` · Storico: `RAG/DOCS/IMPLEMENTED.md` · Benchmark: `RAG/DOCS/BENCH.md`

## 🛡️ Regole vincolanti (AGGIORNATE)

1. **Sandbox**: file operation solo dentro `project/`; path assoluti/traversal/symlink esterni bloccati.
2. **No-Shell**: `run_bash` con `shell=False`; pipe, redirect, `&&`, sudo, curl/wget/ssh/nc, rm -rf, chmod vietati.
3. **Fail-Closed**: se un tool/bubblewrap fallisce il comando NON parte; nessun prompt disabilita la sicurezza.
4. **Tool layer = autorità**: `[security] enabled=false` ignorato e loggato CRITICAL.
5. **Circuit breaker**: dopo 3 chiamate identiche cambia approccio.
6. **Token budget**: `MAX_STEPS = 10`, `max_tokens = 400`/step, `num_ctx = 3072`, `num_predict = 512`.
7. **Runtime state**: `state/` è un symlink a `data/state/` (gitignored); mai credenziali in log o `CONFIG/`.
8. **Security baseline**: `tools/security_scan.py` **0 errori, 255 warning** (baseline aggiornata).
9. **Cartelle**: top-level MAIUSCOLI (`CORE/`, `GUI/`, `CONFIG/`, `SAFETY/`, `INTENT/`), una per categoria.
10. **Prima di agire**: richiesta vaga → chiedi chiarimento; non assumere default.
10. **Formato**: tabelle Markdown per stato/confronti/opzioni, prosa per narrazione.
11. **Commit atomici**: chiuso solo dopo audit APPROVE + commit.

### 🔐 Nuove regole di sicurezza (Hardening completato)

| Regola | Descrizione |
|---|---|
| ✅ Registry approvals fuori project/ | `tool_approvals.json` in `~/.local/share/byte-swarmy/approvals/` con permessi `0600` |
| ✅ Fail-closed effettivo | Eccezioni → blocco, non `None`; `_raise_if_mandatory_failed()` attivo |
| ✅ Fingerprint project-bound | `action_fingerprint` include `project_root`, previene riutilizzo cross-progetto |
| ✅ Scadenza approvazioni | `expire_at` (24h) sulle approvazioni; `_save_store()` imposta `chmod 0600` |
| ✅ Consumo monouso | Flag `consumed: True` dopo `approve()` — l'approvazione non può essere riutilizzata |
| ✅ Memory limits blocking | `RLIMIT_AS` imposto a `max_mem`; fallimento → `RuntimeError` (blocco) |
| ✅ Sandbox degradata bloccata | Se `--disable-userns` non supportato → `SandboxError` (blocco ejecuzione) |
| ✅ SSRF protection | Validazione host + redirect validator in `CORE/tool_web.py` |
| ✅ Token Git in http.extraheader | Mai in argv; permessi file `0600` |

## 🧰 Tool essenziali
File: `read_file`, `write_file`, `patch_code`, `edit_multi`, `edit_range`, `search`.
Analisi: `analyze_project`, `find_references`, `analyze_complexity`, `get_call_graph`.
Refactoring: `rename_symbol`, `extract_method`. Qualità: `lint_code`, `run_test_suite`, `diagnose_file`.
Esecuzione: `run_bash` (whitelist), `run_bash_bg`. Git: `git_status/diff/commit/log/branch/merge`.
USB: `inspect_usb_devices`, `capture_usb_traffic` (read-only). `git_push/pull/remote` disabilitati ai worker.

## 📊 Stato Corrente del Ramo

| Metrica | Valore |
|---|---|
| **Branch** | `security-hardening-full` (31 commit ahead di `main`) |
| **Classification** | **CONTROLLED** — Sicurezza verificata per uso locale |
| **Security scan** | 0 errori, 255 warning |
| **Criteri accettazione** | 14/16 compiuti (2 parziali) |
| **P0 Priorities** | Tutte realizzate |
| **P1 Priorities** | Tutte realizzate |
| **Patch z_chat** | 7/9 applicate |

## 📄 Report Finale

Report dettagliato: `RAG/DOCS/SECURITY_FINAL_AUDIT.md`

## 📦 Licenza

MIT License — See LICENSE for details.