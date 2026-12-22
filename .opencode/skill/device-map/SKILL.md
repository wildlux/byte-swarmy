---
name: device-map
description: Mappa periferiche/dispositivi hardware e virtuali (block/net/input/gpu/audio, lsusb/lspci) e suggerisce possibili applicazioni. Usa per inventario device, debug periferiche, capire se un device è virtuale o fisico.
---

# Device Map — periferiche hw/virtuali

## Regola
- **Read-only (L0)**: nessuna modifica al sistema.
- Non caricare moduli, non cambiare permessi, non montare/smontare.

## Tool
```bash
python3 tools/device_map.py            # riepilogo
python3 tools/device_map.py --json     # dettaglio JSON
python3 tools/device_map.py --kind hardware
python3 tools/device_map.py --kind virtual
```

## Output
- `kind`: `hardware` o `virtual`
- `type/subsystem/name/model`
- `suggested_apps`: usi possibili (storage, rete, audio, GPU, seriale, input, lab virtuale...)

## Fonti (best-effort)
`/sys/class/{block,net,input,drm,sound}` + `lsusb`/`lspci` se presenti.
