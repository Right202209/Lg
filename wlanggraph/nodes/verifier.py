from __future__ import annotations

from ..observability import build_trace_event
from ..state.schema import GraphState
from ..tools.verify import (
    build_verification_policy,
    classify_verification_command,
    normalize_verification_command,
    run_verification_commands,
)


def _policy_command_entries(state: GraphState, commands: list[str]) -> list[dict[str, object]]:
    verification_policy = state.get("plan", {}).get("verification_policy") or build_verification_policy(
        commands,
        preset=state.get("plan", {}).get("verification_preset", state.get("verify_preset", "default")),
        profile=state.get("plan", {}).get("verification_profile", state.get("verification_profile", "preset")),
    )
    return list(verification_policy.get("commands", []))


def _build_blocked_results(commands: list[str], command_entries: list[dict[str, object]]) -> list[dict[str, str]]:
    if command_entries:
        return [
            {
                "command": str(entry["command"]),
                "normalized_command": str(entry["normalized_command"]),
                "kind": str(entry["kind"]),
                "source": str(entry["source"]),
                "risk_level": str(entry["risk_level"]),
                "status": "blocked",
                "reason": "allow_shell_disabled",
            }
            for entry in command_entries
        ]
    return [
        {
            "command": command,
            "normalized_command": normalize_verification_command(command),
            "kind": classify_verification_command(command),
            "source": "unknown",
            "risk_level": "unknown",
            "status": "blocked",
            "reason": "allow_shell_disabled",
        }
        for command in commands
    ]


def _build_skipped_results(commands: list[str], command_entries: list[dict[str, object]]) -> list[dict[str, str]]:
    if command_entries:
        return [
            {
                "command": str(entry["command"]),
                "normalized_command": str(entry["normalized_command"]),
                "kind": str(entry["kind"]),
                "source": str(entry["source"]),
                "risk_level": str(entry["risk_level"]),
                "status": "skipped",
                "reason": "dry_run",
            }
            for entry in command_entries
        ]
    return [
        {
            "command": command,
            "normalized_command": normalize_verification_command(command),
            "kind": classify_verification_command(command),
            "source": "unknown",
            "risk_level": "unknown",
            "status": "skipped",
            "reason": "dry_run",
        }
        for command in commands
    ]


def _enrich_execution_results(
    results: list[dict[str, str | int]],
    command_entries: list[dict[str, object]],
) -> list[dict[str, str | int]]:
    if not command_entries:
        return results

    entry_by_normalized = {
        str(entry["normalized_command"]): entry
        for entry in command_entries
    }
    enriched_results: list[dict[str, str | int]] = []
    for result in results:
        entry = entry_by_normalized.get(str(result.get("normalized_command", "")), {})
        enriched_results.append(
            {
                **result,
                "source": str(entry.get("source", "unknown")),
                "risk_level": str(entry.get("risk_level", "unknown")),
            }
        )
    return enriched_results


def verifier_node(state: GraphState) -> GraphState:
    next_round = state.get("verify_round", 0) + 1
    commands = list(state.get("plan", {}).get("verification", []))
    command_entries = _policy_command_entries(state, commands)
    policy_issues = list(
        (state.get("plan", {}).get("verification_policy") or {}).get("issues", [])
    )

    unsafe_commands = [
        str(entry["normalized_command"])
        for entry in command_entries
        if not entry["is_safe"]
    ]
    if unsafe_commands:
        failure_reason = (
            policy_issues[0]
            if policy_issues
            else "Verification plan contains unsupported shell control operators."
        )
        return {
            "verify_round": next_round,
            "verification_results": [
                {
                    "command": str(entry["command"]),
                    "normalized_command": str(entry["normalized_command"]),
                    "kind": str(entry["kind"]),
                    "source": str(entry["source"]),
                    "risk_level": str(entry["risk_level"]),
                    "status": "blocked",
                    "reason": "unsafe_verification_command",
                }
                for entry in command_entries
                if not entry["is_safe"]
            ],
            "status": "verification_failed",
            "messages": ["Verification blocked because one or more commands are unsafe."],
            "last_error": {
                "kind": "verification_command_not_allowed",
                "reason": failure_reason,
                "details": {
                    "commands": unsafe_commands,
                    "issues": policy_issues,
                },
            },
            "trace_events": [
                build_trace_event(
                    "verifier",
                    "Verification blocked because one or more commands were unsafe.",
                    status="verification_failed",
                    details={"commands": unsafe_commands},
                )
            ],
        }

    if state.get("dry_run", True):
        return {
            "verify_round": next_round,
            "verification_results": _build_skipped_results(commands, command_entries),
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
        blocked_results = _build_blocked_results(commands, command_entries)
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

    verification_results = _enrich_execution_results(
        run_verification_commands(state["workspace_root"], commands),
        command_entries,
    )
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
