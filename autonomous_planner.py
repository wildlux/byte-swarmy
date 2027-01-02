from __future__ import annotations
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum, auto
import time
import uuid


class PlanStatus(Enum):
    CREATED = auto()
    ACTIVE = auto()
    PAUSED = auto()
    COMPLETED = auto()
    FAILED = auto()
    CANCELLED = auto()
    REPLANNING = auto()


@dataclass
class Task:
    id: str
    description: str
    goal_id: str
    status: str = "pending"
    priority: int = 0
    dependencies: list[str] = field(default_factory=list)
    estimated_resources: dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=lambda: time.time())
    started_at: float | None = None
    completed_at: float | None = None
    result: str | None = None
    error: str | None = None


@dataclass
class Plan:
    id: str
    goal_id: str
    tasks: list[Task] = field(default_factory=list)
    status: PlanStatus = PlanStatus.CREATED
    created_at: float = field(default_factory=lambda: time.time())
    updated_at: float = field(default_factory=lambda: time.time())
    root_cause: str | None = None


class AutonomousPlanner:
    def __init__(self, goal_manager=None):
        self.goal_manager = goal_manager
        self.plans: dict[str, Plan] = {}

    def create_plan(self, goal_id: str):
        from GOAL_MANAGER import Objective, GoalStatus as GS
        objective = self.goal_manager.get_objective(goal_id) if self.goal_manager else None
        if not objective:
            return None

        plan_id = str(uuid.uuid4())
        now = time.time()

        tasks = self._decompose_objective(objective)

        plan = Plan(id=plan_id, goal_id=goal_id, tasks=tasks, status=PlanStatus.CREATED)
        self.plans[plan_id] = plan

        self._log("plan_created", {"plan_id": plan_id, "goal_id": goal_id, "task_count": len(tasks)})
        return plan

    def _decompose_objective(self, objective):
        from GOAL_MANAGER import Objective
        tasks = []
        desc = objective.description.lower()

        if "orchestration" in desc or "multi-agent" in desc:
            tasks = [
                Task(id=str(uuid.uuid4()), description="Setup ambiente orchestrazione", goal_id=objective.id, priority=1),
                Task(id=str(uuid.uuid4()), description="Configurazione agenti", goal_id=objective.id, priority=2),
                Task(id=str(uuid.uuid4()), description="Esecuzione task agents", goal_id=objective.id, priority=3),
                Task(id=str(uuid.uuid4()), description="Verifica completamento", goal_id=objective.id, priority=4),
            ]
        elif "security" in desc:
            tasks = [
                Task(id=str(uuid.uuid4()), description="Audit sicurezza corrente", goal_id=objective.id, priority=1),
                Task(id=str(uuid.uuid4()), description="Identificare vulnerabilità", goal_id=objective.id, priority=2),
                Task(id=str(uuid.uuid4()), description="Applicare patch di sicurezza", goal_id=objective.id, priority=3),
                Task(id=str(uuid.uuid4()), description="Testare risoluzioni", goal_id=objective.id, priority=4),
            ]
        else:
            tasks = [
                Task(id=str(uuid.uuid4()), description=f"Step 1: Analisi di {objective.description}", goal_id=objective.id, priority=1),
                Task(id=str(uuid.uuid4()), description=f"Step 2: Pianificazione di {objective.description}", goal_id=objective.id, priority=2),
                Task(id=str(uuid.uuid4()), description=f"Step 3: Esecuzione di {objective.description}", goal_id=objective.id, priority=3),
                Task(id=str(uuid.uuid4()), description=f"Step 4: Verifica di {objective.description}", goal_id=objective.id, priority=4),
            ]

        for task in tasks:
            deps = []
            for t in tasks:
                if t.id != task.id and t.priority < task.priority:
                    deps.append(t.id)
            task.dependencies = deps

        return tasks

    def _log(self, event: str, data: dict[str, Any]) -> None:
        import time
        if self.goal_manager:
            self.goal_manager._log(event, data)

    def get_plan(self, plan_id: str):
        return self.plans.get(plan_id)

    def get_tasks_for_goal(self, goal_id: str):
        tasks = []
        for plan in self.plans.values():
            if plan.goal_id == goal_id:
                tasks.extend(plan.tasks)
        return tasks


if __name__ == "__main__":
    from GOAL_MANAGER import GoalManager, Objective, GoalStatus
    gm = GoalManager()
    obj = gm.create_objective("Test security orchestration")
    planner = AutonomousPlanner(goal_manager=gm)
    plan = planner.create_plan(obj.id)
    if plan:
        print(f"Plan: {plan.id}, tasks: {len(plan.tasks)}")
        for t in plan.tasks:
            print(f"  - {t.description} (p={t.priority}, deps={task.dependencies})")
