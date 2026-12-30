"""Pannello Plancia — scheda Miglioramenti reality check (SVG vettoriale).
Mostra `RAG/DOCS/grafici/miglioramenti.svg`, generato deterministicamente da
`tools/gen_grafici.py`, dentro un `QScrollArea`. Grafico brutal-honesty:
niente freccia verso l'alto finta, D2/Middle/Senior non promossi senza misure.
`SvgChartWidget` scala lo SVG alla larghezza disponibile mantenendo aspect
ratio; niente `setFixedSize`, niente overflow orizzontale evitabile. Scroll
verticale/horizontal `ScrollBarAsNeeded`; contenuto non viene nascosto con
`ScrollBarAlwaysOff`.
Parità GUI: `back_btn`, pulsante `🔄 Rigenera`, status/errori visibili.
"""
from __future__ import annotations
from pathlib import Path
from PyQt6.QtCore import QSize, Qt
from PyQt6.QtSvgWidgets import QSvgWidget
from PyQt6.QtWidgets import (
    QLabel, QScrollArea, QSizePolicy, QVBoxLayout, QHBoxLayout, QWidget,
)
from GUI.panel_kit import make_button


class SvgChartWidget(QSvgWidget):
    """QSvgWidget responsivo: scala width + height preservando aspect ratio."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(0)
        self.setMinimumHeight(0)
        self.setMaximumWidth(16777215)
        self.setMaximumHeight(16777215)
        policy = QSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def _native_size(self) -> QSize:
        renderer = self.renderer()
        if renderer is None:
            return QSize(1200, 1200)
        size = renderer.defaultSize()
        if size.width() > 0 and size.height() > 0:
            return size
        return QSize(1200, 1200)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt API
        return self._native_size()

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt API
        return QSize(0, 0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802 - Qt API
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802 - Qt API
        native = self._native_size()
        if width <= 0 or native.width() <= 0 or native.height() <= 0:
            return max(1, native.height())
        return max(1, round(native.height() * width / native.width()))

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().resizeEvent(event)
        width = max(1, event.size().width())
        target_height = self.heightForWidth(width)
        if target_height > 0 and self.height() != target_height:
            self.setFixedHeight(target_height)


class ImprovementsPanel(QWidget):
    """Scheda Miglioramenti: verdetto + evidenza + gap + roadmap, no hype."""
    SVG_RELPATH = Path("RAG") / "DOCS" / "grafici" / "miglioramenti.svg"

    def __init__(self, parent=None):
        super().__init__(parent)
        self._svg_path = self._resolve_svg_path()
        self._build_ui()
        self._load_svg()
    # ------------------------------------------------------------------

    def _resolve_svg_path(self) -> Path:
        """Path SVG relativo alla root del repo, indipendente dal cwd."""
        here = Path(__file__).resolve().parent.parent
        return here / self.SVG_RELPATH

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)
        self._status = QLabel("")
        self._status.setStyleSheet("color: #64748b; font-size: 13px;")
        self._status.setWordWrap(True)
        self._status.setMinimumWidth(0)
        self._status.setSizePolicy(QSizePolicy.Policy.Ignored,
                                   QSizePolicy.Policy.Preferred)
        self.btn_regen = make_button(
            "🔄 Rigenera",
            tooltip="Rigenera Reality Check SVG con tools/gen_grafici.py (deterministico, zero LLM)",
            callback=self._regenerate,
        )
        head = QHBoxLayout()
        head.setSpacing(10)
        head.addWidget(QLabel("<b style='font-size:18px;'>Miglioramenti · Reality Check</b>"))
        head.addStretch()
        head.addWidget(self._status)
        head.addWidget(self.btn_regen)
        layout.addLayout(head)
        # Strip onesto: non suggerire che documentati=verificati o test=D2.
        self._params = QLabel("")
        self._params.setWordWrap(True)
        self._params.setMinimumWidth(0)
        self._params.setStyleSheet(
            "color: #7c2d12; font-size: 14px; padding: 8px 10px; "
            "background: #fff7ed; border: 1px solid #fed7aa; "
            "border-radius: 8px;")
        layout.addWidget(self._params)
        self._refresh_params()
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setMinimumWidth(0)
        self._scroll.setSizePolicy(QSizePolicy.Policy.Expanding,
                                   QSizePolicy.Policy.Expanding)
        self._scroll.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._scroll.setStyleSheet(
            "QScrollArea { border: 1px solid #dbe4ef; border-radius: 10px; "
            "background: #f8fafc; }")
        layout.addWidget(self._scroll, 1)

    def _load_svg(self) -> None:
        """Carica SVG; fallback onesto se manca; reload forzato da bytes."""
        if self._svg_path.exists():
            data = self._svg_path.read_bytes()
            self._svg = SvgChartWidget()
            self._svg.load(data)
            native_size = self._svg.renderer().defaultSize()
            self._svg.setProperty("nativeWidth", native_size.width())
            self._svg.setProperty("nativeHeight", native_size.height())
            self._scroll.setWidget(self._svg)
            self._svg.updateGeometry()
            try:
                svg_rel = self._svg_path.relative_to(self._svg_path.parents[2])
            except ValueError:
                svg_rel = self._svg_path
            self._status.setText(
                f"{svg_rel} · SVG responsive {native_size.width()}x{native_size.height()} "
                f"· {len(data)} byte")
        else:
            self._svg = None
            msg = QLabel(
                "SVG non trovato: RAG/DOCS/grafici/miglioramenti.svg\n"
                "Premi 🔄 Rigenera (esegue tools/gen_grafici.py, zero LLM)")
            msg.setAlignment(Qt.AlignmentFlag.AlignCenter)
            msg.setWordWrap(True)
            msg.setMinimumWidth(0)
            self._scroll.setWidget(msg)
            self._status.setText("⚠ SVG mancante")
        self._refresh_params()

    def _refresh_params(self) -> None:
        """Parametri reali + verdetto non promuovibile senza misure."""
        try:
            from tools import gen_grafici as g
            repo = [
                f"Cycle storico {g.latest_cycle()}",
                f"Meccanismi documentati {g.mechanism_count()} (non tutti runtime)",
                f"Skill {g.skill_count()}",
                f"Tool {g.tool_count()}",
                f"Auto-skill {g.auto_skill_count()}",
                f"Auto-tool {g.auto_tool_count()}",
                f"Etichette {g.label_count()}",
                f"Provider cloud {g.cloud_provider_count()}",
                f"Docstring mancanti {g.missing_docstring_count()}",
            ]
            full = g.FULL_BASELINE
            verdict = (
                f"VERDETTO: D2 {g.D2_CURRENT}/{g.D2_REQUIRED_RUNS} · "
                f"Middle non raggiunto · Senior no · "
                f"S0 {g.S0_RUN['passed']}/{g.S0_RUN['total']} · "
                f"S1 subset {g.S1_SUBSET['passed']}/{g.S1_SUBSET['total']} · "
                f"full suite {full['passed']} passed / {full['failed']} failed / "
                f"{full['errors']} errors / {full['xfailed']} xfailed · "
                f"richiede 3 consecutive "
                f"≥{g.D2_REQUIRED_CASES}/{g.D2_TOTAL_CASES} + GUI "
                f"≥{g.D2_GUI_REQUIRED}/{g.D2_GUI_TOTAL}"
            )
            self._params.setText(verdict + "\n" + " · ".join(repo))
        except Exception as e:
            self._params.setText(f"Parametri non disponibili: {e}")
    # ------------------------------------------------------------------

    def _regenerate(self) -> None:
        """Rigenera SVG + ricarica; errori e output invariati/aggiornati visibili."""
        import hashlib
        import subprocess
        import sys
        import time
        root = Path(__file__).resolve().parent.parent
        script = root / "tools" / "gen_grafici.py"
        before = (self._svg_path.read_bytes()
                  if self._svg_path.exists() else b"")
        try:
            proc = subprocess.run(
                [sys.executable, str(script)],
                capture_output=True, text=True, timeout=30, cwd=str(root),
                check=False,
            )
        except Exception as e:
            self._status.setText(f"⚠ errore: {e}")
            return
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "").strip()[:120]
            self._status.setText(
                f"⚠ errore (exit {proc.returncode}): {detail}")
            return
        after = (self._svg_path.read_bytes()
                 if self._svg_path.exists() else b"")
        if not after:
            self._status.setText("⚠ errore: SVG non scritto")
            return
        changed = (hashlib.sha256(after).digest()
                   != hashlib.sha256(before).digest())
        self._load_svg()
        message = ("✅ SVG aggiornato" if changed
                   else "✅ SVG identico (nessun dato cambiato)")
        self._status.setText(
            f"{message} · {time.strftime('%H:%M:%S')} · {len(after)} byte")

    def _back_to_main(self):
        """Torna alla Plancia di controllo (walk-up sul parent tree)."""
        p = self.parent()
        while p and not hasattr(p, "back_to_main"):
            p = p.parent()
        if p and hasattr(p, "back_to_main"):
            p.back_to_main()
