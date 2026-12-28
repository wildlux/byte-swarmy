# -*- coding: utf-8 -*-
"""Helper puri workspace/memoria per CORE.worker (Blocco 2).

Funzioni pure a livello modulo: niente self.
"""

from __future__ import annotations

from pathlib import Path


def check_tests_possible(enable_test_generation, project_root) -> bool:
    """True se esiste una suite eseguibile o il worker può generarla.

    Con `enable_test_generation=True` (default) il worker può creare
    tests/ e verificare. Con opt-out (eval) la verifica è possibile
    solo se il progetto ha già una directory `tests/`.
    """
    if bool(enable_test_generation):
        return True
    if not project_root:
        return False
    try:
        return (Path(project_root) / "tests").is_dir()
    except OSError:
        return False


def _collect_workspace_files(base: Path, max_files: int = 12):
    files = []
    for pat in ("*.py", "*/*.py", "*/*/*.py"):
        for p in sorted(base.glob(pat)):
            if not p.is_file():
                continue
            rel = p.relative_to(base).as_posix()
            if rel.startswith("tests/") or "__pycache__" in rel or "/refs/" in rel:
                continue
            files.append((rel, p))
    return files[:max_files]


def workspace_snapshot(project_root, max_files: int = 12, max_chars: int = 6000) -> str:
    """Snapshot compatto dei file sorgente esistenti (contesto per refactor/fix).

    Non hardcoda risposte: espone solo file già presenti nel workspace,
    così il modello può scegliere cosa modificare senza inventare path.
    """
    if not project_root:
        return ""
    try:
        base = Path(project_root)
        files = _collect_workspace_files(base, max_files=max_files)
        if not files:
            return ""
        parts = ["[workspace files]"]
        total = 0
        for rel, p in files:
            try:
                text = p.read_text(encoding="utf-8", errors="replace")
            except Exception:
                continue
            if len(text) > 1500:
                text = text[:1500] + "\n# ... truncated ..."
            block = f"--- {rel} ---\n{text.rstrip()}\n"
            if total + len(block) > max_chars and parts:
                parts.append(f"--- {rel} --- (omesso, budget contesto)")
                continue
            parts.append(block)
            total += len(block)
        return "\n".join(parts).strip()
    except Exception:
        return ""


def reset_task_memory(memory) -> None:
    """Cycle 147 — azzera TUTTA la memoria di task prima dell'inferenza.

    `build_context()` legge `self.working` e `self.long_term`, non
    `self.events`. I vecchi reset toccavano solo `events`, `long_term`
    e `short_term`: `working` restava popolato con gli eventi dei run
    precedenti dello stesso agent_id (caricati dal provider SQLite) e
    finiva nel prompt iniziale. Qui puliamo anche `working`.
    """
    for attr in ("events", "working", "long_term"):
        if hasattr(memory, attr):
            setattr(memory, attr, [])
    if hasattr(memory, "reset_short_term"):
        memory.reset_short_term()


def project_state(project_root) -> str:
    """Snapshot veloce dello stato del progetto (senza shell)."""
    try:
        root = Path(project_root)
        candidates = []
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            rel = path.relative_to(root)
            parts = rel.parts
            # Refs/.byteswarm fuori dall'inventario: in workspace eval
            # occupavano le prime 10 voci e main.py non arrivava mai
            # nel prompt (il modello indovinava path inesistenti).
            if ".git" in parts or ".byteswarm" in parts:
                continue
            if len(parts) >= 2 and parts[0] == "GUI" and parts[1] == "refs":
                continue
            candidates.append(rel)
        candidates.sort(key=lambda r: (len(r.parts), str(r)))
        files = [str(p) for p in candidates[:10]]
        out = "\n".join(files) if files else "(empty project)"
        try:
            if (root / "GUI" / "refs").is_dir():
                out += "\nREFS: cheat sheets available — call list_refs()"
        except Exception:
            pass
        return out
    except Exception:
        return "(cannot read project state)"
