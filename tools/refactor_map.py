#!/usr/bin/env python3
"""Mappa deterministica del codebase per refactoring (GUI/framework/tools).

Crea un DB SQLite con snapshot + tabelle (file, simboli, import, riferimenti,
connessioni Qt) per fare query prima di rinominare/spostare/cambiare interfacce.

Uso:
  .venv/bin/python tools/refactor_map.py scan --root . --out data/state/refactor_map.sqlite
  .venv/bin/python tools/refactor_map.py query --db data/state/refactor_map.sqlite --name _send_command
  .venv/bin/python tools/refactor_map.py query --db data/state/refactor_map.sqlite --file GUI/cc_shell.py
  .venv/bin/python tools/refactor_map.py summary --db data/state/refactor_map.sqlite
"""
from __future__ import annotations

import argparse
import ast
import datetime as dt
import hashlib
import json
import sqlite3
from pathlib import Path

SKIP_DIRS = {'.git', '.venv', '__pycache__', '.pytest_cache', 'node_modules', '.mypy_cache', '.ruff_cache'}
TEXT_EXTS = {'.py', '.qss', '.md', '.json', '.toml', '.yml', '.yaml', '.desktop', '.sh'}


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8', errors='ignore')).hexdigest()


def _iter_files(root: Path):
    for p in sorted(root.rglob('*')):
        if not p.is_file():
            continue
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if p.suffix.lower() not in TEXT_EXTS:
            continue
        yield p


def _connect(db: Path) -> sqlite3.Connection:
    db.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(db))
    con.execute('PRAGMA journal_mode=WAL')
    con.execute('PRAGMA foreign_keys=ON')
    return con


def _init(con: sqlite3.Connection) -> None:
    con.executescript('''
    CREATE TABLE IF NOT EXISTS snapshots (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT NOT NULL,
        root TEXT NOT NULL,
        notes TEXT
    );
    CREATE TABLE IF NOT EXISTS files (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        snapshot_id INTEGER NOT NULL,
        path TEXT NOT NULL,
        kind TEXT NOT NULL,
        lines INTEGER NOT NULL,
        sha256 TEXT NOT NULL,
        FOREIGN KEY(snapshot_id) REFERENCES snapshots(id)
    );
    CREATE TABLE IF NOT EXISTS symbols (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        snapshot_id INTEGER NOT NULL,
        file_id INTEGER NOT NULL,
        kind TEXT NOT NULL,
        name TEXT NOT NULL,
        qualname TEXT NOT NULL,
        lineno INTEGER,
        end_lineno INTEGER,
        signature TEXT,
        FOREIGN KEY(snapshot_id) REFERENCES snapshots(id),
        FOREIGN KEY(file_id) REFERENCES files(id)
    );
    CREATE TABLE IF NOT EXISTS imports (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        snapshot_id INTEGER NOT NULL,
        file_id INTEGER NOT NULL,
        module TEXT,
        name TEXT,
        alias TEXT,
        lineno INTEGER,
        FOREIGN KEY(snapshot_id) REFERENCES snapshots(id),
        FOREIGN KEY(file_id) REFERENCES files(id)
    );
    CREATE TABLE IF NOT EXISTS refs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        snapshot_id INTEGER NOT NULL,
        file_id INTEGER NOT NULL,
        symbol_name TEXT NOT NULL,
        ref_kind TEXT NOT NULL,
        lineno INTEGER,
        context TEXT,
        FOREIGN KEY(snapshot_id) REFERENCES snapshots(id),
        FOREIGN KEY(file_id) REFERENCES files(id)
    );
    CREATE TABLE IF NOT EXISTS qt_connections (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        snapshot_id INTEGER NOT NULL,
        file_id INTEGER NOT NULL,
        lineno INTEGER,
        signal TEXT,
        slot TEXT,
        context TEXT,
        FOREIGN KEY(snapshot_id) REFERENCES snapshots(id),
        FOREIGN KEY(file_id) REFERENCES files(id)
    );
    CREATE INDEX IF NOT EXISTS idx_files_snapshot_path ON files(snapshot_id, path);
    CREATE INDEX IF NOT EXISTS idx_symbols_name ON symbols(snapshot_id, name);
    CREATE INDEX IF NOT EXISTS idx_symbols_qualname ON symbols(snapshot_id, qualname);
    CREATE INDEX IF NOT EXISTS idx_refs_name ON refs(snapshot_id, symbol_name);
    CREATE INDEX IF NOT EXISTS idx_qt_slot ON qt_connections(snapshot_id, slot);
    ''')


