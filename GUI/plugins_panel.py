"""GUI/plugins_panel.py — Pannello "Plugin" per la Plancia.

Mostra i manifest ``PLUGINS/<id>/plugin.toml|json`` con nome, versione,
tool, skill e stato abilitato. Il toggle è persistito in
``state/plugins.json``; i manifest con dipendenze mancanti (tool/skill
inesistenti, TOML rotto) restano visibili come errori, senza nascondere
gli altri plugin. Zero LLM, zero rete.
"""
from __future__ import annotations

from PyQt6.QtWidgets import (
    QCheckBox, QFrame, QHBoxLayout, QLabel, QScrollArea,
    QVBoxLayout, QWidget,
)

from GUI.panel_kit import panel_header
from GUI.theme.theme import set_prop as _theme_prop


class PluginsPanel(QWidget):
    """Pannello Plancia: elenco plugin con toggle persistente."""

    def __init__(self, registry=None, parent=None):
        super().__init__(parent)
        self.setObjectName("plugins_panel")
        self.registry = registry
        if self.registry is None:
            from CORE.plugins import PluginRegistry
            self.registry = PluginRegistry()
        self._build_ui()

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 16, 20, 16)
        outer.setSpacing(14)

        outer.addLayout(panel_header("🧩 Plugin", self._back_to_main))

        expl = QLabel(
            "Un plugin è un pacchetto di tool + skill + system prompt + "
            "permessi. Abilita/disabilita i plugin con il checkbox; lo stato "
            "è persistito. Le dipendenze mancanti sono mostrate in rosso.")
        expl.setWordWrap(True)
        _theme_prop(expl, "role", "muted")
        outer.addWidget(expl)

        self.errors_label = QLabel("")
        self.errors_label.setObjectName("plugin_errors")
        self.errors_label.setWordWrap(True)
        self.errors_label.setStyleSheet("font-size:11px; color:#dc2626;")
        self.errors_label.hide()
        outer.addWidget(self.errors_label)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(
            "QScrollArea { background:transparent; border:none; }")
        self._content = QWidget()
        self._content.setObjectName("panelScrollContent")
        self._content.setStyleSheet(
            "QWidget#panelScrollContent { background: transparent; }")
        self._content_lay = QVBoxLayout(self._content)
        self._content_lay.setSpacing(12)
        self._content_lay.setContentsMargins(0, 0, 0, 0)
        scroll.setWidget(self._content)
        outer.addWidget(scroll, stretch=1)

        self.refresh()

    def _clear(self):
        while self._content_lay.count():
            item = self._content_lay.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def refresh(self) -> None:
        """Rilegge i manifest e ricostruisce le righe (zero LLM)."""
        self._clear()
        try:
            result = self.registry.scan()
        except Exception as exc:  # fail-open: la GUI non deve crashare
            self._show_errors([{"path": "PLUGINS", "error": str(exc)}])
            return

        plugins = result.get("plugins", [])
        errors = result.get("errors", [])
        self._show_errors(errors)

        if not plugins and not errors:
            empty = QLabel("Nessun plugin in PLUGINS/.")
            _theme_prop(empty, "role", "muted")
            self._content_lay.addWidget(empty)
            self._content_lay.addStretch(1)
            return

        for plugin in sorted(plugins, key=lambda p: p["id"]):
            self._content_lay.addWidget(self._plugin_row(plugin))
        self._content_lay.addStretch(1)

    def _plugin_row(self, plugin: dict) -> QWidget:
        box = QFrame()
        box.setObjectName(f"plugin_row_{plugin['id']}")
        box.setFrameShape(QFrame.Shape.NoFrame)
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)

        top = QHBoxLayout()
        top.setSpacing(8)
        cb = QCheckBox()
        cb.setObjectName(f"plugin_toggle_{plugin['id']}")
        cb.setChecked(bool(plugin.get("enabled", True)))
        cb.toggled.connect(
            lambda checked, pid=plugin["id"]: self._on_toggle(pid, checked))
        top.addWidget(cb)

        name = QLabel(
            f"{plugin.get('name') or plugin['id']} "
            f"<span style='color:#64748b;'>v{plugin.get('version', '?')}</span>")
        name.setStyleSheet("font-size:12px; font-weight:bold;")
        top.addWidget(name)
        top.addStretch()
        lay.addLayout(top)

        desc = QLabel(str(plugin.get("description") or ""))
        desc.setWordWrap(True)
        _theme_prop(desc, "role", "muted")
        lay.addWidget(desc)

        tools = ", ".join(plugin.get("tools") or []) or "—"
        skills = ", ".join(plugin.get("skills") or []) or "—"
        meta = QLabel(f"tool: {tools}\nskill: {skills}")
        meta.setWordWrap(True)
        meta.setStyleSheet("font-size:10px; color:#64748b;")
        lay.addWidget(meta)
        return box

    def _show_errors(self, errors: list) -> None:
        if not errors:
            self.errors_label.hide()
            self.errors_label.setText("")
            return
        lines = ["⚠️ Dipendenze mancanti / manifest non validi:"]
        for err in errors:
            lines.append(f"  • {err.get('path', '?')}: {err.get('error', '?')}")
        self.errors_label.setText("\n".join(lines))
        self.errors_label.show()

    def _on_toggle(self, plugin_id: str, enabled: bool) -> None:
        try:
            self.registry.set_enabled(plugin_id, enabled)
        except Exception as exc:
            self._show_errors([{"path": plugin_id, "error": str(exc)}])

    def _back_to_main(self):
        parent = self.parent()
        while parent is not None and not hasattr(parent, "back_to_main"):
            parent = parent.parent()
        if parent is not None and hasattr(parent, "back_to_main"):
            parent.back_to_main()


__all__ = ["PluginsPanel"]
