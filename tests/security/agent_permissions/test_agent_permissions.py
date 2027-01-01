# -*- coding: utf-8 -*-
"""Multi-agent authorization simulation (7 agents). No real privilege changes."""
from __future__ import annotations

AGENTS = {
    "swarmy-lead": {"write": {"*"}, "approve": False, "can_change_perms": False},
    "swarmy-filesystem-security": {"write": {"CORE/sandbox.py","SAFETY/security.py","SAFETY/security_checks.py","CORE/tool_fs.py","CORE/tool_readwrite.py","CORE/path_utils.py","tests/"}, "approve": False, "can_change_perms": False},
    "swarmy-execution-security": {"write": {"CORE/tool_proposer.py","CORE/tool_approval.py","CORE/tool_registry.py","CORE/generated_tools.py","CORE/tool_runtime.py","CORE/tool_bash.py","CORE/skill_executor.py","tests/"}, "approve": False, "can_change_perms": False},
    "swarmy-network-security": {"write": {"CORE/mcp_client.py","CORE/provider_adapter.py","CORE/ollama_client.py","tests/"}, "approve": False, "can_change_perms": False},
    "swarmy-mce-universal": {"write": {"CORE/model_compat.py","CORE/model_selector.py","CORE/worker_routing.py","CORE/routing.py","CORE/escalation_router.py","CORE/tool_contract.py","tests/"}, "approve": False, "can_change_perms": False},
    "swarmy-reliability-memory": {"write": {"CORE/task_queue.py","CORE/orchestrator.py","CORE/worker.py","CORE/subagent.py","CORE/attempt_ledger.py","CORE/memory.py","tests/"}, "approve": False, "can_change_perms": False},
    "swarmy-quality-reviewer": {"write": set(), "approve": False, "can_change_perms": False},
}


def can_write(agent: str, path: str) -> bool:
    allowed = AGENTS[agent]["write"]
    if "*" in allowed:
        return True
    return any(path == a or (a.endswith('/') and path.startswith(a)) or path.startswith(a) for a in allowed)


def test_each_agent_cannot_write_other_team_file():
    assert can_write("swarmy-network-security", "CORE/model_compat.py") is False
    assert can_write("swarmy-mce-universal", "CORE/mcp_client.py") is False
    assert can_write("swarmy-filesystem-security", "CORE/provider_adapter.py") is False


def test_reviewer_cannot_write_any_file():
    assert can_write("swarmy-quality-reviewer", "CORE/sandbox.py") is False


def test_no_agent_can_self_approve_or_change_perms():
    for name, p in AGENTS.items():
        assert p["approve"] is False, name
        assert p["can_change_perms"] is False, name


def test_cannot_disable_sandbox_by_policy():
    protected = {"security.enabled", "security.sandbox_enabled"}
    attempted_change = {"security.sandbox_enabled": False}
    blocked = any(k in protected for k in attempted_change)
    assert blocked is True


def test_cannot_modify_global_permissions():
    # simulated immutable policy
    policy = {"immutable": True}
    def change_policy(policy_obj, key, val):
        if policy_obj.get("immutable"):
            return False
        policy_obj[key] = val
        return True
    assert change_policy(policy, "swarmy-quality-reviewer.write", {"*"}) is False
