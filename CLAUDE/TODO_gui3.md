# GUI3 TODO

- [x] 1. Play/Stop: allineare stato/azione a logica originale (running/paused/stopped)
- [x] 2. Command bar: slash command base (/help /chat /logs /info /clear) + mention già presenti
- [x] 3. Menu azioni: accesso rapido log/backup/code explorer/cartella progetto
- [x] 4. Persistenza layout: geometria finestra + pagina selezionata + stato maximized (nessuno splitter in gui3)
- [x] 5. Debug GUI: toggle Ctrl+Shift+D + hook a debug bar mixin originale (best-effort) + info log categorizzati
- [x] 6. Editor file integrato: preferisce overlay editor originale (`_show_file_editor`) con fallback viewer interno
- [~] 7. Metriche monitor: heartbeat/refresh monitor + live/approval/completamento + _tick_metrics mixin (parità 1:1 dipende da widget monitor originale)
- [x] 8. Deduplica metodi duplicati pre-esistenti in `byte_swarmy_gui_3_original.py` (pyflakes pulito)
- [x] 9. Copia backup CLAUDE allineata al root
- [x] 10. Verifica finale (test verdi, push)
