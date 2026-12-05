"""Pannello RAG documenti — ingestione, elenco, ricerca."""
from __future__ import annotations

import json

from PyQt6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QVBoxLayout, QWidget,
)

from GUI.panel_kit import make_button, panel_header


class RagDocsPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._build_ui()
        self._refresh()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)
        self._status = QLabel("")
        self._status.setStyleSheet("color: #64748b; font-size: 11px;")
        self._status.setWordWrap(True)
        layout.addLayout(panel_header("RAG Documenti", self._back_to_main, right=[self._status]))

        info = QLabel("Inserisci documenti nel RAG locale (RAG/ingested). Ricercabili da tool/skill/LLM.")
        info.setWordWrap(True)
        info.setStyleSheet("color: #475569; font-size: 12px;")
        layout.addWidget(info)

        row = QHBoxLayout()
        row.addWidget(make_button("➕ Ingest documento", callback=self._ingest))
        row.addWidget(make_button("🔄 Aggiorna elenco", callback=self._refresh))
        row.addStretch(1)
        layout.addLayout(row)

        body = QHBoxLayout()
        body.setSpacing(8)

        left = QVBoxLayout()
        left.addWidget(QLabel("Documenti ingestati:"))
        self._list = QPlainTextEdit()
        self._list.setReadOnly(True)
        left.addWidget(self._list, 1)
        body.addLayout(left, 2)

        right = QVBoxLayout()
        srow = QHBoxLayout()
        self._query = QLineEdit()
        self._query.setPlaceholderText("Cerca nei documenti RAG…")
        srow.addWidget(self._query, 1)
        srow.addWidget(make_button("🔎 Cerca", callback=self._search))
        right.addLayout(srow)
        right.addWidget(QLabel("Risultati:"))
        self._results = QPlainTextEdit()
        self._results.setReadOnly(True)
        self._results.setPlaceholderText("Risultati ricerca…")
        right.addWidget(self._results, 1)
        body.addLayout(right, 3)

        layout.addLayout(body, 1)

    def _refresh(self) -> None:
        try:
            from CORE.rag_store import list_docs
            docs = list_docs()
            lines = [f"{d.doc_id} | {d.name} | {d.chars} chars | {d.added_at}" for d in docs]
            self._list.setPlainText("\n".join(lines) if lines else "(nessun documento)")
            self._status.setText(f"{len(docs)} documenti")
        except Exception as e:
            self._status.setText(f"⚠ {e}")

    def _ingest(self) -> None:
        name, _ = QFileDialog.getOpenFileName(self, "Seleziona documento da inserire nel RAG")
        if not name:
            return
        try:
            from CORE.rag_store import ingest
            meta = ingest(name)
            self._status.setText(f"✅ Ingestito: {meta.name} ({meta.doc_id})")
            self._refresh()
        except Exception as e:
            self._status.setText(f"⚠ {e}")

    def _search(self) -> None:
        q = self._query.text().strip()
        if not q:
            return
        try:
            from CORE.rag_store import search
            hits = search(q, k=5)
            self._results.setPlainText(json.dumps(hits, ensure_ascii=False, indent=2))
            self._status.setText(f"{len(hits)} risultati")
        except Exception as e:
            self._status.setText(f"⚠ {e}")

    def _back_to_main(self):
        p = self.parent()
        while p and not hasattr(p, "back_to_main"):
            p = p.parent()
        if p and hasattr(p, "back_to_main"):
            p.back_to_main()
