from __future__ import annotations

from ..observability import build_trace_event
from ..state.schema import GraphState


def context_select_node(state: GraphState) -> GraphState:
    selected_files = state.get("selected_files", [])
    max_rounds = state.get("limits", {}).get("context_rounds", 2)

    if selected_files:
        context_status = "ready"
    elif state.get("context_round", 0) < max_rounds:
        context_status = "needs_more_context"
    else:
        context_status = "maxed_out"

    return {
        "context_status": context_status,
        "status": "context_selected",
        "messages": [f"Context selection decided: {context_status}."],
        "trace_events": [
            build_trace_event(
                "context_select",
                f"Context status set to {context_status}.",
                status="context_selected",
            )
        ],
    }


def route_after_context_select(state: GraphState) -> str:
    if state.get("context_status") == "needs_more_context":
        return "context_scan"
    return "planner"
