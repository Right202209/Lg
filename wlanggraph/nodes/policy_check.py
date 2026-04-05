from __future__ import annotations

from collections import defaultdict

from ..observability import build_trace_event
from ..state.schema import GraphState
from ..tools.filesystem import WorkspaceViolationError, resolve_workspace_path
from ..tools.verify import build_verification_policy


def _estimate_operation_bytes(operation: dict[str, object]) -> int:
    op = str(operation.get("op", ""))
    if op == "replace_text":
        old = str(operation.get("old", ""))
        new = str(operation.get("new", ""))
        return max(len(old.encode("utf-8")), len(new.encode("utf-8")))
    if op == "write_file":
        return len(str(operation.get("content", "")).encode("utf-8"))
    if op in {"append_text", "prepend_text", "insert_before", "insert_after"}:
        return len(str(operation.get("text", "")).encode("utf-8"))
    return 0


def _build_patch_budget_summary(patches: list[dict[str, object]]) -> dict[str, object]:
    patched_paths = []
    estimated_bytes_by_path: dict[str, int] = defaultdict(int)
    for operation in patches:
        path = str(operation.get("path", ""))
        if path and path not in patched_paths:
            patched_paths.append(path)
        if path:
            estimated_bytes_by_path[path] += _estimate_operation_bytes(operation)
    return {
        "patched_paths": patched_paths,
        "patched_file_count": len(patched_paths),
        "patch_operation_count": len(patches),
        "estimated_bytes_by_path": dict(estimated_bytes_by_path),
        "max_estimated_file_write_bytes": max(estimated_bytes_by_path.values(), default=0),
    }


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
    patches = list(plan.get("patches", []))
    paths_to_validate.extend(str(operation["path"]) for operation in patches)
    verification_steps = list(plan.get("verification", []))
    patch_budget = _build_patch_budget_summary(patches)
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

    if not state.get("dry_run", True):
        max_files_changed = int(state.get("limits", {}).get("files_changed", 5))
        if int(patch_budget["patched_file_count"]) > max_files_changed:
            failure_reason = (
                "Patch plan exceeds the changed-file budget: "
                f"{patch_budget['patched_file_count']} files > {max_files_changed}."
            )
            return {
                "pending_approval": None,
                "status": "policy_denied",
                "last_diagnosis": {
                    "kind": "edit_budget_exceeded",
                    "reason": failure_reason,
                },
                "last_error": {
                    "kind": "edit_budget_exceeded",
                    "reason": failure_reason,
                    "details": patch_budget,
                },
                "messages": [failure_reason],
                "trace_events": [
                    build_trace_event(
                        "policy_check",
                        "Rejected patch plan because it exceeded the changed-file budget.",
                        status="policy_denied",
                        details={"patch_budget": patch_budget},
                    )
                ],
            }

        max_patch_operations = int(state.get("limits", {}).get("patch_operations", 20))
        if int(patch_budget["patch_operation_count"]) > max_patch_operations:
            failure_reason = (
                "Patch plan exceeds the patch-operation budget: "
                f"{patch_budget['patch_operation_count']} operations > {max_patch_operations}."
            )
            return {
                "pending_approval": None,
                "status": "policy_denied",
                "last_diagnosis": {
                    "kind": "edit_budget_exceeded",
                    "reason": failure_reason,
                },
                "last_error": {
                    "kind": "edit_budget_exceeded",
                    "reason": failure_reason,
                    "details": patch_budget,
                },
                "messages": [failure_reason],
                "trace_events": [
                    build_trace_event(
                        "policy_check",
                        "Rejected patch plan because it exceeded the patch-operation budget.",
                        status="policy_denied",
                        details={"patch_budget": patch_budget},
                    )
                ],
            }

        max_file_write_bytes = int(state.get("limits", {}).get("file_write_bytes", 200_000))
        oversized_paths = {
            path: estimated_bytes
            for path, estimated_bytes in dict(patch_budget["estimated_bytes_by_path"]).items()
            if int(estimated_bytes) > max_file_write_bytes
        }
        if oversized_paths:
            offending_path, offending_bytes = next(iter(oversized_paths.items()))
            failure_reason = (
                "Patch plan exceeds the per-file write budget: "
                f"{offending_path} requests {offending_bytes} bytes > {max_file_write_bytes}."
            )
            return {
                "pending_approval": None,
                "status": "policy_denied",
                "last_diagnosis": {
                    "kind": "edit_budget_exceeded",
                    "reason": failure_reason,
                },
                "last_error": {
                    "kind": "edit_budget_exceeded",
                    "reason": failure_reason,
                    "details": {
                        **patch_budget,
                        "oversized_paths": oversized_paths,
                    },
                },
                "messages": [failure_reason],
                "trace_events": [
                    build_trace_event(
                        "policy_check",
                        "Rejected patch plan because it exceeded the per-file write budget.",
                        status="policy_denied",
                        details={
                            "patch_budget": patch_budget,
                            "oversized_paths": oversized_paths,
                        },
                    )
                ],
            }

    if verification_policy["has_unsafe_commands"]:
        policy_issues = list(verification_policy.get("issues", []))
        failure_reason = (
            policy_issues[0]
            if policy_issues
            else "Verification plan contains unsupported shell control operators."
        )
        return {
            "pending_approval": None,
            "status": "policy_denied",
            "last_diagnosis": {
                "kind": "verification_command_not_allowed",
                "reason": failure_reason,
            },
            "last_error": {
                "kind": "verification_command_not_allowed",
                "reason": failure_reason,
                "details": {
                    "issues": policy_issues,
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
                    details={
                        "requested_flags": requested_flags,
                        "patch_budget": patch_budget,
                    },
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
                    details={
                        "verification_policy": verification_policy,
                        "patch_budget": patch_budget,
                    },
                )
            ],
        }


def route_after_policy_check(state: GraphState) -> str:
    if state.get("status") == "awaiting_approval":
        return "approval_gate"
    if state.get("status") == "policy_denied":
        return "finish"
    return "editor"
