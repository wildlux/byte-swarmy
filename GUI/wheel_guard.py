"""GUI/wheel_guard.py — anti-scroll accidentale (KDE).

Su KDE (e in Qt in generale) la rotellina del mouse su un ``QComboBox``
cambia la voce selezionata, su ``QSpinBox``/``QDoubleSpinBox`` il valore e
su uno slider il cursore. Quando si scorre la pagina con la rotellina e il
cursore finisce sopra un controllo, si cambiano impostazioni senza volerlo
(es. il modello LLM in basso).

``WheelGuard`` è un event filter applicazione-level che **ignora gli eventi
wheel sui controlli input se il controllo non ha focus**. Chi scorre la
pagina non modifica più valori; per cambiare un controllo va messo il
focus sopra (click) e poi si usa la rotellina come al solito.
"""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import QEvent, QObject
from PyQt6.QtWidgets import (
    QAbstractSlider, QAbstractSpinBox, QApplication, QComboBox, QWidget,
)

# Controlli che Qt permette di modificare con la rotellina quando hanno focus.
_WHEEL_SENSITIVE = (QComboBox, QAbstractSpinBox, QAbstractSlider)


class WheelGuard(QObject):
    """Event filter: non lasciare che la rotellina cambi controlli senza focus."""

    def eventFilter(self, obj, event) -> bool:  # type: ignore[override]
        try:
            if event.type() != QEvent.Type.Wheel:
                return False
            if not isinstance(obj, _WHEEL_SENSITIVE):
                return False
            # Se il controllo ha focus esplicito, lasciare passare.
            if isinstance(obj, QWidget) and obj.hasFocus():
                return False
            # Altrimenti ingoiare l'evento (non cambiare valore).
            return True
        except Exception:
            return False


def install_wheel_guard(app: Optional[QApplication] = None) -> WheelGuard:
    """Installa il guard sull'applicazione (o sul widget passato)."""
    target = app or QApplication.instance()
    guard = WheelGuard(target)
    if target is not None:
        target.installEventFilter(guard)
    return guard
