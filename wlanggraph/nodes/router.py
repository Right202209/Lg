from __future__ import annotations

from ..observability import build_trace_event
from ..state.schema import GraphState


def router_node(state: GraphState) -> GraphState:
    diagnosis = state.get("last_diagnosis") or {}
    kind = diagnosis.get("kind", "unknown_failure")
    retry_count = state.get("retry_count", 0)
    max_retries = state.get("limits", {}).get("retry_count", 2)

    if kind in {"lint_failed", "typecheck_failed", "test_failed", "verification_failed"} and retry_count < max_retries:
        route_name = "retry_edit"
        retry_count += 1
    elif kind == "patch_generation_failed" and state.get("plan_round", 0) < state.get("limits", {}).get("plan_rounds", 2):
        route_name = "replan"
    elif kind == "patch_context_mismatch" and state.get("context_round", 0) < state.get("limits", {}).get("context_rounds", 2):
        route_name = "recontext"
    else:
        route_name = "fail"

    if kind in {"repeated_same_failure", "no_progress_failure"}:
        route_name = "fail"

    return {
        "retry_count": retry_count,
        "last_route": route_name,
        "status": "routed",
        "messages": [f"Router selected {route_name}."],
        "trace_events": [
            build_trace_event(
                "router",
                f"Router selected {route_name}.",
                status="routed",
                details={"diagnosis": kind, "retry_count": retry_count},
            )
        ],
    }


def route_after_router(state: GraphState) -> str:
    route_name = state.get("last_route")
    if route_name == "retry_edit":
        return "editor"
    if route_name == "replan":
        return "planner"
    if route_name == "recontext":
        return "context_scan"
    return "finish"
