from __future__ import annotations

from ..observability import build_trace_event
from ..state.schema import GraphState
from ..tools.patch import (
    PatchContextMismatchError,
    UnsupportedPatchOperationError,
    apply_patch_plan,
)


def editor_node(state: GraphState) -> GraphState:
    next_round = state.get("edit_round", 0) + 1
    plan = state.get("plan", {})
    target_files = plan.get("target_files", [])
    planned_changes = plan.get("planned_changes", [])
    patches = list(plan.get("patches", []))
    proposed_edits = [
        {
            "path": path,
            "summary": planned_changes[index]
            if index < len(planned_changes)
            else f"Update {path}",
            "status": "proposed",
        }
        for index, path in enumerate(target_files)
    ]

    if not target_files:
        return {
            "edit_round": next_round,
            "proposed_edits": proposed_edits,
            "applied_edits": [],
            "status": "edit_failed",
            "last_error": {
                "kind": "patch_generation_failed",
                "reason": "No target files were selected for editing.",
            },
            "messages": ["Editor could not find any target files to modify."],
            "trace_events": [
                build_trace_event(
                    "editor",
                    "Editor could not find target files.",
                    status="edit_failed",
                )
            ],
        }

    if not patches and state.get("dry_run", True):
        return {
            "edit_round": next_round,
            "proposed_edits": proposed_edits,
            "applied_edits": [],
            "status": "edit_ready_for_verify",
            "last_error": None,
            "messages": [
                f"Editor prepared {len(proposed_edits)} proposed edits in dry-run mode."
            ],
            "trace_events": [
                build_trace_event(
                    "editor",
                    "Editor produced proposal-only output in dry-run mode.",
                    status="edit_ready_for_verify",
                    details={"proposed_edits": len(proposed_edits)},
                )
            ],
        }

    if not patches:
        return {
            "edit_round": next_round,
            "proposed_edits": proposed_edits,
            "applied_edits": [],
            "status": "edit_failed",
            "last_error": {
                "kind": "patch_generation_failed",
                "reason": "Planner did not produce an executable patch plan.",
            },
            "messages": [
                "Editor has no concrete patch payload yet."
            ],
            "trace_events": [
                build_trace_event(
                    "editor",
                    "Editor failed because no patch plan was available.",
                    status="edit_failed",
                )
            ],
        }

    try:
        patch_results = apply_patch_plan(
            state["workspace_root"],
            patches,
            allow_writes=state.get("allow_writes", False),
            dry_run=state.get("dry_run", True),
        )
    except PatchContextMismatchError as exc:
        return {
            "edit_round": next_round,
            "proposed_edits": proposed_edits,
            "applied_edits": [],
            "status": "edit_failed",
            "last_error": {
                "kind": "patch_context_mismatch",
                "reason": str(exc),
            },
            "messages": [str(exc)],
            "trace_events": [
                build_trace_event(
                    "editor",
                    "Patch application failed because expected context was missing.",
                    status="edit_failed",
                    details={"reason": str(exc)},
                )
            ],
        }
    except (PermissionError, UnsupportedPatchOperationError, ValueError) as exc:
        return {
            "edit_round": next_round,
            "proposed_edits": proposed_edits,
            "applied_edits": [],
            "status": "edit_failed",
            "last_error": {
                "kind": "patch_generation_failed",
                "reason": str(exc),
            },
            "messages": [str(exc)],
            "trace_events": [
                build_trace_event(
                    "editor",
                    "Patch application failed.",
                    status="edit_failed",
                    details={"reason": str(exc)},
                )
            ],
        }

    return {
        "edit_round": next_round,
        "proposed_edits": patch_results,
        "applied_edits": [] if state.get("dry_run", True) else patch_results,
        "status": "edit_ready_for_verify",
        "last_error": None,
        "messages": [
            f"Editor {'prepared' if state.get('dry_run', True) else 'applied'} {len(patch_results)} patch result(s)."
        ],
        "trace_events": [
            build_trace_event(
                "editor",
                "Editor completed patch plan.",
                status="edit_ready_for_verify",
                details={
                    "dry_run": bool(state.get("dry_run", True)),
                    "patch_results": len(patch_results),
                },
            )
        ],
    }


def route_after_editor(state: GraphState) -> str:
    if state.get("status") == "edit_failed":
        return "diagnose"
    return "verifier"
