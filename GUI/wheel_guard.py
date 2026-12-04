"""GUI/wheel_guard.py — anti-scroll accidentale (KDE).

Su KDE (e in Qt in generale) la rotellina del mouse su un ``QComboBox``
cambia la voce selezionata, su ``QSpinBox``/``QDoubleSpinBox`` il valore e
su uno slider il cursore. Quando si scorre la pagina con la rotellina e il
cursore finisce sopra un controllo, si cambiano impostazioni senza volerlo
(es. il modello LLM in basso).

``WheelGuard`` è un event filter applicazione-level che:
- inoltra sempre la rotellina alla ``QScrollArea`` che contiene il controllo,
  così la pagina scorre e il valore non cambia;
- se non c'è una scroll area, ignora l'evento (nessuna modifica accidentale).

I controlli si modificano con click/tastiera (menu del combo, frecce dello
spinbox), non con la rotellina. Le ``QScrollBar`` sono escluse: devono
sempre scorrere normalmente.
"""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import QEvent, QObject
from PyQt6.QtWidgets import (
    QAbstractScrollArea, QAbstractSlider, QAbstractSpinBox, QApplication,
    QComboBox, QScrollBar, QWidget,
)

# Controlli che Qt permette di modificare con la rotellina.
_WHEEL_SENSITIVE = (QComboBox, QAbstractSpinBox, QAbstractSlider)


class WheelGuard(QObject):
    """Event filter: la rotellina scorre la pagina, non cambia i controlli."""

    def eventFilter(self, obj, event) -> bool:  # type: ignore[override]
        try:
            if event.type() != QEvent.Type.Wheel:
                return False
            if not isinstance(obj, _WHEEL_SENSITIVE):
                return False
            # Le scrollbar non sono "impostazioni": devono funzionare sempre.
            if isinstance(obj, QScrollBar):
                return False
            # Inoltra la rotellina alla scroll area contenitrice: la pagina
            # scorre anche se il cursore è sopra un combo/spin/slider.
            parent = obj.parentWidget() if isinstance(obj, QWidget) else None
            while parent is not None:
                if isinstance(parent, QAbstractScrollArea):
                    QApplication.sendEvent(parent.viewport(), event)
                    return True
                parent = parent.parentWidget()
            # Nessuna scroll area: ignora l'evento (niente modifiche).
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
