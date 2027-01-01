# -*- coding: utf-8 -*-
"""Budget globale di retry per task + ledger dei tentativi.

I gate del Worker (marker, contract, import, test, verification, plan)
hanno ciascuno un limite locale di 2 retry. Senza un budget globale un
singolo task può consumare fino a 12 correzioni e decine di step.
``AttemptLedger`` tiene un unico contatore per task e registra ogni retry
con gate, step e motivo, così il limite è verificabile e tracciabile.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

MAX_TASK_RETRIES = 6


@dataclass(frozen=True)
class AttemptRecord:
    attempt: int
    gate: str
    step: int
    reason: str = ""
    detail: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "attempt": self.attempt,
            "gate": self.gate,
            "step": self.step,
            "reason": self.reason,
            "detail": self.detail,
        }


class AttemptLedger:
    """Conta i retry di un task e registra ogni consumo del budget."""

    def __init__(self, max_retries: int = MAX_TASK_RETRIES):
        try:
            limit = int(max_retries)
        except (TypeError, ValueError):
            limit = MAX_TASK_RETRIES
        self.max_retries = max(0, limit)
        self._records: list[AttemptRecord] = []
        self._per_gate: dict[str, int] = {}

    @property
    def records(self) -> list[AttemptRecord]:
        return list(self._records)

    @property
    def used(self) -> int:
        return len(self._records)

    @property
    def remaining(self) -> int:
        return max(0, self.max_retries - self.used)

    @property
    def exhausted(self) -> bool:
        return self.used >= self.max_retries

    def count(self, gate: str) -> int:
        return int(self._per_gate.get(str(gate), 0))

    def allow(self, gate: str, step: int, *, limit: Optional[int] = None,
              reason: str = "", detail: str = "") -> bool:
        """Registra un retry solo se limite locale e budget globale lo consentono."""
        gate_name = str(gate or "unknown")
        try:
            gate_limit = int(limit) if limit is not None else None
        except (TypeError, ValueError):
            gate_limit = None
        if gate_limit is not None and self.count(gate_name) >= gate_limit:
            return False
        if self.used >= self.max_retries:
            return False
        self._per_gate[gate_name] = self.count(gate_name) + 1
        self._records.append(AttemptRecord(
            attempt=self.used + 1,
            gate=gate_name,
            step=int(step),
            reason=str(reason or ""),
            detail=str(detail or "")[:300],
        ))
        return True

    def summary(self) -> dict[str, Any]:
        return {
            "max_retries": self.max_retries,
            "used": self.used,
            "remaining": self.remaining,
            "exhausted": self.exhausted,
            "per_gate": dict(self._per_gate),
            "records": [r.as_dict() for r in self._records],
        }

    def summary_line(self) -> str:
        gates = ", ".join(
            f"{name}={count}" for name, count in sorted(self._per_gate.items()))
        return (f"retry {self.used}/{self.max_retries} "
                f"(remaining={self.remaining}; {gates or 'none'})")
