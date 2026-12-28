"""Edit avanzato deterministico: multi-hunk, range, preview, rollback multi-file.

Modulo senza LLM e senza rete. Normalizza specifiche di modifica, calcola i
nuovi contenuti in memoria, genera il diff unificato di anteprima e crea lo
snapshot multi-file ripristinabile con ``ToolSet.restore_snapshot(id)``.

Formato specifiche accettato da ``normalize_edits``:
- edit testuale: ``{"path": "a.py", "old": "...", "new": "...", "replace_all": false}``
- edit per range di righe (1-based, estremi inclusi):
  ``{"path": "a.py", "start": 2, "end": 3, "new": "nuovo testo\\n"}``
- raggruppato: ``{"path": "a.py", "edits": [{"old": ..., "new": ...}, ...]}``

Alias accettati: old/old_string/old_text; new/new_string/new_text/text.
"""
from __future__ import annotations

import ast
import difflib
import json
import time
import uuid
from pathlib import Path

OLD_KEYS = ("old", "old_string", "old_text")
NEW_KEYS = ("new", "new_string", "new_text", "replacement", "text", "content")
RANGE_TYPES = ("range", "lines", "line_range")


class EditSpecError(ValueError):
    """Specifica di edit non valida (nessun file deve essere modificato)."""


def _as_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "si", "on")
    return bool(value)


def _to_int(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value.strip())
    return None


def _clean_path(path: str) -> str:
    text = path.strip()
    if text.startswith("./"):
        text = text[2:]
    for prefix in ("project/", "./project/"):
        if text.startswith(prefix):
            text = text[len(prefix):]
            break
    return text


def _load_payload(edits):
    if isinstance(edits, str):
        text = edits.strip()
        try:
            return json.loads(text)
        except (json.JSONDecodeError, ValueError):
            try:
                return ast.literal_eval(text)
            except (ValueError, SyntaxError) as exc:
                raise EditSpecError(
                    "edits must be a JSON list of edit objects") from exc
    return edits


def _flatten(raw, default_path, out: list) -> None:
    if isinstance(raw, (list, tuple)):
        if len(raw) == 1 and isinstance(raw[0], (list, tuple)):
            _flatten(raw[0], default_path, out)
            return
        for item in raw:
            _flatten(item, default_path, out)
        return
    if not isinstance(raw, dict):
        raise EditSpecError(
            f"edit #{len(out) + 1}: expected an object, got {type(raw).__name__}")
    if isinstance(raw.get("edits"), list):
        group_path = raw.get("path", default_path)
        _flatten(raw["edits"], group_path, out)
        return
    if "path" not in raw:
        if default_path is None:
            raise EditSpecError(f"edit #{len(out) + 1}: missing 'path'")
        raw = dict(raw)
        raw["path"] = default_path
    out.append(raw)


def _pick(item: dict, keys: tuple) -> tuple:
    for key in keys:
        if key in item:
            return item[key], True
    return None, False



def _normalize_range_edit(idx: int, item: dict, path: str, new_value, has_new: bool) -> dict:
    if any(k in item for k in OLD_KEYS):
        raise EditSpecError(f"edit #{idx} ({path}): use either old/new or start/end, not both")
    if "range" in item:
        rng = item.get("range")
        if (isinstance(rng, (list, tuple)) and len(rng) == 2):
            start_raw, end_raw = rng
        elif isinstance(rng, str) and ":" in rng and "-" not in rng:
            start_raw, end_raw = rng.split(":", 1)
        elif isinstance(rng, str) and "-" in rng:
            start_raw, end_raw = rng.split("-", 1)
        else:
            raise EditSpecError(f"edit #{idx} ({path}): 'range' must be [start, end]")
    else:
        start_raw, end_raw = item.get("start"), item.get("end")
    start, end = _to_int(start_raw), _to_int(end_raw)
    if start is None or end is None:
        raise EditSpecError(
            f"edit #{idx} ({path}): range requires integer 'start' and 'end' "
            "(1-based, inclusive)")
    if not has_new:
        raise EditSpecError(
            f"edit #{idx} ({path}): range edit requires 'new' text (use '' to delete lines)")
    new_text = "" if new_value is None else str(new_value)
    return {"index": idx, "path": path, "kind": "range",
            "start": start, "end": end, "new": new_text}


def _normalize_text_edit(idx: int, item: dict, path: str, new_value, has_new: bool) -> dict:
    old_value, has_old = _pick(item, OLD_KEYS)
    if not has_old:
        raise EditSpecError(f"edit #{idx} ({path}): missing 'old' text (or start/end range)")
    if not isinstance(old_value, str) or old_value == "":
        raise EditSpecError(f"edit #{idx} ({path}): 'old' must be a non-empty string")
    if not has_new:
        raise EditSpecError(f"edit #{idx} ({path}): missing 'new' text")
    if not isinstance(new_value, str):
        raise EditSpecError(f"edit #{idx} ({path}): 'new' must be a string")
    if old_value == new_value:
        raise EditSpecError(f"edit #{idx} ({path}): old and new text must differ")
    replace_all = _as_bool(item.get("replace_all", item.get("all", False)))
    return {"index": idx, "path": path, "kind": "text",
            "old": old_value, "new": new_value, "replace_all": replace_all}
