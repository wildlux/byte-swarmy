"""GUI/panel_kit.py — componenti condivisi per i pannelli della GUI.

I pannelli ripetevano gli stessi pattern a mano:

  - header con pulsante "← Indietro alla Plancia (Backspace)" + titolo;
  - pulsanti icona trasparenti (aggiorna / aggiungi / elimina / chiudi);
  - pulsanti azione con testo ricorrente (salva, scarica, ripristina).

Qui vivono una volta sola. I pulsanti restano normali ``QPushButton``:
il bridge remoto (``GUI.remote_bridge``) e i test esistenti continuano a
trovarli e a simularne il click.
"""
from __future__ import annotations

from typing import Callable, Iterable, Optional, Union

from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from CORE.constants import (
    BTN_TRANSPARENT_DANGER_STYLE,
    BTN_TRANSPARENT_MEDIUM_STYLE,
    BTN_TRANSPARENT_SMALL_STYLE,
    BTN_TRANSPARENT_STYLE,
)
from GUI.theme.theme import set_prop

# Testo unico del pulsante di ritorno: cambiarlo qui aggiorna tutti i pannelli.
BACK_TEXT = "← Indietro alla Plancia (Backspace)"

_ICON_STYLES = {
    "plain": BTN_TRANSPARENT_STYLE,
    "danger": BTN_TRANSPARENT_DANGER_STYLE,
    "medium": BTN_TRANSPARENT_MEDIUM_STYLE,
    "small": BTN_TRANSPARENT_SMALL_STYLE,
}


def make_button(
    text: str,
    *,
    role: Optional[str] = None,
    object_name: Optional[str] = None,
    tooltip: Optional[str] = None,
    callback: Optional[Callable] = None,
    style: Optional[str] = None,
    icon_style: Optional[str] = None,
    fixed_size: Optional[Union[int, tuple[int, int]]] = None,
    min_width: Optional[int] = None,
    min_height: Optional[int] = None,
    checkable: bool = False,
    parent: Optional[QWidget] = None,
) -> QPushButton:
    """Crea un ``QPushButton`` applicando in un colpo solo le proprietà
    ricorrenti (ruolo tema, objectName, tooltip, callback, dimensione)."""
    btn = QPushButton(text, parent)

    if object_name:
        btn.setObjectName(object_name)
    if role:
        set_prop(btn, "role", role)
    if tooltip:
        btn.setToolTip(tooltip)
    if icon_style:
        style = _ICON_STYLES.get(icon_style, BTN_TRANSPARENT_STYLE)
    if style:
        btn.setStyleSheet(style)
    if fixed_size is not None:
        if isinstance(fixed_size, tuple):
            btn.setFixedSize(*fixed_size)
        else:
            btn.setFixedSize(fixed_size, fixed_size)
    if min_width is not None:
        btn.setMinimumWidth(min_width)
    if min_height is not None:
        btn.setMinimumHeight(min_height)
    if checkable:
        btn.setCheckable(True)
    if callback is not None:
        btn.clicked.connect(callback)

    return btn


def back_button(callback: Optional[Callable] = None) -> QPushButton:
    """Pulsante "Indietro alla Plancia" con lo stile del tema.

    ``objectName="back_btn"`` è richiesto dal tema e dai test di parità GUI.
    """
    return make_button(
        BACK_TEXT,
        object_name="back_btn",
        callback=callback,
    )


def panel_header(
    title: Optional[str] = None,
    back_callback: Optional[Callable] = None,
    *,
    right: Iterable[QWidget] = (),
) -> QHBoxLayout:
    """Header standard dei pannelli: indietro a sinistra, titolo centrato,
    eventuali widget aggiuntivi a destra."""
    head = QHBoxLayout()
    head.setSpacing(10)
    head.addWidget(back_button(back_callback))

    if title:
        head.addStretch()
        head.addWidget(QLabel(f"<b style='font-size:18px;'>{title}</b>"))

    head.addStretch()
    for widget in right:
        head.addWidget(widget)
    return head


def icon_button(
    icon: str,
    tooltip: str,
    callback: Optional[Callable] = None,
    *,
    danger: bool = False,
    icon_style: Optional[str] = None,
    size: Union[int, tuple[int, int]] = 28,
    object_name: Optional[str] = None,
) -> QPushButton:
    """Pulsante icona trasparente (28×28 di default) per toolbar compatte."""
    if icon_style is None:
        icon_style = "danger" if danger else "plain"
    return make_button(
        icon,
        object_name=object_name,
        tooltip=tooltip,
        callback=callback,
        icon_style=icon_style,
        fixed_size=size,
    )


def clear_button(
    callback: Optional[Callable] = None,
    *,
    tooltip: str = "Cancella ricerca",
    size: Union[int, tuple[int, int]] = 30,
    object_name: Optional[str] = None,
) -> QPushButton:
    """Pulsante "✕" per svuotare un campo di ricerca."""
    return icon_button(
        "✕",
        tooltip,
        callback,
        size=size,
        object_name=object_name,
    )
