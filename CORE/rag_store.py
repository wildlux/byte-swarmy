"""CORE/rag_store.py — ingestione e retrieval documenti per RAG leggero.

Stdlib only. TF-IDF (CORE.retrieval tokenization) per ricerca.
I documenti vengono copiati/estratti in RAG/ingested/ con manifest.json.

Uso da tool/skill/LLM:
- ingest(path)  -> aggiunge documento
- list_docs()   -> elenco
- search(query, k) -> chunk rilevanti
- read_doc(doc_id) -> testo
"""
from __future__ import annotations

import json
import re
import hashlib
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import List

from CORE.retrieval import tokenize

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INGESTED = ROOT / "RAG" / "ingested"
MANIFEST = "manifest.json"
SUPPORTED_TEXT = {".txt", ".md", ".rst", ".py", ".js", ".ts", ".json", ".toml",
                  ".yaml", ".yml", ".csv", ".html", ".htm", ".xml", ".css",
                  ".sh", ".c", ".h", ".cpp", ".java", ".kt", ".swift"}


@dataclass
class DocMeta:
    doc_id: str
    name: str
    source_path: str
    stored_path: str
    ext: str
    size_bytes: int
    chars: int
    added_at: str
    sha256: str


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _slug(name: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9._-]+", "-", name).strip("-").lower() or "doc"
    return s[:80]


def _load_manifest(base: Path) -> list[dict]:
    p = base / MANIFEST
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_manifest(base: Path, items: list[dict]) -> None:
    base.mkdir(parents=True, exist_ok=True)
    (base / MANIFEST).write_text(json.dumps(items, indent=2, ensure_ascii=False) + "\n",
                                 encoding="utf-8")


def _extract_text(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in SUPPORTED_TEXT or ext == "":
        return path.read_text(encoding="utf-8", errors="replace")
    if ext == ".pdf":
        # optional dependency
        try:
            from pypdf import PdfReader  # type: ignore
            reader = PdfReader(str(path))
            return "\n".join((page.extract_text() or "") for page in reader.pages)
        except Exception:
            pass
        try:
            import pypdf  # type: ignore
            reader = pypdf.PdfReader(str(path))
            return "\n".join((page.extract_text() or "") for page in reader.pages)
        except Exception:
            pass
        raise ValueError("PDF non leggibile: installa pypdf (pip install pypdf)")
    # fallback: prova testo
    return path.read_text(encoding="utf-8", errors="replace")


def ingest(path: str | Path, base: Path | None = None, name: str | None = None) -> DocMeta:
    base = Path(base) if base else DEFAULT_INGESTED
    src = Path(path).expanduser().resolve()
    if not src.exists() or not src.is_file():
        raise FileNotFoundError(f"file non trovato: {src}")
    raw = src.read_bytes()
    text = _extract_text(src)
    digest = _sha256(raw)[:12]
    doc_name = name or src.name
    doc_id = f"{_slug(Path(doc_name).stem)}-{digest}"
    stored_name = f"{doc_id}.txt"
    base.mkdir(parents=True, exist_ok=True)
    stored = base / stored_name
    stored.write_text(text, encoding="utf-8")

    meta = DocMeta(
        doc_id=doc_id,
        name=doc_name,
        source_path=str(src),
        stored_path=str(stored.relative_to(ROOT)) if stored.is_relative_to(ROOT) else str(stored),
        ext=src.suffix.lower(),
        size_bytes=len(raw),
        chars=len(text),
        added_at=_now(),
        sha256=_sha256(raw),
    )

    manifest = _load_manifest(base)
    manifest = [m for m in manifest if m.get("doc_id") != meta.doc_id]
    manifest.append(asdict(meta))
    _save_manifest(base, manifest)
    return meta


def list_docs(base: Path | None = None) -> List[DocMeta]:
    base = Path(base) if base else DEFAULT_INGESTED
    out = []
    for m in _load_manifest(base):
        try:
            out.append(DocMeta(**m))
        except Exception:
            continue
    return out


def read_doc(doc_id: str, base: Path | None = None) -> str:
    base = Path(base) if base else DEFAULT_INGESTED
    for m in list_docs(base):
        if m.doc_id == doc_id or m.name == doc_id:
            p = ROOT / m.stored_path
            if not p.exists():
                p = Path(m.stored_path)
            return p.read_text(encoding="utf-8", errors="replace")
    raise FileNotFoundError(f"doc non trovato: {doc_id}")


def _chunks(text: str, max_chars: int = 1200, overlap: int = 150) -> list[str]:
    text = (text or "").strip()
    if not text:
        return []
    paras = re.split(r"\n\s*\n", text)
    chunks: list[str] = []
    buf = ""
    for para in paras:
        para = para.strip()
        if not para:
            continue
        if len(buf) + len(para) + 2 <= max_chars:
            buf = (buf + "\n\n" + para).strip()
        else:
            if buf:
                chunks.append(buf)
            while len(para) > max_chars:
                chunks.append(para[:max_chars])
                para = para[max_chars - overlap:]
            buf = para
    if buf:
        chunks.append(buf)
    # overlap
    if overlap > 0 and len(chunks) > 1:
        out = [chunks[0]]
        for i in range(1, len(chunks)):
            prev = chunks[i-1]
            tail = prev[-overlap:] if len(prev) > overlap else prev
            merged = (tail + "\n" + chunks[i]).strip()
            out.append(merged if len(merged) <= max_chars + overlap else chunks[i])
        chunks = out
    return chunks


def search(query: str, k: int = 5, base: Path | None = None) -> list[dict]:
    base = Path(base) if base else DEFAULT_INGESTED
    qtok = tokenize(query)
    if not qtok:
        return []
    qset = set(qtok)
    scored = []
    for m in list_docs(base):
        try:
            text = read_doc(m.doc_id, base=base)
        except Exception:
            continue
        for i, chunk in enumerate(_chunks(text)):
            ctok = tokenize(chunk)
            if not ctok:
                continue
            cset = set(ctok)
            overlap = len(qset & cset)
            if overlap <= 0:
                continue
            # simple tf-idf-like score
            score = overlap / (len(qset) + 0.5) + (overlap / (len(cset) + 0.5))
            scored.append({
                "doc_id": m.doc_id,
                "name": m.name,
                "chunk": i,
                "score": round(score, 4),
                "text": chunk[:800],
            })
    scored.sort(key=lambda x: (-x["score"], x["doc_id"], x["chunk"]))
    return scored[:max(1, k)]
