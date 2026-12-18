---
name: gui-smoke
description: "Smoke test/demo GUI PyQt6 byte-swarmy in offscreen (screenshot/log/metriche) per verificare regressioni visive/funzionali. Usa per cambi GUI."
---

# GUI smoke (PyQt6)

## Obiettivo
Verifica rapida riproducibile (no claim pixel-perfect senza evidenza).

## Workflow
1. Esegui in offscreen: `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q --tb=no <test_gui...>`
2. Per demo manuale/script: avvia componente minimo, cattura screenshot/log via strumenti esistenti (`tools/gui_probe.py` se applicabile).
3. Controlla: crash/traceback, widget chiave presente, segnali base, layout non rotto.
4. Allegare evidenza: path screenshot/log, test passati.

## Regole
- Non bloccare UI thread; test deterministici.
- Non dichiarare "fix grafico" senza screenshot/test.
