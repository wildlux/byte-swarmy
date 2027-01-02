from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any
import time


class GoalStatus(Enum):
    CREATED = auto()
    PLANNING = auto()
    READY = auto()
    RUNNING = auto()
    WAITING_APPROVAL = auto()
    VERIFYING = auto()
    RECOVERING = auto()
    PAUSED = auto()
    COMPLETED = auto()
    FAILED = auto()
    CANCELLED = auto()


@dataclass
class Objective:
    id: str
    description: str
    success_criteria: str | None = None
    status: GoalStatus = GoalStatus.CREATED
    created_at: float = field(default_factory=lambda: time.time())
    updated_at: float = field(default_factory=lambda: time.time())
    owner: str = "system"
    metadata: dict[str, Any] = field(default_factory=dict)


class GoalManager:
    def __init__(self):
        self.objectives: dict[str, Objective] = {}
        self._history: list[dict[str, Any]] = []

    def create_objective(self, description: str, success_criteria: str | None = None, owner: str = "system") -> Objective:
        import uuid
        obj_id = str(uuid.uuid4())
        objective = Objective(
            id=obj_id,
            description=description,
            success_criteria=success_criteria,
            owner=owner,
        )
        self.objectives[obj_id] = objective
        self._log("objective_created", {"objective_id": obj_id, "description": description, "criteria": success_criteria, "owner": owner})
        return objective

    def get_objective(self, obj_id: str):
        return self.objectives.get(obj_id)

    def update_status(self, obj_id: str, status: GoalStatus, metadata: dict[str, Any] | None = None) -> bool:
        if obj_id not in self.objectives:
            return False
        objective = self.objectives[obj_id]
        objective.status = status
        objective.updated_at = time.time()
        if metadata:
            objective.metadata.update(metadata)
        self._log("objective_updated", {"objective_id": obj_id, "new_status": status.name, "metadata": metadata or {}})
        return True

    def _log(self, event: str, data: dict[str, Any]) -> None:
        import time
        self._history.append({"event": event, "timestamp": time.time(), "data": data})

    def get_history(self) -> list[dict[str, Any]]:
        return self._history


if __name__ == "__main__":
    mgmt = GoalManager()
    obj = mgmt.create_objective("Test objective")
    print(f"Objective: {obj.id}, status: {obj.status.name}")
