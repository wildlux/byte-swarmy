#!/usr/bin/env python3
"""Main Orchestration — Milestone M1

Demo flow for BYTE-SWARMY Autonomous Core.
"""
from __future__ import annotations
import sys
import os
import time
from pathlib import Path

# Add module path PARENT directory (where modules live)
_module_dir = os.path.dirname(os.path.abspath(__file__))
if _module_dir not in sys.path:
    sys.path.insert(0, _module_dir)

from GOAL_MANAGER import GoalManager, Objective, GoalStatus
from autonomous_planner import AutonomousPlanner, Plan, Task, PlanStatus
from task_executor import TaskExecutor, TaskStatus


def run_demo() -> dict[str, Any]:
    """Esegue il flusso completo M1 demo."""
    
    print("=" * 70)
    print("BYTE-SWARMY — Milestone M1: Autonomous Core — DEMO")
    print("=" * 70)
    
    start_total = time.time()
    
    # --- FASE 1: Goal Manager ---
    print("\n[1/4] Initializing Goal Manager...")
    goal_mgr = GoalManager()
    
    objective = goal_mgr.create_objective(
        description="Orchestrazione multi-agent locale con sicurezza rafforzata",
        success_criteria=" tutti gli agenti completano i task in sicurezza",
        owner="autonomous_agent"
    )
    
    print(f"   ✓ Obiettivo creato: {objective.id}")
    print(f"   ✓ Descrizione: {objective.description}")
    print(f"   ✓ Criteri successo: {objective.success_criteria}")
    print(f"   ✓ Stato iniziale: {objective.status.name}")
    
    # --- FASE 2: Autonomous Planner ---
    print("\n[2/4] Initializing Autonomous Planner...")
    planner = AutonomousPlanner(goal_manager=goal_mgr)
    
    plan = planner.create_plan(objective.id)
    if not plan:
        return {
            "ok": False,
            "error": "Failed to create plan"
        }
    
    print(f"   ✓ Piano creato: {plan.id}")
    print(f"   ✓ Numero task: {len(plan.tasks)}")
    print(f"   ✓ Status piano: {plan.status.name}")
    
    for i, task in enumerate(plan.tasks, 1):
        deps_info = f" (deps: {task.dependencies})" if task.dependencies else ""
        print(f"   {i}. {task.description}{deps_info} (priority={task.priority})")
    
    # --- FASE 3: Task Executor ---
    print("\n[3/4] Initializing Task Executor...")
    executor = TaskExecutor()
    executor.set_tool_set(None)
    executor.set_limits(
        memory_mb=256,
        cpu_seconds=120,
        timeout=30
    )
    
    executor.goal_manager = goal_mgr
    executor.planner = planner
    
    print(f"   ✓ Limiti risorse: memory=256MB, cpu=120s, timeout=30s")
    print(f"   ✓ Retry max: {executor.max_retries}")
    
    # --- ESEGUIRE PIANO ---
    print("\n[4/4] Executing plan...")
    print("   Esecuzione task in ordine Topological (rispettando dipendenze)...")
    
    execution_result = executor.execute_plan(plan.id, timeout=30)
    
    total_time = time.time() - start_total
    
    # --- RISULTATO FINALE ---
    print("\n" + "=" * 70)
    print("RISULTATO ESECUZIONE")
    print("=" * 70)
    
    ok = execution_result.get("ok", False)
    completed = execution_result.get("completed_tasks", 0)
    total_tasks = execution_result.get("total_tasks", 1)
    failed = execution_result.get("failed_tasks", [])
    results = execution_result.get("results", [])
    
    print(f"   ✓ Piano: {execution_result.get('plan_id', 'N/A')}")
    print(f"   ✓ Obiettivo: {execution_result.get('goal_id', 'N/A')}")
    print(f"   ✓ Task completati: {completed}/{total_tasks}")
    print(f"   ✓ Task falliti: {len(failed)}")
    print(f"   ✓ Tempo totale: {total_time:.2f}s")
    
    if ok:
        print("\n   [SUCCESS] Piano completato con successo!")
    else:
        print(f"\n   [PARTIAL] Piano parzialmente completato")
        print(f"   Task falliti: {failed}")
    
    # Dettaglio risultati per task
    print("\n   Dettaglio per task:")
    for r in results:
        status_marker = "✓" if r["status"] == TaskStatus.COMPLETED else "✗"
        output_preview = r["output"][:80] if r["output"] else ""
        error_preview = f" | Errore: {r['error'][:60]}" if r["error"] else ""
        print(f"   {status_marker} {r['task_id'][:8]}: {output_preview}{error_preview}")
    
    # Log goal manager
    print(f"\n   Log eventi Goal Manager: {len(goal_mgr.get_history())} eventi")
    
    print("\n" + "=" * 70)
    
    return {
        "ok": ok,
        "total_time": total_time,
        "completed_tasks": completed,
        "total_tasks": total_tasks,
        "failed_task_ids": failed,
        "execution_result": execution_result
    }


if __name__ == "__main__":
    result = run_demo()
    sys.exit(0 if result["ok"] else 1)
