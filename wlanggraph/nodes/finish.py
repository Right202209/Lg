from __future__ import annotations

from ..observability import build_trace_event
from ..state.schema import GraphState


def finish_node(state: GraphState) -> GraphState:
    if state.get("status") == "cancelled":
        outcome = "cancelled"
    elif state.get("status") == "policy_denied":
        outcome = "failed"
    elif state["mode"] == "plan":
        outcome = "plan-only"
    elif state["mode"] == "analyze":
        outcome = "completed"
    elif state.get("last_route") == "fail":
        outcome = "failed"
    elif state.get("plan_status") == "failed":
        outcome = "failed"
    elif state.get("status") in {"edit_failed", "verification_failed", "failed"}:
        outcome = "failed"
    elif (state.get("last_error") or {}).get("kind") == "plan_not_executable":
        outcome = "failed"
    else:
        outcome = "completed"

    target_files = state.get("plan", {}).get("target_files", [])
    verification_results = state.get("verification_results", [])
    proposed_paths = [edit.get("path", "") for edit in state.get("proposed_edits", [])]
    applied_paths = [edit.get("path", "") for edit in state.get("applied_edits", [])]
    verification_summary = ", ".join(
        f"{result.get('kind', 'custom')}={result.get('status', 'unknown')}"
        for result in verification_results
    ) or "(none)"
    remaining_risks = list(state.get("plan", {}).get("missing_information", []))
    if state.get("last_diagnosis"):
        remaining_risks.append(str(state["last_diagnosis"].get("kind", "")))
    final_summary = (
        f"Outcome: {outcome}\n"
        f"Mode: {state['mode']}\n"
        f"Task: {state['task_goal']}\n"
        f"Target files: {', '.join(target_files) or '(none)'}\n"
        f"Proposed edits: {', '.join(str(path) for path in proposed_paths) or '(none)'}\n"
        f"Applied edits: {', '.join(str(path) for path in applied_paths) or '(none)'}\n"
        f"Verification steps: {len(verification_results)}\n"
        f"Verification summary: {verification_summary}\n"
        f"Diagnosis: {(state.get('last_diagnosis') or {}).get('kind', '(none)')}\n"
        f"Remaining risks: {', '.join(risk for risk in remaining_risks if risk) or '(none)'}"
    )
    return {
        "status": outcome,
        "final_summary": final_summary,
        "messages": [final_summary],
        "trace_events": [
            build_trace_event(
                "finish",
                f"Workflow finished with outcome {outcome}.",
                status=outcome,
                details={
                    "target_files": target_files,
                    "proposed_edits": proposed_paths,
                    "applied_edits": applied_paths,
                    "verification_results": verification_results,
                    "diagnosis": state.get("last_diagnosis"),
                },
            )
        ],
    }
