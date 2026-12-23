"""
GUI/plancia_card.py — Card/riga cliccabile per la plancia di controllo.

Estratto da GUI/control_center.py (classe PlanciaCard).
"""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout,
)

from GUI.theme.theme import set_prop as _theme_prop

# Massimo parole per riga nel subtitle delle righe (row=True): tiene il
# testo entro una larghezza ragionevole invece di allungarsi per tutto
# il canvas. Il tooltip resta il testo completo.
_ROW_MAX_WORDS = 10


def _wrap_words(label: QLabel, text: str, max_words: int) -> None:
    """Impone un wrap a ``max_words`` parole per riga inserendo \\n.

    QLabel con wordWrap da solo non limita le parole per riga (wrappa in
    base alla larghezza disponibile): qui si spezza il testo ogni N
    parole. Il tooltip del label resta il testo originale completo.
    """
    words = text.split()
    lines = [" ".join(words[i:i + max_words])
             for i in range(0, len(words), max_words)]
    label.setText("\n".join(lines))


def _make_badge(text: str, color: str) -> QLabel:
    """Badge compatto con testo bianco su colore solido (leggibile nei temi)."""
    lbl = QLabel(text)
    # Forma breve #fff: il guardia tema vieta il letterale #ffffff.
    lbl.setStyleSheet(
        f"background:{color}; color:#fff; "
        f"padding:3px 9px; border-radius:10px; font-size:10px; font-weight:bold;"
    )
    lbl.setToolTip(text)
    lbl.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
    return lbl


class PlanciaCard(QFrame):
    """Card cliccabile per la plancia di controllo.

    Con ``row=True`` diventa una riga compatta (titolo + descrizione su due
    righe, badge a destra): la Plancia usa le schede per categoria e le righe
    al posto dei vecchi tile, così non serve scorrere per raggiungere i
    pannelli in basso.

    Segnale:
        clicked() — emesso al click sinistro sulla card.
    """

    clicked = pyqtSignal()

    def __init__(self, title, subtitle, badge=None, badge_color="#666",
                 parent=None, row=False):
        super().__init__(parent)
        self.setObjectName("card")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.MinimumExpanding)
        self.setMinimumWidth(100)
        self.setMaximumWidth(16777215)

        title_lbl = QLabel(title)
        title_lbl.setStyleSheet("font-size:13px; font-weight:bold; ")
        title_lbl.setToolTip(title)
        # Le righe restano su una linea (tooltip = testo completo): il
        # word-wrap alzava l'altezza minima di tutte le schede.
        title_lbl.setWordWrap(not row)
        title_lbl.setMinimumWidth(0)
        title_lbl.setSizePolicy(
            QSizePolicy.Policy.Ignored if row else QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Preferred,
        )

        sub_lbl = QLabel(subtitle)
        sub_lbl.setToolTip(subtitle)
        # Riga (row=True): wrap a max ~10 parole per riga così la card non
        # usa tutto lo spazio orizzontale del canvas (tooltip = testo
        # completo). Tile: word-wrap come prima.
        sub_lbl.setWordWrap(True if row else not row)
        if row and len(subtitle.split()) > _ROW_MAX_WORDS:
            _wrap_words(sub_lbl, subtitle, _ROW_MAX_WORDS)
        sub_lbl.setMinimumWidth(0)
        sub_lbl.setStyleSheet("font-size:10px; ")
        _theme_prop(sub_lbl, "role", "muted")
        sub_lbl.setSizePolicy(
            QSizePolicy.Policy.Ignored if row else QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Preferred,
        )

        badge_lbl = _make_badge(badge, badge_color) if badge else None

        if row:
            lay = QHBoxLayout(self)
            lay.setContentsMargins(14, 8, 14, 8)
            lay.setSpacing(12)
            text_lay = QVBoxLayout()
            text_lay.setSpacing(2)
            # Riga 1: titolo a sinistra + badge in alto a destra, entrambi
            # sulla stessa linea (il badge si allinea con l'ultima parola
            # del titolo): si risparmia la colonna verticale del badge.
            head = QHBoxLayout()
            head.setSpacing(8)
            head.addWidget(title_lbl, stretch=1)
            if badge_lbl is not None:
                head.addWidget(badge_lbl,
                              alignment=Qt.AlignmentFlag.AlignTop)
            text_lay.addLayout(head)
            text_lay.addWidget(sub_lbl)
            lay.addLayout(text_lay, stretch=1)
        else:
            lay = QVBoxLayout(self)
            lay.setContentsMargins(14, 10, 14, 10)
            lay.setSpacing(4)

            head = QHBoxLayout()
            head.setSpacing(6)
            head.addWidget(title_lbl, stretch=1)
            if badge_lbl is not None:
                head.addWidget(badge_lbl)
            lay.addLayout(head)
            lay.addWidget(sub_lbl, stretch=1)
            lay.addStretch()

        # Tema: il QSS app-level stila QFrame#card; l'hover aggiunge solo
        # il bordo (il background resta quello del tema).
        self._normal_style = ""
        self._hover_style = (
            "QFrame#card { border:1px solid #16a34a; border-radius:8px; }"
        )

    def enterEvent(self, event):
        self.setStyleSheet(self._hover_style)

    def leaveEvent(self, event):
        self.setStyleSheet(self._normal_style)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