def _sig(node: ast.AST) -> str | None:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        args = []
        for a in list(node.args.posonlyargs) + list(node.args.args):
            args.append(a.arg)
        if node.args.vararg:
            args.append('*' + node.args.vararg.arg)
        for a in node.args.kwonlyargs:
            args.append(a.arg)
        if node.args.kwarg:
            args.append('**' + node.args.kwarg.arg)
        return '(' + ', '.join(args) + ')'
    return None


def _scan_py(con: sqlite3.Connection, snapshot_id: int, file_id: int, text: str, rel: str) -> None:
    try:
        tree = ast.parse(text)
    except Exception:
        return

    # symbols
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            con.execute(
                'INSERT INTO symbols(snapshot_id,file_id,kind,name,qualname,lineno,end_lineno,signature) VALUES (?,?,?,?,?,?,?,?)',
                (snapshot_id, file_id, 'class', node.name, node.name, node.lineno, getattr(node, 'end_lineno', None), None))
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    qn = f'{node.name}.{item.name}'
                    con.execute(
                        'INSERT INTO symbols(snapshot_id,file_id,kind,name,qualname,lineno,end_lineno,signature) VALUES (?,?,?,?,?,?,?,?)',
                        (snapshot_id, file_id, 'method', item.name, qn, item.lineno, getattr(item, 'end_lineno', None), _sig(item)))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            con.execute(
                'INSERT INTO symbols(snapshot_id,file_id,kind,name,qualname,lineno,end_lineno,signature) VALUES (?,?,?,?,?,?,?,?)',
                (snapshot_id, file_id, 'function', node.name, node.name, node.lineno, getattr(node, 'end_lineno', None), _sig(node)))

    # imports
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                con.execute('INSERT INTO imports(snapshot_id,file_id,module,name,alias,lineno) VALUES (?,?,?,?,?,?)',
                            (snapshot_id, file_id, a.name, a.name, a.asname, node.lineno))
        elif isinstance(node, ast.ImportFrom):
            mod = node.module
            for a in node.names:
                con.execute('INSERT INTO imports(snapshot_id,file_id,module,name,alias,lineno) VALUES (?,?,?,?,?,?)',
                            (snapshot_id, file_id, mod, a.name, a.asname, node.lineno))

    # refs / qt connections
    lines = text.splitlines()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = None
            ref_kind = 'call'
            if isinstance(node.func, ast.Name):
                name = node.func.id
            elif isinstance(node.func, ast.Attribute):
                name = node.func.attr
                ref_kind = 'attr_call'
                # Qt connect pattern: something.signal.connect(slot)
                if name == 'connect' and isinstance(node.func.value, ast.Attribute):
                    sig = node.func.value.attr
                    slot = None
                    if node.args:
                        a0 = node.args[0]
                        if isinstance(a0, ast.Attribute):
                            slot = a0.attr
                        elif isinstance(a0, ast.Name):
                            slot = a0.id
                    ctx = lines[node.lineno-1].strip()[:240] if 0 <= node.lineno-1 < len(lines) else ''
                    con.execute('INSERT INTO qt_connections(snapshot_id,file_id,lineno,signal,slot,context) VALUES (?,?,?,?,?,?)',
                                (snapshot_id, file_id, node.lineno, sig, slot, ctx))
            if name:
                ctx = lines[node.lineno-1].strip()[:240] if 0 <= node.lineno-1 < len(lines) else ''
                con.execute('INSERT INTO refs(snapshot_id,file_id,symbol_name,ref_kind,lineno,context) VALUES (?,?,?,?,?,?)',
                            (snapshot_id, file_id, name, ref_kind, node.lineno, ctx))
        elif isinstance(node, ast.Attribute):
            # attribute usage (best-effort, noisy but useful for refactor search)
            if isinstance(node.ctx, (ast.Load, ast.Store)):
                ctx = lines[node.lineno-1].strip()[:240] if hasattr(node, 'lineno') and 0 <= node.lineno-1 < len(lines) else ''
                con.execute('INSERT INTO refs(snapshot_id,file_id,symbol_name,ref_kind,lineno,context) VALUES (?,?,?,?,?,?)',
                            (snapshot_id, file_id, node.attr, 'attr', getattr(node, 'lineno', None), ctx))


