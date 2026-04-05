from __future__ import annotations

from ..observability import build_trace_event
from ..state.schema import GraphState


def plan_review_node(state: GraphState) -> GraphState:
    plan = state.get("plan", {})
    target_files = plan.get("target_files", [])
    is_executable = bool(plan.get("is_executable", False))
    task_actionable = bool(plan.get("task_actionable", True))
    task_mode_mismatch = bool(plan.get("task_mode_mismatch", False))
    missing_context_roles = list(plan.get("missing_context_roles", []))
    max_context_rounds = state.get("limits", {}).get("context_rounds", 2)
    max_plan_rounds = state.get("limits", {}).get("plan_rounds", 2)
    failure_reason: str | None = None

    if not task_actionable:
        plan_status = "failed"
        failure_reason = str(
            plan.get("actionability_reason")
            or "Need a concrete repository task before the workflow can continue."
        )
    elif task_mode_mismatch:
        plan_status = "failed"
        failure_reason = str(
            plan.get("missing_information", ["Task mode mismatch."])[0]
        )
    elif state["mode"] == "analyze":
        plan_status = "analyze_only"
    elif state["mode"] == "plan":
        plan_status = "plan_only"
    elif missing_context_roles and state.get("context_round", 0) < max_context_rounds:
        plan_status = "needs_context"
    elif missing_context_roles:
        plan_status = "failed"
        failure_reason = (
            "Planner could not find required file roles in context: "
            + ", ".join(missing_context_roles)
            + "."
        )
    elif is_executable:
        plan_status = "ready"
    elif target_files and state.get("dry_run", True):
        plan_status = "ready_proposal_only"
    elif not target_files and state.get("context_round", 0) < max_context_rounds:
        plan_status = "needs_context"
    elif not is_executable and state.get("plan_round", 0) < max_plan_rounds:
        plan_status = "needs_replan"
    elif not target_files:
        plan_status = "failed"
        failure_reason = "Planner could not identify concrete target files."
    else:
        plan_status = "failed"
        failure_reason = "Planner could not produce an executable patch strategy for edit mode."

    return {
        "plan_status": plan_status,
        "status": "plan_reviewed",
        "last_error": None
        if failure_reason is None
        else {
            "kind": "plan_not_executable",
            "reason": failure_reason,
        },
        "messages": [f"Plan review decided: {plan_status}."],
        "trace_events": [
            build_trace_event(
                "plan_review",
                f"Plan review chose {plan_status}.",
                status="plan_reviewed",
                details={
                    "plan_status": plan_status,
                    "is_executable": is_executable,
                    "task_actionable": task_actionable,
                    "task_mode_mismatch": task_mode_mismatch,
                    "target_files": list(target_files),
                    "missing_context_roles": missing_context_roles,
                    "failure_reason": failure_reason,
                },
            )
        ],
    }


def route_after_plan_review(state: GraphState) -> str:
    plan_status = state.get("plan_status")
    if plan_status == "needs_context":
        return "context_scan"
    if plan_status == "needs_replan":
        return "planner"
    if plan_status in {"analyze_only", "plan_only", "failed"}:
        return "finish"
    return "policy_check"
