"""
memory.py — AgentMemory class
Stato persistente delegato a un MemoryProvider.
"""

from __future__ import annotations

import json
import time
from collections import deque
from pathlib import Path
import sqlite3

from CORE.memory_provider import SQLiteMemoryProvider, MemoryProvider


class AgentMemory:
    """
    Memoria di un agente. Stato persistente delegato a un MemoryProvider.

    - short_term: deque in RAM di eventi recenti (task corrente). Max 4096 token stimati.
    - working:    estratto dal provider, eventi sessione. Compattato dopo N eventi.
    - long_term:  estratto dal provider, riassunti storici.
    """

    SHORT_TERM_MAX_EVENTS = 20
    SHORT_TERM_MAX_TOKENS = 4096
    WORKING_MAX_EVENTS = 50
    LONG_TERM_MAX_SUMMARIES = 20

    def __init__(self, agent_id: str, state_dir: Path, model_client, logger):
        self.agent_id = agent_id
        self.state_dir = state_dir
        self.models = model_client
        self.log = logger

        # Inizializza il provider (Passaggio a SQLite per Event Sourcing)
        self.provider: MemoryProvider = SQLiteMemoryProvider(state_dir)

        self.dir = state_dir / "agents" / agent_id
        self.dir.mkdir(parents=True, exist_ok=True)
        self.heartbeat_file = self.dir / "heartbeat.json"

        self.short_term: deque = deque(maxlen=self.SHORT_TERM_MAX_EVENTS)
        # Carichiamo lo stato iniziale dal provider (solo ultimi eventi attivi).
        self.working: list = self.provider.get_events(
            agent_id, limit=self.WORKING_MAX_EVENTS)
        self.long_term: list = self._load_long_term()

    def _load_long_term(self) -> list:
        """Recupera i riassunti storici recenti dal provider (Event Sourcing)."""
        with sqlite3.connect(self.provider.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT content FROM ("
                "  SELECT id, ts, content FROM events "
                "  WHERE agent_id = ? AND is_summary = 1 "
                "  ORDER BY ts DESC, id DESC LIMIT ?"
                ") ORDER BY ts ASC, id ASC",
                (self.agent_id, self.LONG_TERM_MAX_SUMMARIES)
            ).fetchall()
            return [{"summary": row["content"]} for row in rows]

    # ------------------------------------------------------------------
    # API pubblica
    # ------------------------------------------------------------------

    def add_event(self, event: dict) -> None:
        """Aggiunge un evento a short_term e working."""
        event = {**event, "ts": time.time(), "agent": self.agent_id}
        self.short_term.append(event)
        self.working.append(event)

        # Persistenza tramite provider
        self.provider.save_event(self.agent_id, event)
        self.heartbeat()

        # Compatta working se troppo lungo
        if len(self.working) >= self.WORKING_MAX_EVENTS:
            self.compact()

    def heartbeat(self) -> None:
        """Scrive timestamp su file per health check."""
        self.heartbeat_file.write_text(json.dumps({"ts": time.time()}))

    def is_alive(self, timeout: int) -> bool:
        """True se l'heartbeat è recente."""
        if not self.heartbeat_file.exists():
            return False
        try:
            data = json.loads(self.heartbeat_file.read_text())
            return (time.time() - data.get("ts", 0)) < timeout
        except Exception as e:
            self.log.debug("memory: heartbeat read fallito per %s: %s", self.agent_id, e)
            return False

    def build_context(self, max_tokens: int = 3500) -> str:
        """Costruisce il contesto per la prossima chiamata LLM.
        Ordine: long_term (riassunto) + working recente + short_term vivo.
        """
        parts = []
        self._append_long_term_section(parts)
        self._append_working_section(parts)
        self._append_short_term_section(parts)

        # Budget per sezione (priorita': CURRENT > RECENT > PAST).
        # Evita il troncamento cieco che tagliava le info piu' recenti.
        budget = max_tokens * 4
        sections = []
        for text in parts:
            if text.startswith("## PAST"):
                sections.append(("PAST", text))
            elif text.startswith("## RECENT"):
                sections.append(("RECENT", text))
            elif text.startswith("## CURRENT"):
                sections.append(("CURRENT", text))
            else:
                sections.append(("OTHER", text))
        if not sections:
            ctx = "\n\n".join(parts)
            if len(ctx) > budget:
                ctx = ctx[-budget:]
            return ctx

        weights = {"CURRENT": 0.5, "RECENT": 0.3, "PAST": 0.2, "OTHER": 0.1}
        total_w = sum(weights.get(s[0], 0.1) for s in sections)
        result_parts = []
        for label, text in sections:
            share = int(budget * (weights.get(label, 0.1) / total_w))
            if len(text) > share:
                marker = "...[truncated]\n"
                keep = max(0, share - len(marker))
                text = (marker + text[-keep:]) if keep else text[:share]
            result_parts.append(text)
        ctx = "\n\n".join(result_parts)
        return ctx

    def _append_long_term_section(self, parts: list) -> None:
        if self.long_term:
            recent_summary = self.long_term[-3:]
            parts.append("## PAST SUMMARY\n" + "\n".join(
                f"- {e.get('summary', str(e))}" for e in recent_summary
            ))

    def _append_working_section(self, parts: list) -> None:
        if self.working:
            seen = set()
            deduped = []
            for e in reversed(self.working):
                key = (e.get('type', '?'), (e.get('content', '') or '')[:120])
                if key in seen:
                    continue
                seen.add(key)
                deduped.insert(0, e)
            recent = deduped[-10:]
            parts.append("## RECENT SESSION EVENTS\n" + "\n".join(
                f"- [{e.get('ts', 0):.0f}] {e.get('type', '?')}: {e.get('content', '')[:200]}"
                for e in recent
            ))

    def _append_short_term_section(self, parts: list) -> None:
        if self.short_term:
            parts.append("## CURRENT TASK CONTEXT\n" + "\n".join(
                f"- {e.get('type', '?')}: {e.get('content', '')[:300]}"
                for e in self.short_term
            ))

    @staticmethod
    def _deterministic_compaction_summary(events: list) -> str:
        """Fallback deterministico se la compattazione LLM fallisce.

        Preserva tipo e contenuto essenziale degli eventi: nessuna perdita
        del contesto operativo e nessun placeholder vuoto.
        """
        lines = ["[deterministic fallback summary — LLM compaction failed]"]
        for event in events:
            if not isinstance(event, dict):
                continue
            etype = str(event.get("type", "?") or "?")
            content = " ".join(str(event.get("content", "") or "").split())
            if content:
                lines.append(f"- {etype}: {content[:180]}")
        return "\n".join(lines)[:2000]

    def compact(self) -> bool:
        """Compatta la memoria working in un riassunto che va in long_term.
        Usa l'LLM orchestratore (modello piccolo, economico).

        Gli eventi già compattati vengono marcati e non rientrano in un
        nuovo riassunto: compattazioni ripetute senza nuovi eventi sono
        idempotenti (nessuna duplicazione). Se l'LLM fallisce usa un
        riassunto deterministico; se la persistenza fallisce non marca
        né scarta gli eventi (ritorno False per consentire un retry).
        """
        events_to_summarize = [
            e for e in self.working
            if isinstance(e, dict) and not e.get("_compacted")
        ]
        if not events_to_summarize:
            return False

        self.log.info(f"[{self.agent_id}] compacting memory ({len(events_to_summarize)} events)")
        events_text = "\n".join(
            f"- {e.get('type', '?')}: {e.get('content', '')[:200]}"
            for e in events_to_summarize
        )

        prompt = (
            "You are a memory compaction system. Summarize the following events "
            "in at most 300 tokens, preserving: key decisions, errors, modified "
            "files, results. Do not add commentary.\n\n"
            f"EVENTS:\n{events_text}\n\nSUMMARY:"
        )

        try:
            summary = (self.models.call(
                model_key="orchestrator",
                prompt=prompt,
                max_tokens=300,
            ) or "").strip()
            if not summary:
                raise ValueError("riassunto LLM vuoto")
        except Exception as e:
            self.log.warning(
                f"[{self.agent_id}] compattazione LLM fallita ({e}); "
                "uso riassunto deterministico")
            summary = self._deterministic_compaction_summary(events_to_summarize)

        # Persistenza atomica tramite provider: se fallisce, nessuno stato
        # locale viene alterato e gli eventi restano attivi per il retry.
        try:
            self.provider.compact_memory(self.agent_id, summary)
        except Exception as e:
            self.log.error(
                f"[{self.agent_id}] persistenza compattazione fallita: {e}")
            return False

        # Segna gli eventi come compattati (idempotenza locale).
        for event in events_to_summarize:
            event["_compacted"] = True

        # Aggiorna stato locale per riflessione immediata
        self.long_term.append({
            "ts": time.time(),
            "summary": summary,
            "events_compacted": len(events_to_summarize),
        })
        self.long_term = self.long_term[-self.LONG_TERM_MAX_SUMMARIES:]

        # Tieni solo gli ultimi 10 eventi working
        self.working = self.working[-10:]

        self.log.info(f"[{self.agent_id}] memory compacted, summary saved")
        return True

    def reset_short_term(self) -> None:
        """Pulisce short_term (all'inizio di un nuovo task)."""
        self.short_term.clear()
        self.provider.clear_short_term(self.agent_id)

    def get_history(self) -> list:
        """Ritorna l'intera storia degli eventi (working + short_term)."""
        return list(self.working) + list(self.short_term)