def cmd_scan(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    db = Path(args.out)
    con = _connect(db)
    _init(con)
    cur = con.execute('INSERT INTO snapshots(created_at,root,notes) VALUES (?,?,?)',
                      (dt.datetime.now().isoformat(timespec='seconds'), str(root), args.notes or ''))
    snapshot_id = cur.lastrowid
    n_files = n_syms = 0
    for p in _iter_files(root):
        rel = p.relative_to(root).as_posix()
        try:
            text = p.read_text(encoding='utf-8', errors='ignore')
        except Exception:
            continue
        kind = p.suffix.lower().lstrip('.') or 'txt'
        cur = con.execute('INSERT INTO files(snapshot_id,path,kind,lines,sha256) VALUES (?,?,?,?,?)',
                          (snapshot_id, rel, kind, text.count('\n') + 1, _sha256(text)))
        file_id = cur.lastrowid
        n_files += 1
        if p.suffix.lower() == '.py':
            before = con.total_changes
            _scan_py(con, snapshot_id, file_id, text, rel)
            n_syms += max(0, con.total_changes - before)
    con.commit()
    # summary row
    files = con.execute('SELECT COUNT(*) FROM files WHERE snapshot_id=?', (snapshot_id,)).fetchone()[0]
    syms = con.execute('SELECT COUNT(*) FROM symbols WHERE snapshot_id=?', (snapshot_id,)).fetchone()[0]
    refs = con.execute('SELECT COUNT(*) FROM refs WHERE snapshot_id=?', (snapshot_id,)).fetchone()[0]
    qtc = con.execute('SELECT COUNT(*) FROM qt_connections WHERE snapshot_id=?', (snapshot_id,)).fetchone()[0]
    con.close()
    print(json.dumps({
        'ok': True,
        'db': str(db),
        'snapshot_id': snapshot_id,
        'root': str(root),
        'files': files,
        'symbols': syms,
        'refs': refs,
        'qt_connections': qtc,
    }, ensure_ascii=False))
    return 0


def _latest_snapshot(con: sqlite3.Connection) -> int | None:
    row = con.execute('SELECT id FROM snapshots ORDER BY id DESC LIMIT 1').fetchone()
    return row[0] if row else None


def cmd_summary(args: argparse.Namespace) -> int:
    con = _connect(Path(args.db))
    _init(con)
    sid = args.snapshot or _latest_snapshot(con)
    if not sid:
        print('no snapshots')
        return 1
    row = con.execute('SELECT id,created_at,root,notes FROM snapshots WHERE id=?', (sid,)).fetchone()
    print(f"snapshot={row[0]} created_at={row[1]} root={row[2]}")
    count_queries = {
        'files': 'SELECT COUNT(*) FROM files WHERE snapshot_id=?',
        'symbols': 'SELECT COUNT(*) FROM symbols WHERE snapshot_id=?',
        'imports': 'SELECT COUNT(*) FROM imports WHERE snapshot_id=?',
        'refs': 'SELECT COUNT(*) FROM refs WHERE snapshot_id=?',
        'qt_connections': 'SELECT COUNT(*) FROM qt_connections WHERE snapshot_id=?',
    }
    for table, q in count_queries.items():
        n = con.execute(q, (sid,)).fetchone()[0]
        print(f"{table}={n}")
    print('\nTop symbols by refs:')
    for name, n in con.execute('''
        SELECT symbol_name, COUNT(*) c FROM refs WHERE snapshot_id=? 
        GROUP BY symbol_name ORDER BY c DESC LIMIT 20
    ''', (sid,)):
        print(f"  {n:5d}  {name}")
    con.close()
    return 0


def cmd_query(args: argparse.Namespace) -> int:
    con = _connect(Path(args.db))
    _init(con)
    sid = args.snapshot or _latest_snapshot(con)
    if not sid:
        print('no snapshots')
        return 1
    if args.name:
        print(f"== symbols name={args.name}")
        for r in con.execute('''SELECT f.path,s.kind,s.qualname,s.lineno,s.signature FROM symbols s
            JOIN files f ON f.id=s.file_id WHERE s.snapshot_id=? AND s.name=? ORDER BY f.path,s.lineno''', (sid,args.name)):
            print(f"  {r[0]}:{r[3]}  {r[1]}  {r[2]}{r[4] or ''}")
        print(f"== refs name={args.name}")
        for r in con.execute('''SELECT f.path,r.ref_kind,r.lineno,r.context FROM refs r
            JOIN files f ON f.id=r.file_id WHERE r.snapshot_id=? AND r.symbol_name=? ORDER BY f.path,r.lineno LIMIT ?''', (sid,args.name,args.limit)):
            print(f"  {r[0]}:{r[2]}  {r[1]}  {r[3]}")
        print(f"== qt connections slot/signal={args.name}")
        for r in con.execute('''SELECT f.path,q.lineno,q.signal,q.slot,q.context FROM qt_connections q
            JOIN files f ON f.id=q.file_id WHERE q.snapshot_id=? AND (q.slot=? OR q.signal=?) ORDER BY f.path,q.lineno LIMIT ?''', (sid,args.name,args.name,args.limit)):
            print(f"  {r[0]}:{r[1]}  signal={r[2]} slot={r[3]}  {r[4]}")
    if args.file:
        print(f"== file={args.file}")
        for r in con.execute('''SELECT kind,qualname,lineno,signature FROM symbols s
            JOIN files f ON f.id=s.file_id WHERE s.snapshot_id=? AND f.path=? ORDER BY s.lineno''', (sid,args.file)):
            print(f"  {r[2]}  {r[0]}  {r[1]}{r[3] or ''}")
    con.close()
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('scan', help='Scansiona root e crea snapshot nel DB')
    p.add_argument('--root', default='.')
    p.add_argument('--out', default='data/state/refactor_map.sqlite')
    p.add_argument('--notes', default='')
    p.set_defaults(fn=cmd_scan)

    p = sub.add_parser('summary', help='Riepilogo snapshot')
    p.add_argument('--db', default='data/state/refactor_map.sqlite')
    p.add_argument('--snapshot', type=int)
    p.set_defaults(fn=cmd_summary)

    p = sub.add_parser('query', help='Cerca simbolo o file')
    p.add_argument('--db', default='data/state/refactor_map.sqlite')
    p.add_argument('--snapshot', type=int)
    p.add_argument('--name')
    p.add_argument('--file')
    p.add_argument('--limit', type=int, default=200)
    p.set_defaults(fn=cmd_query)

    args = ap.parse_args()
    return args.fn(args)


if __name__ == '__main__':
    raise SystemExit(main())
