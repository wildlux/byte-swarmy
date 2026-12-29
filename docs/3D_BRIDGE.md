# 3D Bridge (GUI3)

Stato: **launch/file-based** (nessun IPC/plugin bidirezionale).

## Cosa fa oggi
- La pagina `3D Design` in `byte_swarmy_gui_3_original.py` offre pulsanti per:
  - `Apri in Blender` (`blender [file]`)
  - `Apri in FreeCAD` (`freecad [file]`)
  - `Apri in KiCad` (`kicad [file]`)
- Il file selezionato viene passato come argomento al processo esterno (`subprocess.Popen`).
- Stato/log sono solo UI locale (`_status`, `_log_ui`).

## Limiti
- Nessun protocollo IPC (socket/DBus/RPC) tra ByteSwarmy e tool 3D.
- Nessuna sincronizzazione bidirezionale (modifiche in Blender/FreeCAD/KiCad non tornano automaticamente).
- Nessun controllo stato avanzato oltre l'avvio processo.

## Estensione futura (se serve)
- Definire un bridge file-based strutturato (JSON manifest + export path) o IPC locale.
- Aggiungere handshake/capabilities per tool installati.
- Tenere policy sicurezza: nessun comando arbitrario, allowlist tool, path dentro progetto.
