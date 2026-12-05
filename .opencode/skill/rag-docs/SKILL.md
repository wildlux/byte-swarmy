---
name: rag-docs
description: Skill per inserire documenti nel RAG locale (ingest), elencarli e recuperarli per query, così che skill/tool/LLM possano processarli. Usa quando l'utente chiede di aggiungere documenti al RAG, indicizzarli, cercarli o usarli come contesto.
---

# RAG Docs — ingestione e retrieval documenti

## Cosa fa
- Inserisce documenti in `RAG/ingested/` (copia/estrazione testo + manifest).
- Ricerca chunk rilevanti con TF-IDF (stdlib, no LLM).
- Permette a skill/tool/LLM di leggere e usare i documenti.

## Comandi
```bash
.venv/bin/python tools/rag_docs.py ingest /percorso/file.md
.venv/bin/python tools/rag_docs.py list
.venv/bin/python tools/rag_docs.py search "query" -k 5
.venv/bin/python tools/rag_docs.py read <doc_id>
```

## Formati
Testo/markup/codice supportati direttamente (`.md,.txt,.py,.json,.csv,.html,...`).
PDF: supportato se `pypdf` è installato.

## Uso con LLM/skill
1. Ingest del documento.
2. Search per query pertinente.
3. Passare i chunk al LLM/tool come contesto.
