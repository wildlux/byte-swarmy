# -*- coding: utf-8 -*-
"""Planner unico del Worker (Fase C1/C3): checklist + observe + replan.

Il Worker ReAct non ha un secondo agente che ri-pianifica: questo modulo
mantiene lo stato del piano dentro il loop già esistente.

    plan (checklist) → act (tool) → observe (esito) → verify (done)
    → replan (recupero mirato, senza duplicare storico/skill)

Il piano è deterministico (zero LLM, zero rete): nasce dal task e dai tool
disponibili, così i test offline non dipendono da un modello. La checklist
è iniettata nel prompt e aggiornata dopo ogni osservazione.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

# Tool che realizzano una modifica (nomi canonici + codici brevi).
WRITE_TOOLS = frozenset({
    "write_file", "patch_code", "write", "patch", "create_file",
})
TEST_TOOLS = frozenset({"run_test_suite", "run_tests", "test"})

# Verbi/oggetti che indicano un task di produzione codice/GUI.
_CODE_HINTS = (
    "crea", "creare", "create", "implementa", "implement", "scrivi",
    "scrivere", "write", "modifica", "modificare", "patch", "fix",
    "correggi", "bug", "funzione", "function", "classe", "class",
    "modulo", "module", "script", "programma", "program", "file",
    "gui", "widget", "finestra", "window", "app", "api", "endpoint",
    "refactor", "test",
)
# Verbi di sola analisi: se non c'è un verbo forte di produzione, il task
# può chiudersi senza scrivere file.
_ANALYSIS_HINTS = (
    "analizza", "analizzare", "analyze", "spiega", "spiegare", "explain",
    "riassumi", "riassumere", "summarize", "review", "audit", "elenca",
    "elencare", "list", "descrivi", "describe", "leggi", "leggere", "read",
    "mostra", "mostrare", "show",
)
_STRONG_CODE_HINTS = (
    "crea", "creare", "create", "implementa", "implement", "scrivi",
    "scrivere", "write", "modifica", "modificare", "patch", "fix",
    "correggi",
)


def is_code_task(task) -> bool:
    """True se il task richiede di produrre/modificare codice o GUI."""
    if not isinstance(task, dict):
        return False
    if str(task.get("type") or "").lower() in ("code", "coding", "gui"):
        return True
    text = (str(task.get("title") or "") + " " +
            str(task.get("description") or "")).lower()
    if not text.strip():
        return False
    if (any(h in text for h in _ANALYSIS_HINTS)
            and not any(h in text for h in _STRONG_CODE_HINTS)):
        return False
    return any(h in text for h in _CODE_HINTS)


def _tests_passed(result: str) -> bool:
    low = str(result or "").lower()
    return ("tutto ok" in low or "all tests passed" in low
            or ("fail: 0" in low and "err: 0" in low))


@dataclass
class PlanItem:
    id: str
    text: str
    kind: str = "generic"
    required: bool = False
    status: str = "pending"   # pending | active | done | failed | skipped
    evidence: str = ""


@dataclass
class TaskPlan:
    """Checklist di un singolo task, aggiornata dalle osservazioni."""

    task_id: str = ""
    revision: int = 0
    items: list = field(default_factory=list)
    recovery_kinds: set = field(default_factory=set)

    def add(self, text: str, kind: str = "generic",
            required: bool = False, evidence: str = "") -> PlanItem:
        item = PlanItem(
            id=f"i{len(self.items) + 1}", text=str(text), kind=kind,
            required=bool(required), evidence=str(evidence))
        self.items.append(item)
        return item

    def _find(self, kind_or_id: str):
        key = str(kind_or_id)
        for item in self.items:
            if item.id == key or item.kind == key:
                return item
        return None

    def start(self, kind_or_id: str) -> None:
        item = self._find(kind_or_id)
        if item is not None and item.status == "pending":
            item.status = "active"

    def complete(self, kind_or_id: str, evidence: str = "") -> None:
        item = self._find(kind_or_id)
        if item is not None:
            item.status = "done"
            if evidence:
                item.evidence = str(evidence)[:200]

    def fail(self, kind_or_id: str, evidence: str = "") -> None:
        item = self._find(kind_or_id)
        if item is not None:
            item.status = "failed"
            if evidence:
                item.evidence = str(evidence)[:200]

    def skip(self, kind_or_id: str) -> None:
        item = self._find(kind_or_id)
        if item is not None:
            item.status = "skipped"

    def observe_tool(self, tool_name: str, args, result: str) -> None:
        """Aggiorna la checklist dopo un tool (act → observe)."""
        name = str(tool_name or "")
        result = str(result or "")
        ok = not result.startswith("ERROR")
        if name in WRITE_TOOLS:
            if ok:
                target = ""
                if isinstance(args, (list, tuple)) and args:
                    target = str(args[0])[:120]
                self.complete("produce", evidence=target or "file scritto")
            else:
                self.fail("produce", evidence=result)
        elif name in TEST_TOOLS:
            if _tests_passed(result):
                self.complete("verify", evidence="suite verde")
            else:
                self.fail("verify", evidence=result)

    def observe_error(self, kind: str, detail: str = "") -> bool:
        """Aggiunge UN item di recupero per classe d'errore (replan).

        Ritorna True se il piano è cambiato. Niente duplicati: ripetere lo
        stesso errore non gonfia checklist, storico o skill.
        """
        kind = str(kind or "unknown")
        if kind in self.recovery_kinds:
            return False
        self.recovery_kinds.add(kind)
        self.add(f"recuperare errore {kind}: {str(detail)[:80]}",
                 kind=f"recover:{kind}", required=False,
                 evidence=str(detail)[:200])
        self.revision += 1
        return True

    def missing(self) -> list:
        """Item obbligatori ancora aperti."""
        return [i for i in self.items
                if i.required and i.status not in ("done", "skipped")]

    def replan(self, reason: str = "") -> None:
        """Registra un giro di replan (senza duplicare item/storico)."""
        self.revision += 1
        if reason:
            self.add(f"replan: {str(reason)[:100]}",
                     kind="replan", required=False)

    def is_complete(self) -> bool:
        return not self.missing()

    def to_prompt(self) -> str:
        """Rappresentazione compatta per il prompt del Worker."""
        lines = [f"CHECKLIST (rev {self.revision}):"]
        marks = {"done": "x", "failed": "!", "active": "~",
                 "skipped": "-", "pending": " "}
        for item in self.items[:10]:
            mark = marks.get(item.status, " ")
            req = "" if item.required else " (opzionale)"
            ev = f" — {item.evidence[:60]}" if item.evidence else ""
            lines.append(f"- [{mark}] {item.text}{req}{ev}")
        missing = self.missing()
        if missing:
            lines.append(
                "Item obbligatori aperti: non dichiarare done finché non "
                "sono completati; se un'azione fallisce, replan con un "
                "approccio diverso.")
        return "\n".join(lines)

    def to_dict(self) -> dict:
        data = asdict(self)
        data["recovery_kinds"] = sorted(self.recovery_kinds)
        return data


def build_task_plan(task, tools=None) -> TaskPlan:
    """Costruisce la checklist deterministica del task (plan)."""
    task = task if isinstance(task, dict) else {}
    plan = TaskPlan(task_id=str(task.get("id") or ""))

    available = set()
    try:
        if tools is not None and hasattr(tools, "allowed_tools"):
            available = set(tools.allowed_tools())
    except Exception:
        available = set()

    code_task = is_code_task(task)
    can_write = bool(available & WRITE_TOOLS) if available else True
    can_test = bool(available & TEST_TOOLS) if available else False

    if code_task and can_write:
        plan.add("analizzare target: leggere file/simbolo e definire cambiamento minimo",
                 kind="analyze", required=False)
        plan.add("produrre la modifica (preferire patch mirata/add_docstring/show_symbol; evitare riscrittura intera)",
                 kind="produce", required=True)
        plan.add("verificare marker/contenuto atteso nel file (verify_file_contains o read_file_slice)",
                 kind="check", required=False)
        if can_test:
            # La verifica è mostrata in checklist, ma il gate dedicato del
            # Worker resta l'autorità: non duplichiamo i retry.
            plan.add("verificare con la suite (run_test_suite)",
                     kind="verify", required=False)
    if not plan.items:
        plan.add("analizzare richiesta e definire sotto-passaggi dettagliati",
                 kind="analyze", required=False)
        plan.add("completare il task", kind="close", required=False)
    return plan


__all__ = [
    "PlanItem", "TaskPlan", "build_task_plan", "is_code_task",
    "WRITE_TOOLS", "TEST_TOOLS",
]
