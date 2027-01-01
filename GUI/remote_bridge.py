"""remote_bridge.py — ponte remoto per simulare i pulsanti della GUI.

Servizio IN ASCOLTO dentro il processo Qt: un `QLocalServer` (socket Unix
locale, solo lo stesso utente) riceve comandi JSON riga-per-riga:

    {"op": "list"}                              → inventario pulsanti
    {"op": "click", "id": "..."}                → click per id univoco
    {"op": "click", "text": "..."}              → click per testo (contiene)
    {"op": "click", "index": 3}                 → click per posizione
    {"op": "list-plugins"}                      → plugin + errori dipendenze
    {"op": "toggle-plugin", "id": "...", "enabled": false} → toggle persistente
    {"op": "screenshot", "path": "/tmp/x.png"}  → grab della finestra

Client ufficiale: `tools/gui_remote.py` (subcommand list/click/screenshot).

Zero thread dedicati: dispatch via segnale newConnection sull'event loop
Qt — nessun blocco del main thread. Abilitato di default; per disattivare:
env BYTE_SWARMY_REMOTE=0.

NOTA SUL SOCKET: su Linux, `QLocalSocket.connectToServer("nome-corto")`
passa il nome a `QLocalServer::fullServerName()` che lo risolve via
`QStandardPaths::RuntimeLocation` ($XDG_RUNTIME_DIR). Se quella risoluzione
ritorna stringa vuota (offscreen, platform plugin mancante, dir non
scrivibile) Qt stampa "Invalid name" e non connette. Usiamo SEMPRE un path
assoluto: la risoluzione viene saltata e il socket è deterministico.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from PyQt6.QtCore import QObject, QByteArray
from PyQt6.QtNetwork import QLocalServer
from PyQt6.QtWidgets import (
    QFrame, QLabel, QPushButton, QTabWidget, QToolButton, QWidget,
)

SOCKET_BASENAME = "byte-swarmy-remote"
_CHUNK_LIMIT = 64 * 1024


def _remote_token() -> str:
    tok = os.environ.get("BYTE_SWARMY_REMOTE_TOKEN", "").strip()
    if tok:
        return tok
    xdg = os.environ.get("XDG_RUNTIME_DIR", "").strip()
    if xdg:
        p = Path(xdg) / "byte-swarmy-remote.token"
        try:
            if p.exists():
                return p.read_text(encoding="utf-8").strip()
        except Exception:
            return ""
    return ""


def _socket_path(basename: str = SOCKET_BASENAME) -> str:
    """Path assoluto del socket Unix.

    Ordine di risoluzione:
      1. env BYTE_SWARMY_REMOTE_SOCKET (escape hatch esplicito);
      2. $XDG_RUNTIME_DIR/<basename>.sock — tmpfs per-user, 0700, pulito
         al logout. È la sede canonica e raccomandata;
      3. /tmp/<basename>.<uid>.sock — fallback se XDG_RUNTIME_DIR manca
         o non è scrivibile (es. test CI, container minimali).

    Path assoluti → `QLocalServer.fullServerName()` ritorna il path così
    com'è, mai vuoto → niente più "Invalid name".
    """
    explicit = os.environ.get("BYTE_SWARMY_REMOTE_SOCKET", "").strip()
    if explicit:
        return explicit

    xdg = os.environ.get("XDG_RUNTIME_DIR", "").strip()
    if xdg and Path(xdg).is_dir() and os.access(xdg, os.W_OK):
        return str(Path(xdg) / f"{basename}.sock")

    return f"/tmp/{basename}.{os.getuid()}.sock"


# Path risolto a import-time: server e client lo condividono deterministicamente.
SOCKET_PATH = _socket_path()
# Alias legacy per il client (tools/gui_remote.py) e i log.
BRIDGE_NAME = SOCKET_PATH


def _slug(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return slug or "btn"


class ButtonBridge(QObject):
    """Inventario e simulazione click dei pulsanti della finestra."""

    def __init__(self, window: QWidget, socket_path: Optional[str] = None,
                 plugin_registry=None) -> None:
        super().__init__(window)   # parent Qt: vive finché vive la finestra
        self._window = window
        self._server: Optional[QLocalServer] = None
        self._sock: Dict[Any, dict] = {}   # socket -> buffer stato parziale
        self._path: str = socket_path or SOCKET_PATH
        self._alive = True
        self._plugins_registry = plugin_registry
        self.destroyed.connect(lambda: setattr(self, "_alive", False))
        self.listen(self._path)

    # ── Server ──────────────────────────────────────────────────────
    def listen(self, path: str) -> bool:
        """Mette il server in ascolto su `path` (assoluto).

        Ritorna True se il bind è riuscito. Se il path è occupato da un
        socket stantio di un'altra istanza, prova un fallback con pid.
        """
        if self._try_listen(path):
            return True
        # Fallback: istanza multipla / socket occupato da un altro processo.
        return self._try_listen(f"{path}.{os.getpid()}")

    def _try_listen(self, path: str) -> bool:
        # Path assoluto → removeServer trova il file vero (con nome corto,
        # se la risoluzione Qt falliva, non lo trovava e listen crashava).
        QLocalServer.removeServer(path)
        srv = QLocalServer(self)
        srv.newConnection.connect(self._on_connection)
        if srv.listen(path):
            self._server = srv
            self._path = path
            try:
                os.chmod(path, 0o600)
            except Exception:
                pass
            return True
        srv.deleteLater()
        return False

    @property
    def name(self) -> str:
        """Path assoluto del socket in ascolto (o "" se non in ascolto)."""
        return self._path if self._server is not None else ""

    def close(self) -> None:
        """Arresta il server e disconnette i client ancora aperti."""
        self._alive = False
        for sock in list(self._sock):
            try:
                sock.disconnectFromServer()
            except RuntimeError:
                pass
        self._sock.clear()
        if self._server is not None:
            try:
                self._server.close()
                self._server.deleteLater()
            except RuntimeError:
                pass
            self._server = None

    # ── Inventario ──────────────────────────────────────────────────
    def _buttons(self) -> List[type]:
        out: List[type] = list(self._window.findChildren(QPushButton))
        out += list(self._window.findChildren(QToolButton))
        return out

    def _targets(self) -> List[tuple]:
        """[(base_id, occorrenza_n, pulsante)] — fonte unica di id."""
        seen: Dict[str, int] = {}
        out: List[tuple] = []
        for i, b in enumerate(self._buttons()):
            base = b.objectName() or _slug(b.text() or "") or f"btn{i}"
            n = seen.get(base, 0)
            seen[base] = n + 1
            out.append((base, n, b))
        return out

    def _inventory(self) -> List[Dict[str, Any]]:
        inv: List[Dict[str, Any]] = []
        for i, (base, n, b) in enumerate(self._targets()):
            text = (b.text() or "").strip().replace("\n", " ")
            inv.append({
                "id": base if n == 0 else f"{base}#{n}",
                "index": i,
                "text": text,
                "object_name": b.objectName(),
                "enabled": b.isEnabled(),
                "checkable": b.isCheckable(),
                "checked": b.isChecked(),
                "visible": b.isVisible(),
            })
        return inv

    # ── Card cliccabili (Plancia) ───────────────────────────────────
    def _cards(self) -> List[QWidget]:
        """QFrame#card con segnale ``clicked`` (PlanciaCard).

        La Plancia non usa QPushButton: senza questo elenco le card non
        sono raggiungibili dal bridge e la navigazione non è testabile
        da remoto.
        """
        out: List[QWidget] = []
        for card in self._window.findChildren(QFrame):
            if card.objectName() != "card":
                continue
            sig = getattr(card, "clicked", None)
            if sig is None or not hasattr(sig, "emit"):
                continue
            out.append(card)
        return out

    @staticmethod
    def _card_title(card: QWidget) -> str:
        for lbl in card.findChildren(QLabel):
            text = (lbl.text() or "").strip()
            if text:
                return text.replace("\n", " ")
        return card.objectName() or "card"

    def _card_inventory(self) -> List[Dict[str, Any]]:
        inv: List[Dict[str, Any]] = []
        for i, card in enumerate(self._cards()):
            inv.append({
                "index": i,
                "title": self._card_title(card),
                "enabled": card.isEnabled(),
                "visible": card.isVisible(),
            })
        return inv

    def _find_card(self, cmd: Dict[str, Any]) -> Optional[QWidget]:
        cards = self._cards()
        index = cmd.get("index")
        if isinstance(index, int) and 0 <= index < len(cards):
            return cards[index]
        text = cmd.get("text") or cmd.get("title")
        if text is not None:
            needle = str(text).lower()
            for card in cards:
                if needle in self._card_title(card).lower():
                    return card
        return None

    # ── Schede (QTabWidget) ─────────────────────────────────────────
    def _tab_widgets(self) -> List[QTabWidget]:
        return [t for t in self._window.findChildren(QTabWidget)
                if t.isVisible()]

    def _tab_inventory(self) -> List[Dict[str, Any]]:
        inv: List[Dict[str, Any]] = []
        for wi, tw in enumerate(self._tab_widgets()):
            for i in range(tw.count()):
                if not tw.isTabVisible(i):
                    continue
                inv.append({
                    "widget": wi,
                    "index": i,
                    "text": (tw.tabText(i) or "").replace("&", ""),
                    "current": tw.currentIndex() == i,
                })
        return inv

    def _find_tab(self, cmd: Dict[str, Any]) -> Optional[tuple]:
        widgets = self._tab_widgets()
        only = cmd.get("widget")
        text = cmd.get("text")
        idx = cmd.get("index")
        if text is not None:
            needle = str(text).lower()
            for wi, tw in enumerate(widgets):
                if isinstance(only, int) and wi != only:
                    continue
                for i in range(tw.count()):
                    if not tw.isTabVisible(i):
                        continue
                    if needle in (tw.tabText(i) or "").lower():
                        return tw, i
            return None
        if isinstance(idx, int):
            wi = only if isinstance(only, int) else 0
            if 0 <= wi < len(widgets):
                tw = widgets[wi]
                if 0 <= idx < tw.count() and tw.isTabVisible(idx):
                    return tw, idx
        return None

    # ── Plugin (A6) ─────────────────────────────────────────────────
    def _get_plugin_registry(self):
        if self._plugins_registry is None:
            from CORE.plugins import PluginRegistry
            self._plugins_registry = PluginRegistry()
        return self._plugins_registry

    def _plugin_inventory(self) -> Dict[str, Any]:
        try:
            result = self._get_plugin_registry().scan()
        except Exception as exc:  # fail-open: il bridge non deve crashare
            return {"ok": False, "error": f"plugin non leggibili: {exc}"}
        plugins = []
        for p in result.get("plugins", []):
            plugins.append({
                "id": p["id"],
                "name": p.get("name", p["id"]),
                "version": p.get("version", ""),
                "enabled": bool(p.get("enabled", True)),
                "tools": list(p.get("tools") or []),
                "skills": list(p.get("skills") or []),
                "path": p.get("path", ""),
            })
        return {"ok": True, "plugins": plugins,
                "errors": result.get("errors", [])}

    def _toggle_plugin(self, cmd: Dict[str, Any]) -> Dict[str, Any]:
        plugin_id = str(cmd.get("id") or cmd.get("plugin_id") or "").strip()
        if not plugin_id:
            return {"ok": False, "error": "id plugin mancante"}
        registry = self._get_plugin_registry()
        try:
            result = registry.scan()
        except Exception as exc:
            return {"ok": False, "error": f"plugin non leggibili: {exc}"}
        plugin = next(
            (p for p in result.get("plugins", []) if p["id"] == plugin_id),
            None)
        if plugin is None:
            return {"ok": False, "error": f"plugin '{plugin_id}' non trovato"}
        enabled = cmd.get("enabled")
        if enabled is None:
            enabled = not bool(plugin.get("enabled", True))
        enabled = bool(enabled)
        try:
            registry.set_enabled(plugin_id, enabled)
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": True, "id": plugin_id, "enabled": enabled}

    # ── Dispatch comandi ────────────────────────────────────────────
    def _handle(self, cmd: Dict[str, Any]) -> Dict[str, Any]:
        expected = _remote_token()
        if expected:
            import hmac
            got = str(cmd.get("token") or "")
            if not hmac.compare_digest(got, expected):
                return {"ok": False, "error": "unauthorized"}
        op = str(cmd.get("op", ""))
        if op == "list":
            return {"ok": True, "buttons": self._inventory(),
                    "cards": self._card_inventory(),
                    "tabs": self._tab_inventory()}
        if op in ("list-plugins", "list_plugins"):
            return self._plugin_inventory()
        if op in ("toggle-plugin", "toggle_plugin"):
            return self._toggle_plugin(cmd)
        if op == "click":
            b = self._find_target(cmd)
            if b is None:
                return {"ok": False, "error": "pulsante non trovato"}
            if not b.isEnabled():
                label = (b.text().strip() or b.objectName()
                         or f"index {self._buttons().index(b)}")
                return {"ok": False,
                        "error": f"'{label}' è disabilitato"}
            b.click()
            return {"ok": True, "clicked": (b.text() or b.objectName())}
        if op == "click_card":
            card = self._find_card(cmd)
            if card is None:
                return {"ok": False, "error": "card non trovata"}
            if not card.isEnabled():
                return {"ok": False, "error": "card disabilitata"}
            card.clicked.emit()
            return {"ok": True, "clicked": self._card_title(card)}
        if op == "click_tab":
            found = self._find_tab(cmd)
            if found is None:
                return {"ok": False, "error": "scheda non trovata"}
            tw, idx = found
            tw.setCurrentIndex(idx)
            return {"ok": True, "clicked": (tw.tabText(idx) or "").strip()}
        if op == "screenshot":
            path = str(cmd.get("path", ""))
            if not path:
                return {"ok": False, "error": "path mancante"}
            # SEC-007: screenshot solo in path sicuri (no arbitrary file write)
            raw = Path(path)
            if not raw.is_absolute() or raw.suffix.lower() != ".png":
                return {"ok": False, "error": "path screenshot non consentito (serve path assoluto .png)"}
            allowed_roots = [Path("/tmp")]
            xdg = os.environ.get("XDG_RUNTIME_DIR", "").strip()
            if xdg:
                allowed_roots.append(Path(xdg))
            try:
                resolved = raw.resolve()
            except Exception:
                return {"ok": False, "error": "path screenshot non valido"}
            if any(part.is_symlink() for part in [raw, *raw.parents]):
                return {"ok": False, "error": "path screenshot con symlink non consentito"}
            if not any(str(resolved).startswith(str(r.resolve()) + os.sep) or resolved == r.resolve() for r in allowed_roots):
                return {"ok": False, "error": "path screenshot fuori da directory sicura"}
            pm = self._window.grab()
            ok = bool(pm.save(str(resolved))) if pm else False
            return {"ok": ok, "path": str(resolved),
                    "size": [pm.width(), pm.height()] if pm else None}
        return {"ok": False, "error": f"op sconosciuta: {op!r}"}

    def _find_target(self, cmd: Dict[str, Any]) -> Optional[QWidget]:
        bid = cmd.get("id")
        if bid is not None:
            want_base, want_n = str(bid), 0
            if "#" in want_base:
                want_base, want_n = want_base.split("#", 1)
                want_n = int(want_n) if want_n.isdigit() else 0
            for base, n, b in self._targets():
                if base == want_base and n == want_n:
                    return b
            return None
        text = cmd.get("text")
        if text is not None:
            matches = [b for b in self._buttons()
                       if str(text) in b.text()]
            return matches[0] if matches else None
        index = cmd.get("index")
        if isinstance(index, int) and 0 <= index < len(self._buttons()):
            return self._buttons()[index]
        return None

    # ── Socket I/O (event-driven) ───────────────────────────────────
    def _on_connection(self) -> None:
        if self._server is None:
            return
        while self._server.hasPendingConnections():
            sock = self._server.nextPendingConnection()
            if sock is None:
                continue
            self._sock[sock] = {"buf": bytearray()}
            sock.readyRead.connect(lambda s=sock: self._on_read(s))
            sock.disconnected.connect(lambda s=sock: self._on_closed(s))

    def _on_read(self, sock: Any) -> None:
        if not self._alive:
            return
        st = self._sock.get(sock)
        if st is None:
            return
        data: QByteArray = sock.readAll()
        st["buf"] += bytes(data)
        if len(st["buf"]) > _CHUNK_LIMIT:
            sock.write(b'{"ok":false,"error":"payload troppo grande"}\n')
            st["buf"].clear()
            return
        while b"\n" in st["buf"]:
            line, _, rest = bytes(st["buf"]).partition(b"\n")
            st["buf"] = bytearray(rest)
            if not line.strip():
                continue
            try:
                cmd = json.loads(line.decode("utf-8"))
                resp = self._handle(cmd if isinstance(cmd, dict) else {})
            except json.JSONDecodeError as e:
                resp = {"ok": False, "error": f"json invalido: {e}"}
            sock.write((json.dumps(resp, ensure_ascii=False) + "\n")
                       .encode("utf-8"))
            sock.flush()

    def _on_closed(self, sock: Any) -> None:
        if not self._alive:
            return
        self._sock.pop(sock, None)
        try:
            sock.deleteLater()
        except RuntimeError:
            pass


def start_button_bridge(window: QWidget) -> Optional[ButtonBridge]:
    """Avvia il bridge sulla finestra principale del Control Center.

    Opt-out via env BYTE_SWARMY_REMOTE=0. Mai raise: la GUI deve partire
    anche se il socket locale non è disponibile (fail-open).

    Il bridge viene creato con parent=window: Qt ne gestisce il lifetime,
    niente reference esterna da conservare a mano.
    """
    if os.environ.get("BYTE_SWARMY_REMOTE", "1").strip() == "0":
        return None
    try:
        bridge = ButtonBridge(window)
        if bridge.name:
            print(f"[remote-bridge] in ascolto su '{bridge.name}' "
                  f"(tools/gui_remote.py)", file=sys.stderr)
        return bridge
    except Exception as e:   # pragma: no cover - fail-open per la GUI
        print(f"[remote-bridge] non disponibile: {e}", file=sys.stderr)
        return None
