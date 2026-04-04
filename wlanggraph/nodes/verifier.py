from __future__ import annotations

from ..observability import build_trace_event
from ..state.schema import GraphState
from ..tools.verify import (
    classify_verification_command,
    normalize_verification_command,
    run_verification_commands,
)


def _build_blocked_results(commands: list[str]) -> list[dict[str, str]]:
    return [
        {
            "command": command,
            "normalized_command": normalize_verification_command(command),
            "kind": classify_verification_command(command),
            "status": "blocked",
            "reason": "allow_shell_disabled",
        }
        for command in commands
    ]


def verifier_node(state: GraphState) -> GraphState:
    next_round = state.get("verify_round", 0) + 1
    commands = list(state.get("plan", {}).get("verification", []))

    if state.get("dry_run", True):
        return {
            "verify_round": next_round,
            "verification_results": [
                {
                    "command": command,
                    "normalized_command": normalize_verification_command(command),
                    "kind": classify_verification_command(command),
                    "status": "skipped",
                    "reason": "dry_run",
                }
                for command in commands
            ],
            "status": "verification_passed",
            "messages": ["Verification skipped because dry_run is enabled."],
            "trace_events": [
                build_trace_event(
                    "verifier",
                    "Skipped verification in dry-run mode.",
                    status="verification_passed",
                    details={"commands": commands},
                )
            ],
        }

    if commands and not state.get("allow_shell", False):
        blocked_results = _build_blocked_results(commands)
        return {
            "verify_round": next_round,
            "verification_results": blocked_results,
            "status": "verification_failed",
            "messages": ["Verification blocked because allow_shell is disabled."],
            "last_error": {
                "kind": "shell_not_allowed",
                "reason": "Verification requires shell access.",
                "details": {"commands": [result["normalized_command"] for result in blocked_results]},
            },
            "trace_events": [
                build_trace_event(
                    "verifier",
                    "Verification blocked by shell policy.",
                    status="verification_failed",
                    details={"commands": commands},
                )
            ],
        }

    verification_results = run_verification_commands(state["workspace_root"], commands)
    all_passed = all(result["status"] == "passed" for result in verification_results)
    first_failure = next(
        (
            result
            for result in verification_results
            if result["status"] in {"failed", "blocked", "error"}
        ),
        None,
    )
    return {
        "verify_round": next_round,
        "verification_results": verification_results,
        "status": "verification_passed" if all_passed else "verification_failed",
        "last_error": None
        if all_passed
        else {
            "kind": "verification_failed",
            "reason": str(first_failure["normalized_command"]) if first_failure else "One or more commands failed.",
            "details": first_failure or {},
        },
        "messages": ["Verification completed."],
        "trace_events": [
            build_trace_event(
                "verifier",
                "Verification completed.",
                status="verification_passed" if all_passed else "verification_failed",
                details={"results": verification_results},
            )
        ],
    }


def route_after_verifier(state: GraphState) -> str:
    if state.get("status") == "verification_failed":
        return "diagnose"
    return "finish"
