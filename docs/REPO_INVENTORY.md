# Repo Inventory (byte-swarmy)

Snapshot operativo (2026-12-28). Obiettivo: ridurre monoliti, centralizzare error handling, pulire duplicati.

## Monoliti principali (codice attivo)

| File | Righe | Note | Azione |
|---|---:|---|---|
| `byte_swarmy_gui_3_original.py` | ~2990 | GUI3 prototipo; `__init__` ancora grande | continuare estrazione handler in `GUI/gui3_ui.py` |
| `GUI/file_tree_drawer.py` | 2333 | `_show_task_details` molto grande | spezzare in renderer sezioni |
| `CORE/orchestrator.py` | 1625 | `_tick`/`__init__` grandi | estrarre fasi/init helper |
| `CORE/hardware_detector.py` | 1616 | detect grande | estrarre probe per categoria |
| `CORE/worker.py` | 1519 | `execute` monolite critico | solo refactor a fasi con test |
| `GUI/actors_panel.py` | 1259 | builder sezioni | estrarre sezioni |
| `GUI/settings_panel.py` | 1212 | pannello grande | estrarre tab/sezioni |
| `GUI/task_scheduler_panel.py` | 913 | pannello grande | estrarre tab/sezioni |

## Error handling / crash

- Centralizzato: `CORE/crash_guard.py` (`install`, `install_for_file`).
- Cablato: `byte_swarmy_gui_3_original.py`, `GUI/control_center.py`, `CORE/orchestrator.py`, 77 script in `tools/`.
- Da valutare: moduli con `__main__` di debug in `CORE/GUI/INTENT` (solo se usati come entrypoint).

## Duplicati / archivi

| Percorso | Stato | Azione suggerita |
|---|---|---|
| `CLAUDE/byte_swarmy_gui_3_original.py` | backup allineato GUI3 | tenere finché GUI3 non sostituisce GUI principale |
| `CLAUDE/byte_swarmy_gui_3_original_aligned.py` | copia allineata | valutare rimozione dopo stabilizzazione |
| `CLAUDE/old_gui/*` | prototipi vecchi tracciati | archiviare fuori root o lasciare in `CLAUDE/old_gui` (già isolati) |
| `tests/archiviati/*` | test/gui vecchi archiviati | mantenere archiviati; non eseguire come suite attiva |
| `GUI/control_center.py` + `GUI/cc_*.py` | GUI principale modularizzata | riferimento per parità GUI3 |

## Sporchi locali (non committare senza review)

- `GUI/actors_panel.py`, `GUI/center_area.py`, `tools/refactor_map.py`, `RAG/DOCS/grafici/miglioramenti.svg`
- untracked: `.opencode/skill/refactor-map/`, `GUI/style_butterfly.qss`, `GUI/theme/style_guida.qss`, `GUI/theme/svg_converted.qss`, `GUI/utils/`

## Regole pulizia

- Una leva alla volta; py_compile + test mirati prima del commit.
- Non cancellare archiviati senza conferma.
- Non committare file sporchi non correlati.
- Log/stato runtime (`logs/`, `data/state/`) non vanno trattati come sorgente.
