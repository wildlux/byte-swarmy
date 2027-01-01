#!/usr/bin/env python
"""gui_remote.py — client del ponte remoto dei pulsanti della GUI.

Uso:
    .venv/bin/python tools/gui_remote.py list                     # inventario
    .venv/bin/python tools/gui_remote.py click avvia              # click per id
    .venv/bin/python tools/gui_remote.py click --text "Avvia"     # per testo
    .venv/bin/python tools/gui_remote.py click --index 5          # per posizione
    .venv/bin/python tools/gui_remote.py click-card --text "Attori"  # card Plancia
    .venv/bin/python tools/gui_remote.py click-tab --text "LLM"   # scheda
    .venv/bin/python tools/gui_remote.py list-plugins             # plugin + errori
    .venv/bin/python tools/gui_remote.py toggle-plugin py-gui --off
    .venv/bin/python tools/gui_remote.py screenshot /tmp/g.png    # grab finestra
    .venv/bin/python tools/gui_remote.py <cmd> --raw              # solo JSON

Il servizio è dentro la GUI (QLocalServer, vedi GUI/remote_bridge.py):
la GUI deve essere attiva. Socket: vedi SOCKET_PATH in remote_bridge
($XDG_RUNTIME_DIR/byte-swarmy-remote.sock di default).
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Dict, Optional

from PyQt6.QtNetwork import QLocalSocket

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))
from GUI.remote_bridge import SOCKET_PATH  # noqa: E402

TIMEOUT_MS = 4000


def _remote_token() -> str:
    import os
    tok = os.environ.get("BYTE_SWARMY_REMOTE_TOKEN", "").strip()
    if tok:
        return tok
    xdg = os.environ.get("XDG_RUNTIME_DIR", "").strip()
    if xdg:
        p = __import__("pathlib").Path(xdg) / "byte-swarmy-remote.token"
        try:
            if p.exists():
                return p.read_text(encoding="utf-8").strip()
        except Exception:
            return ""
    return ""


def _roundtrip(cmd: Dict[str, Any], raw: bool = False) -> int:
    sock = QLocalSocket()
    # Path assoluto → fullServerName() non viene risolto da Qt, mai "Invalid name".
    sock.connectToServer(SOCKET_PATH)
    if not sock.waitForConnected(TIMEOUT_MS):
        print(f"❌ GUI non raggiungibile su '{SOCKET_PATH}' "
              f"({sock.errorString()}).", file=sys.stderr)
        print("   Avvia la GUI con ./byte-swarm.sh gui (bridge attivo di default).",
              file=sys.stderr)
        return 2

    cmd = dict(cmd)
    tok = _remote_token()
    if tok:
        cmd.setdefault("token", tok)
    payload = (json.dumps(cmd) + "\n").encode("utf-8")
    sock.write(payload)
    sock.flush()

    buf = b""
    while b"\n" not in buf:
        if not sock.waitForReadyRead(TIMEOUT_MS):
            print(f"❌ Nessuna risposta dalla GUI "
                  f"({sock.errorString()}).", file=sys.stderr)
            return 3
        buf += bytes(sock.readAll())

    line, _, _ = buf.partition(b"\n")
    try:
        resp = json.loads(line.decode("utf-8"))
    except json.JSONDecodeError as e:
        print(f"❌ Risposta non JSON: {e}\n{line[:200]!r}", file=sys.stderr)
        return 3

    sock.disconnectFromServer()

    if raw:
        print(json.dumps(resp, ensure_ascii=False, indent=2))
        return 0 if resp.get("ok") else 1

    # Umano
    if cmd.get("op") == "list":
        for b in resp.get("buttons", []):
            flag = "✓" if b["enabled"] else "✗"
            mark = "☑" if b.get("checked") else " "
            extra = f" aria={b['object_name']}" if b["object_name"] else ""
            print(f"  [{flag}][{mark}] {b['id']:<40} «{b['text'][:46]}»{extra}")
        n = len(resp.get("buttons", []))
        print(f"  ({n} pulsanti — simula con: click <id>)")
        cards = resp.get("cards", [])
        if cards:
            print("  — card cliccabili (Plancia) —")
            for c in cards:
                flag = "✓" if c["enabled"] else "✗"
                print(f"  [{flag}] card#{c['index']:<3} «{c['title'][:50]}»")
            print("  (simula con: click-card --text \"<titolo>\")")
        tabs = resp.get("tabs", [])
        if tabs:
            print("  — schede visibili (QTabWidget) —")
            for t in tabs:
                mark = "●" if t["current"] else " "
                print(f"  [{mark}] tab#{t['widget']}:{t['index']:<2} «{t['text'][:40]}»")
            print("  (simula con: click-tab --text \"<titolo>\")")
        return 0

    if cmd.get("op") in ("list-plugins", "list_plugins"):
        for p in resp.get("plugins", []):
            mark = "☑" if p.get("enabled") else "☐"
            print(f"  [{mark}] {p['id']:<28} v{p.get('version', '?'):<8} "
                  f"«{str(p.get('name', ''))[:40]}»")
        for err in resp.get("errors", []):
            print(f"  ⚠️  {err.get('path', '?')}: {err.get('error', '?')}")
        print(f"  ({len(resp.get('plugins', []))} plugin — "
              f"toggle con: toggle-plugin <id> --on|--off)")
        return 0 if resp.get("ok") else 1

    if resp.get("ok"):
        print(f"✅ {json.dumps(resp, ensure_ascii=False)}")
        return 0
    print(f"❌ {resp.get('error', 'errore')}", file=sys.stderr)
    return 1


def main(argv: Optional[list] = None) -> int:
    # QCoreApplication serve per risolvere i nomi dei socket locali;
    # core (non GUI) basta per il client sincrono.
    from PyQt6.QtCore import QCoreApplication
    if QCoreApplication.instance() is None:
        QCoreApplication(sys.argv)

    p = argparse.ArgumentParser(description="Client ponte pulsanti GUI")
    p.add_argument("--raw", action="store_true", help="output JSON puro")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="inventario pulsanti")

    c = sub.add_parser("click", help="simula un click")
    g = c.add_mutually_exclusive_group(required=True)
    g.add_argument("id", nargs="?", help="id dell'inventario")
    g.add_argument("--text", help="match sul testo del pulsante")
    g.add_argument("--index", type=int, help="posizione nell'inventario")

    cc = sub.add_parser("click-card", help="click su una card della Plancia")
    gcc = cc.add_mutually_exclusive_group(required=True)
    gcc.add_argument("--text", help="match sul titolo della card")
    gcc.add_argument("--index", type=int, help="posizione nell'inventario card")

    ct = sub.add_parser("click-tab", help="attiva una scheda QTabWidget")
    gct = ct.add_mutually_exclusive_group(required=True)
    gct.add_argument("--text", help="match sul titolo della scheda")
    gct.add_argument("--index", type=int, help="indice della scheda")
    ct.add_argument("--widget", type=int, help="indice del QTabWidget visibile")

    sub.add_parser("list-plugins", help="elenco plugin e dipendenze mancanti")

    tp = sub.add_parser("toggle-plugin", help="abilita/disabilita un plugin")
    tp.add_argument("plugin_id", help="id del plugin (cartella in PLUGINS/)")
    tg = tp.add_mutually_exclusive_group()
    tg.add_argument("--on", action="store_true", help="abilita")
    tg.add_argument("--off", action="store_true", help="disabilita")

    s = sub.add_parser("screenshot", help="grab della finestra")
    s.add_argument("path", help="file PNG di destinazione")

    a = p.parse_args(argv)
    if a.cmd == "list":
        return _roundtrip({"op": "list"}, a.raw)
    if a.cmd == "click":
        body: Dict[str, Any] = {"op": "click"}
        if a.id is not None:
            body["id"] = a.id
        elif a.text is not None:
            body["text"] = a.text
        else:
            body["index"] = a.index
        return _roundtrip(body, a.raw)
    if a.cmd == "click-card":
        body = {"op": "click_card"}
        if a.text is not None:
            body["text"] = a.text
        else:
            body["index"] = a.index
        return _roundtrip(body, a.raw)
    if a.cmd == "click-tab":
        body = {"op": "click_tab"}
        if a.text is not None:
            body["text"] = a.text
        else:
            body["index"] = a.index
            if a.widget is not None:
                body["widget"] = a.widget
        return _roundtrip(body, a.raw)
    if a.cmd == "list-plugins":
        return _roundtrip({"op": "list-plugins"}, a.raw)
    if a.cmd == "toggle-plugin":
        body = {"op": "toggle-plugin", "id": a.plugin_id}
        if a.on:
            body["enabled"] = True
        elif a.off:
            body["enabled"] = False
        return _roundtrip(body, a.raw)
    if a.cmd == "screenshot":
        return _roundtrip({"op": "screenshot", "path": a.path})
    return 2


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
