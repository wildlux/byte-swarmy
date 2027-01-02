from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple
import time
from enum import Enum

class TaskStatus(Enum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

@dataclass
class TaskResult:
    task_id: str
    status: TaskStatus
    output: str = ""
    error: str = ""
    execution_time: float = 0.0

class TaskExecutor:
    def __init__(self, goal_manager=None, planner=None):
        self.goal_manager = goal_manager
        self.planner = planner
        self.tool_set = None
        self.max_memory_mb = 256
        self.max_cpu_seconds = 60
        self.timeout = None
        self._retry_count = 0
        self.max_retries = 2

    def set_tool_set(self, tool_set):
        self.tool_set = tool_set

    def set_limits(self, memory_mb=256, cpu_seconds=60, timeout=None):
        self.max_memory_mb = memory_mb
        self.max_cpu_seconds = cpu_seconds
        self.timeout = timeout

    def _check_resource_limits(self):
        import resource
        max_mem = self.max_memory_mb * 1024 * 1024
        try:
            original_soft, original_hard = resource.getrlimit(resource.RLIMIT_AS)
            try:
                resource.setrlimit(resource.RLIMIT_AS, (max_mem, max_mem))
                resource.setrlimit(resource.RLIMIT_AS, (original_soft, original_hard))
                return True
            except (ValueError, OSError):
                return False
        except Exception:
            return False

    def _execute_task_tool(self, task, tool_name, args):
        if not self.tool_set:
            return TaskResult(task_id=task.id, status=TaskStatus.FAILED, error="ToolSet non configurato")

        start_time = time.time()
        output = ""
        error = ""

        try:
            method = getattr(self.tool_set, tool_name, None)
            if method is None:
                return TaskResult(task_id=task.id, status=TaskStatus.FAILED, error=f"Metodo {tool_name} non trovato")

            if self.timeout:
                import threading
                result_container = [None]

                def target():
                    result_container[0] = method(*args)

                thread = threading.Thread(target=target, daemon=True)
                thread.start()
                thread.join(timeout=self.timeout)

                if thread.is_alive():
                    return TaskResult(task_id=task.id, status=TaskStatus.FAILED, error=f"Timeout {self.timeout}s superato")
                else:
                    output = str(result_container[0]) if result_container[0] else ""

            else:
                output = str(method(*args))

            execution_time = time.time() - start_time
            return TaskResult(task_id=task.id, status=TaskStatus.COMPLETED, output=output, execution_time=execution_time)

        except Exception as e:
            execution_time = time.time() - start_time
            error = str(e)
            if self.goal_manager:
                self.goal_manager._log("task_execution_error", {"task_id": task.id, "tool": tool_name, "error": error, "execution_time": execution_time})
            return TaskResult(task_id=task.id, status=TaskStatus.FAILED, output=output, error=error, execution_time=execution_time)

    def _check_dependencies(self, task_id, completed_tasks):
        if self.planner:
            plan = self.planner.get_plan(task_id)
            if plan:
                task = next((t for t in plan.tasks if t.id == task_id), None)
                if task:
                    for dep_id in task.dependencies:
                        if dep_id not in completed_tasks:
                            return False
                    return True
        return True

    def execute_plan(self, plan_id, timeout=None):
        if not self.planner:
            return {"ok": False, "error": "Planner non configurato"}

        plan = self.planner.get_plan(plan_id)
        if not plan:
            return {"ok": False, "error": f"Piano {plan_id} non trovato"}

        self._log("plan_execution_start", {"plan_id": plan_id, "goal_id": plan.goal_id, "task_count": len(plan.tasks)})

        completed_tasks = []
        failed_tasks = []
        all_results = []
        remaining = len(plan.tasks)

        while remaining > 0:
            progress_made = False
            for task in plan.tasks:
                if task.status in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED):
                    continue
                if not self._check_dependencies(task.id, completed_tasks):
                    continue
                result = self._execute_task(task)
                all_results.append(result)
                if result.status == TaskStatus.COMPLETED:
                    completed_tasks.append(task.id)
                    progress_made = True
                elif result.status == TaskStatus.FAILED:
                    failed_tasks.append(task.id)
                    if task.error and "critical" in task.error.lower():
                        self._log("plan_failed_critical", {"plan_id": plan_id, "failed_task": task.id, "error": result.error})
                        break
                remaining -= 1

            if not progress_made:
                self._log("plan_stuck", {"plan_id": plan_id, "completed": len(completed_tasks), "remaining": remaining})
                break

        success = len(failed_tasks) == 0 and len(completed_tasks) == len(plan.tasks)
        result = {
            "ok": success,
            "plan_id": plan_id,
            "goal_id": plan.goal_id,
            "completed_tasks": len(completed_tasks),
            "total_tasks": len(plan.tasks),
            "failed_tasks": failed_tasks,
            "results": [
                {
                    "task_id": r.task_id,
                    "status": r.status,
                    "output": r.output[:200] if r.output else "",
                    "error": r.error[:200] if r.error else "",
                    "execution_time": r.execution_time
                }
                for r in all_results
            ]
        }
        if success:
            self._log("plan_completed", {"plan_id": plan_id, "completed": len(completed_tasks), "total": len(plan.tasks)})
        else:
            self._log("plan_failed", {"plan_id": plan_id, "completed": len(completed_tasks), "total": len(plan.tasks), "failed": failed_tasks})
        return result

    def _execute_task(self, task):
        start_time = time.time()
        if not self._check_resource_limits():
            return TaskResult(task_id=task.id, status=TaskStatus.FAILED, error="Limiti di memoria non applicabili (fail-closed)")
        last_error = ""
        for attempt in range(self.max_retries + 1):
            result = self._execute_task_tool(task, task.description[:20] if task.description else "task", task.dependencies or [])
            if result.status == TaskStatus.COMPLETED:
                return result
            last_error = result.error or "Unknown error"
            if attempt < self.max_retries:
                time.sleep(0.5)
        execution_time = time.time() - start_time
        return TaskResult(task_id=task.id, status=TaskStatus.FAILED, error=last_error, execution_time=execution_time)

    def _log(self, event, data):
        import time
        data.update({"timestamp": time.time(), "event": event})
        if self.goal_manager:
            self.goal_manager._log(event, data)

    def get_execution_history(self):
        history = []
        if self.goal_manager:
            history.extend(self.goal_manager.get_history())
        return history


if __name__ == "__main__":
    print("TaskExecutor module loaded successfully")
