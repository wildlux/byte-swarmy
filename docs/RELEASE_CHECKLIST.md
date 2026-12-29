# Release / CI checklist (minima)

## Gate prima di push/release
- `python -m py_compile` sui file toccati
- `.venv/bin/pyflakes` sui file toccati (0 errori)
- `git diff --check`
- `pytest` mirato sui moduli toccati
- smoke GUI offscreen quando tocchi GUI: `QT_QPA_PLATFORM=offscreen timeout 6 .venv/bin/python byte_swarmy_gui_3_original.py`

## Gate sicurezza
- `python tools/security_scan.py` (quando rilevante)
- Nessun segreto/token in commit/log
- Nessun path fuori `project/` nei tool

## Packaging / avvio
- Entrypoint: `byte_swarmy_gui_3_original.py`
- Desktop: `Byteswarmy.desktop`
- Config: `CONFIG/config.toml` (no credenziali)

## Architettura (stato)
- **Stabile**: CORE runtime (`worker`, `orchestrator`, `tool_*`), config, test mirati.
- **Sperimentale**: GUI3 refactor/moduli nuovi, bridge 3D, feature non coperte da QA desktop.
- **Deprecato/backup**: copie CLAUDE prototipo, ControlCenter come backup (non entrypoint).

## Evidenza richiesta
- comando eseguito
- exit code / conteggio test
- commit hash
