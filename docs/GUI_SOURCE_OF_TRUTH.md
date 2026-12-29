# GUI — Sorgente di verità

## Entrypoint ufficiale (attuale)
- **`byte_swarmy_gui_3_original.py`** (root) — GUI principale.
- Desktop launcher: `Byteswarmy.desktop` punta a `cd /home/wildlux/Documents/byte-swarmy && exec .venv/bin/python byte_swarmy_gui_3_original.py`.

## Backup/supporto
- **`GUI/control_center.py`** — ControlCenter/backup (non entrypoint desktop).
- **`CLAUDE/byte_swarmy_gui_3_original.py`** — backup/prototipo di riferimento.
- **`CLAUDE/byte_swarmy_gui_3_original_aligned.py`** — copia allineata/prototipo.

## Regola pratica
- Nuove modifiche GUI: partire da `byte_swarmy_gui_3_original.py` (entrypoint) salvo richiesta esplicita su ControlCenter.
- Se si tocca ControlCenter, trattarlo come backup/compatibilità e non rompere GUI3.
- Prima di promuovere una copia CLAUDE, diff + smoke offscreen + QA desktop.