def _normalize_one(idx: int, item: dict) -> dict:
    raw_path = item.get("path")
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise EditSpecError(f"edit #{idx}: 'path' must be a non-empty string")
    path = _clean_path(raw_path)
    if not path:
        raise EditSpecError(f"edit #{idx}: 'path' must be a non-empty string")

    new_value, has_new = _pick(item, NEW_KEYS)
    range_type = str(item.get("type") or "").strip().lower() in RANGE_TYPES
    has_range = any(k in item for k in ("start", "end", "range")) or range_type
    if has_range:
        return _normalize_range_edit(idx, item, path, new_value, has_new)
    return _normalize_text_edit(idx, item, path, new_value, has_new)


def normalize_edits(edits) -> list[dict]:
    """Valida e normalizza una lista di edit; solleva EditSpecError."""
    payload = _load_payload(edits)
    if isinstance(payload, dict) and isinstance(payload.get("edits"), list):
        payload = [payload]
    raw_items: list[dict] = []
    _flatten(payload, None, raw_items)
    if not raw_items:
        raise EditSpecError("edits must contain at least one edit")
    return [_normalize_one(idx, item)
            for idx, item in enumerate(raw_items, 1)]


def apply_edit(content: str, spec: dict) -> str:
    """Applica una singola specifica normalizzata a ``content``."""
    idx = spec.get("index", "?")
    path = spec.get("path", "?")
    if spec["kind"] == "range":
        start, end, new = spec["start"], spec["end"], spec["new"]
        lines = content.splitlines(keepends=True)
        total = len(lines)
        if total == 0:
            raise EditSpecError(
                f"edit #{idx} ({path}): empty file, range edit not applicable")
        if start < 1 or end < start or end > total:
            raise EditSpecError(
                f"edit #{idx} ({path}): invalid range {start}-{end} "
                f"(file has {total} lines, valid 1-{total})")
        if new and not new.endswith("\n") and lines[end - 1].endswith("\n"):
            new += "\n"
        return "".join(lines[:start - 1]) + new + "".join(lines[end:])

    old, new = spec["old"], spec["new"]
    count = content.count(old)
    if count == 0:
        preview = old[:120].replace("\n", "\\n")
        raise EditSpecError(
            f"edit #{idx} ({path}): old text not found "
            f"(preview: {preview!r})")
    if count > 1 and not spec.get("replace_all"):
        raise EditSpecError(
            f"edit #{idx} ({path}): old text matches {count} times; "
            "provide more context or set replace_all=true")
    if spec.get("replace_all"):
        return content.replace(old, new)
    return content.replace(old, new, 1)


def apply_edits(originals: dict[str, str],
                specs: list[dict]) -> dict[str, str]:
    """Applica gli edit in sequenza per file; ritorna {path: nuovo contenuto}.

    Le edit sullo stesso file sono sequenziali (la #2 vede il risultato
    della #1). Se una specifica fallisce solleva EditSpecError: il chiamante
    non deve aver ancora scritto nulla.
    """
    current = dict(originals)
    touched: list[str] = []
    for spec in specs:
        path = spec["path"]
        if path not in current:
            raise EditSpecError(
                f"edit #{spec.get('index', '?')} ({path}): original content missing")
        current[path] = apply_edit(current[path], spec)
        if path not in touched:
            touched.append(path)
    return {path: current[path] for path in touched}


def format_preview(originals: dict[str, str], updated: dict[str, str],
                   edits_count: int, *,
                   title: str = "EDIT PREVIEW (dry_run; no files modified)",
                   hint: str = "", max_lines: int = 400) -> str:
    """Diff unificato multi-file leggibile (troncato a max_lines)."""
    lines = [title,
             f"Files: {len(updated)} | edits: {edits_count}"]
    shown = 0
    truncated = False
    for path, new_content in updated.items():
        old_content = originals.get(path, "")
        diff = list(difflib.unified_diff(
            old_content.splitlines(), new_content.splitlines(),
            fromfile=f"a/{path}", tofile=f"b/{path}", lineterm=""))
        if not diff:
            lines.append(f"--- {path} (no changes)")
            continue
        for row in diff:
            if shown >= max_lines:
                truncated = True
                break
            lines.append(row)
            shown += 1
        if truncated:
            break
    if truncated:
        lines.append("... (diff troncato)")
    if hint:
        lines.append(hint)
    return "\n".join(lines)


def create_snapshot(project_root: str | Path, originals: dict[str, str],
                    *, kind: str = "edit_multi", edits: int = 0) -> str:
    """Crea snapshot multi-file in state/refactor_snapshots/<sid>/.

    ``originals`` deve usare path relativi alla project root. Lo snapshot
    ha lo stesso layout di rename_symbol (manifest.json + files) ed è
    ripristinabile con ToolSet.restore_snapshot(sid).
    """
    root = Path(project_root)
    sid = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    base = root / "state" / "refactor_snapshots" / sid
    base.mkdir(parents=True, exist_ok=True)
    rels: list[str] = []
    for rel, content in originals.items():
        dest = (base / rel).resolve()
        try:
            dest.relative_to(base.resolve())
        except ValueError as exc:
            raise EditSpecError(
                f"snapshot path outside snapshot dir: {rel}") from exc
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
        rels.append(rel)
    manifest = {"id": sid, "kind": kind, "files": rels, "edits": edits}
    (base / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return sid
