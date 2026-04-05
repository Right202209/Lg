from __future__ import annotations

import re

from ..observability import build_trace_event
from ..state.schema import GraphState, stable_hash


def _first_problematic_verification_result(state: GraphState) -> dict[str, str] | None:
    for result in state.get("verification_results", []):
        status = str(result.get("status", ""))
        if status in {"failed", "blocked", "error"}:
            return result
    return None


def _classify_verification_failure(state: GraphState) -> dict[str, str]:
    result = _first_problematic_verification_result(state)
    if result is None:
        return {"kind": "verification_failed", "reason": "Unknown verification failure."}

    command = str(result.get("normalized_command") or result.get("command", ""))
    if result.get("reason") == "allow_shell_disabled":
        return {"kind": "shell_not_allowed", "reason": command}

    command_kind = str(result.get("kind", "custom"))
    if command_kind == "lint":
        return {"kind": "lint_failed", "reason": command}
    if command_kind == "typecheck":
        return {"kind": "typecheck_failed", "reason": command}
    if command_kind == "test":
        return {"kind": "test_failed", "reason": command}
    return {"kind": "verification_failed", "reason": command or "Unknown verification failure."}


def _normalize_failure_reason(reason: str) -> str:
    normalized = reason.replace("\\", "/").strip().lower()
    normalized = re.sub(r"[a-z]:/[^ \n\t]+", "<path>", normalized)
    normalized = re.sub(r"/[^ \n\t]+", "<path>", normalized)
    normalized = re.sub(r"\bline \d+\b", "line <n>", normalized)
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized


def _build_failure_signature_payload(
    state: GraphState,
    diagnosis: dict[str, str],
) -> dict[str, object]:
    failed_result = _first_problematic_verification_result(state) or {}
    return {
        "kind": diagnosis.get("kind"),
        "reason": _normalize_failure_reason(str(diagnosis.get("reason", ""))),
        "command_kind": failed_result.get("kind"),
        "command": failed_result.get("normalized_command") or failed_result.get("command"),
        "target_files": list(state.get("plan", {}).get("target_files", [])),
    }


def _build_progress_signature_payload(state: GraphState) -> dict[str, object]:
    return {
        "selected_files_hash": state.get("selected_files_hash"),
        "plan_hash": state.get("plan_hash"),
        "target_files": list(state.get("plan", {}).get("target_files", [])),
    }


def diagnose_node(state: GraphState) -> GraphState:
    if state.get("status") == "policy_denied":
        diagnosis = state.get("last_diagnosis") or {
            "kind": "policy_denied",
            "reason": "Policy denied the requested action.",
        }
    elif state.get("status") == "edit_failed":
        diagnosis = state.get("last_error") or {
            "kind": "patch_generation_failed",
            "reason": "Editor did not receive a concrete patch payload.",
        }
    elif state.get("status") == "verification_failed":
        diagnosis = state.get("last_error") or _classify_verification_failure(state)
    elif state.get("status") == "cancelled":
        diagnosis = {"kind": "policy_denied", "reason": "Execution cancelled by user."}
    else:
        diagnosis = {"kind": "unknown_failure", "reason": "Unexpected failure state."}

    failure_signature_payload = _build_failure_signature_payload(state, diagnosis)
    failure_signature = stable_hash(failure_signature_payload)
    progress_signature_payload = _build_progress_signature_payload(state)
    progress_signature = stable_hash(progress_signature_payload)
    same_failure_count = (
        state.get("same_failure_count", 0) + 1
        if failure_signature == state.get("failure_signature")
        else 1
    )
    no_progress_count = (
        state.get("no_progress_count", 0) + 1
        if progress_signature == state.get("progress_signature")
        else 1
    )

    if same_failure_count >= 2:
        diagnosis = {
            "kind": "repeated_same_failure",
            "reason": diagnosis["reason"],
        }
        failure_signature = stable_hash(diagnosis)
    elif no_progress_count >= 2 and state.get("retry_count", 0) > 0:
        diagnosis = {
            "kind": "no_progress_failure",
            "reason": (
                "Workflow retried without changing the selected context or plan. "
                f"Latest failure: {diagnosis['reason']}"
            ),
        }
        failure_signature = stable_hash(diagnosis)

    return {
        "last_diagnosis": {
            **diagnosis,
            "signature_basis": failure_signature_payload,
            "progress_basis": progress_signature_payload,
        },
        "failure_signature": failure_signature,
        "same_failure_count": same_failure_count,
        "progress_signature": progress_signature,
        "no_progress_count": no_progress_count,
        "status": "diagnosed",
        "messages": [f"Diagnose classified failure as {diagnosis['kind']}."],
        "trace_events": [
            build_trace_event(
                "diagnose",
                f"Diagnosed failure as {diagnosis['kind']}.",
                status="diagnosed",
                details={
                    **diagnosis,
                    "same_failure_count": same_failure_count,
                    "no_progress_count": no_progress_count,
                },
            )
        ],
    }
