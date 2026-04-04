from __future__ import annotations

from ..observability import build_trace_event
from ..state.schema import GraphState
from ..tools.filesystem import WorkspaceViolationError, resolve_workspace_path
from ..tools.verify import build_verification_policy


def policy_check_node(state: GraphState) -> GraphState:
    if state["mode"] != "edit":
        return {
            "pending_approval": None,
            "status": "policy_ready",
            "messages": ["Policy check skipped because mode is not edit."],
            "trace_events": [
                build_trace_event(
                    "policy_check",
                    "Skipped policy checks because mode is not edit.",
                    status="policy_ready",
                )
            ],
        }

    plan = state.get("plan", {})
    paths_to_validate = list(plan.get("target_files", []))
    paths_to_validate.extend(str(operation["path"]) for operation in plan.get("patches", []))
    verification_steps = list(plan.get("verification", []))
    verification_policy = plan.get("verification_policy") or build_verification_policy(
        verification_steps,
        preset=plan.get("verification_preset", state.get("verify_preset", "default")),
        profile=plan.get("verification_profile", state.get("verification_profile", "preset")),
    )

    try:
        for path in paths_to_validate:
            resolve_workspace_path(state["workspace_root"], path)
    except WorkspaceViolationError as exc:
        return {
            "pending_approval": None,
            "status": "policy_denied",
            "last_diagnosis": {
                "kind": "path_out_of_bounds",
                "reason": str(exc),
            },
            "last_error": {
                "kind": "path_out_of_bounds",
                "reason": str(exc),
            },
            "messages": [str(exc)],
            "trace_events": [
                build_trace_event(
                    "policy_check",
                    "Rejected plan because it escaped the workspace.",
                    status="policy_denied",
                    details={"reason": str(exc)},
                )
            ],
        }

    if verification_policy["has_unsafe_commands"]:
        return {
            "pending_approval": None,
            "status": "policy_denied",
            "last_diagnosis": {
                "kind": "verification_command_not_allowed",
                "reason": "Verification plan contains unsupported shell control operators.",
            },
            "last_error": {
                "kind": "verification_command_not_allowed",
                "reason": "Verification plan contains unsupported shell control operators.",
                "details": {
                    "issues": list(verification_policy.get("issues", [])),
                    "commands": [
                        entry["normalized_command"]
                        for entry in verification_policy.get("commands", [])
                        if not entry["is_safe"]
                    ],
                },
            },
            "messages": ["Policy denied the verification plan because one or more commands are unsafe."],
            "trace_events": [
                build_trace_event(
                    "policy_check",
                    "Rejected unsafe verification command.",
                    status="policy_denied",
                    details={"verification_policy": verification_policy},
                )
            ],
        }

    requested_flags: dict[str, bool] = {}
    if (
        plan.get("patches")
        and not state.get("dry_run", True)
        and not state.get("allow_writes", False)
    ):
        requested_flags["allow_writes"] = True

    if (
        verification_steps
        and not state.get("dry_run", True)
        and not state.get("allow_shell", False)
    ):
        requested_flags["allow_shell"] = True

    if requested_flags:
        return {
            "pending_approval": {
                "kind": "policy_approval",
                "message": "This run needs elevated permissions before it can continue.",
                "requested_flags": requested_flags,
                "task_goal": state["task_goal"],
                "requested_commands": list(verification_steps),
                "verification_policy": verification_policy,
            },
            "status": "awaiting_approval",
            "messages": [f"Policy check requested approval for {requested_flags}."],
            "trace_events": [
                build_trace_event(
                    "policy_check",
                    "Requested approval for side effects.",
                    status="awaiting_approval",
                    details={"requested_flags": requested_flags},
                )
            ],
        }

    return {
        "pending_approval": None,
        "status": "policy_ready",
        "messages": ["Policy check passed."],
        "trace_events": [
            build_trace_event(
                "policy_check",
                "Policy check passed.",
                status="policy_ready",
                details={"verification_policy": verification_policy},
            )
        ],
    }


def route_after_policy_check(state: GraphState) -> str:
    if state.get("status") == "awaiting_approval":
        return "approval_gate"
    if state.get("status") == "policy_denied":
        return "finish"
    return "editor"
