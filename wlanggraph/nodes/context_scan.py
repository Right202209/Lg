from __future__ import annotations

from ..observability import build_trace_event
from ..context.repo_map import build_repo_context
from ..state.schema import GraphState, stable_hash


def context_scan_node(state: GraphState) -> GraphState:
    next_round = state.get("context_round", 0) + 1
    context = build_repo_context(
        state["workspace_root"],
        state["task_goal"],
        round_index=next_round,
    )
    return {
        "context_round": next_round,
        "repo_summary": str(context["repo_summary"]),
        "repo_map": dict(context["repo_map"]),
        "selected_files": list(context["selected_files"]),
        "selected_file_snippets": dict(context["selected_file_snippets"]),
        "context_status": str(context["context_status"]),
        "selected_files_hash": stable_hash(context["selected_files"]),
        "status": "context_scanned",
        "messages": [
            f"Context scan round {next_round} selected {len(context['selected_files'])} files."
        ],
        "trace_events": [
            build_trace_event(
                "context_scan",
                "Scanned workspace context.",
                status="context_scanned",
                details={
                    "round": next_round,
                    "selected_files": list(context["selected_files"]),
                },
            )
        ],
    }
