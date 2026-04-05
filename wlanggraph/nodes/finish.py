from __future__ import annotations

from ..observability import build_trace_event
from ..state.schema import GraphState


def _build_analysis_summary(
    state: GraphState,
    *,
    outcome: str,
) -> str:
    analysis_report = dict(state.get("analysis_report", {}))
    target_files = list(analysis_report.get("target_files", []))
    key_observations = list(analysis_report.get("key_observations", []))
    next_steps = list(analysis_report.get("suggested_next_steps", []))
    open_questions = list(analysis_report.get("open_questions", []))
    return (
        f"Outcome: {outcome}\n"
        f"Mode: {state['mode']}\n"
        f"Task: {state['task_goal']}\n"
        f"Primary intent: {analysis_report.get('primary_intent', '(unknown)')}\n"
        f"Relevant files: {', '.join(target_files) or '(none)'}\n"
        f"Analysis findings: {' | '.join(key_observations) or '(none)'}\n"
        f"Suggested next steps: {' | '.join(next_steps) or '(none)'}\n"
        f"Open questions: {' | '.join(open_questions) or '(none)'}"
    )


def _describe_edit_disposition(
    *,
    execution_readiness: str,
    proposed_paths: list[str],
    applied_paths: list[str],
) -> str:
    if applied_paths:
        return "applied edits"
    if proposed_paths and execution_readiness == "proposal_only":
        return "proposal only; no executable patch plan was generated"
    if proposed_paths and execution_readiness == "executable":
        return "patch preview only"
    if proposed_paths:
        return "proposed edits only"
    if execution_readiness == "needs_more_context":
        return "no edits yet; more repository context is required"
    if execution_readiness == "needs_patch_strategy":
        return "no edits yet; the planner did not produce a concrete patch strategy"
    return "(none)"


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

    plan = state.get("plan", {})
    target_files = plan.get("target_files", [])
    verification_results = state.get("verification_results", [])
    proposed_paths = [edit.get("path", "") for edit in state.get("proposed_edits", [])]
    applied_paths = [edit.get("path", "") for edit in state.get("applied_edits", [])]
    execution_readiness = str(plan.get("execution_readiness", "(unknown)"))
    plan_source = str(plan.get("plan_source", "(unknown)"))
    edit_disposition = _describe_edit_disposition(
        execution_readiness=execution_readiness,
        proposed_paths=[str(path) for path in proposed_paths if path],
        applied_paths=[str(path) for path in applied_paths if path],
    )
    diagnosis = state.get("last_diagnosis") or {}
    diagnosis_kind = str(diagnosis.get("kind", ""))
    failure_reason = (
        diagnosis.get("reason")
        if diagnosis_kind in {"no_progress_failure", "repeated_same_failure"}
        else (state.get("last_error") or {}).get("reason")
        or diagnosis.get("reason")
        or "(none)"
    )
    verification_summary = ", ".join(
        f"{result.get('kind', 'custom')}={result.get('status', 'unknown')}"
        for result in verification_results
    ) or "(none)"
    remaining_risks = list(plan.get("missing_information", []))
    if state.get("last_diagnosis"):
        remaining_risks.append(str(state["last_diagnosis"].get("kind", "")))
    final_summary = (
        _build_analysis_summary(state, outcome=outcome)
        if state["mode"] == "analyze"
        else (
            f"Outcome: {outcome}\n"
            f"Mode: {state['mode']}\n"
            f"Task: {state['task_goal']}\n"
            f"Target files: {', '.join(target_files) or '(none)'}\n"
            f"Plan source: {plan_source}\n"
            f"Execution readiness: {execution_readiness}\n"
            f"Edit disposition: {edit_disposition}\n"
            f"Proposed edits: {', '.join(str(path) for path in proposed_paths) or '(none)'}\n"
            f"Applied edits: {', '.join(str(path) for path in applied_paths) or '(none)'}\n"
            f"Verification steps: {len(verification_results)}\n"
            f"Verification summary: {verification_summary}\n"
            f"Diagnosis: {diagnosis.get('kind', '(none)')}\n"
            f"Failure reason: {failure_reason}\n"
            f"Remaining risks: {', '.join(risk for risk in remaining_risks if risk) or '(none)'}"
        )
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
                    "diagnosis": diagnosis,
                },
            )
        ],
    }
