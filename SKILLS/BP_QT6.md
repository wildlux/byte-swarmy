---
id: BP_QT6
title: Best practice Qt6/PyQt6 (checklist)
keywords: best practice qt6, buone pratiche qt6, linee guida qt6, qt6 best practices, code review qt6, architettura qt6, checklist qt6, pyqt6 best practices
---
# Best practice — Qt6/PyQt6

Usa questa checklist per review, architettura o linee guida Qt6.

## Lifecycle
- Una sola QApplication; `app.exec()` (mai `exec_()`).
- `show()` prima di `exec()`; chiusura con `sys.exit(app.exec())`.
- Segnali `pyqtSignal` a livello di classe; connect dopo la creazione.

## Thread e UI
- Mai toccare widget da un thread worker: usa segnali o QThreadPool.
- Operazioni lunghe fuori dal thread GUI; progresso e cancel via segnali.
- `deleteLater()` per oggetti temporanei; gestisci `closeEvent`.

## Layout e qualità
- Layout espliciti (QVBox/QHBox/QGrid), niente geometrie fisse.
- Separa UI e logica (model/view, segnali); niente business logic in `__init__`.
- Test offscreen con `QT_QPA_PLATFORM=offscreen`.
- Errori mostrati all'utente e loggati; mai `except: pass`.

## Anti-pattern
- `time.sleep()` nel thread GUI.
- PyQt5/PySide mescolati a PyQt6.
- Widget creati o distrutti da thread worker.
- Lambda che catturano variabili mutevoli nei connect.

## Done
Compila, parte offscreen, segnali collegati, chiusura pulita, zero warning Qt.
