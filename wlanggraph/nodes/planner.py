from __future__ import annotations

from ..observability import build_trace_event
from ..planning import (
    analyze_task_goal,
    build_target_file_reasons,
    find_missing_context_roles,
    infer_patch_operations,
    infer_task_file_candidates,
    rank_target_files,
    summarize_context_guided_changes,
    summarize_patch_operations,
)
from ..state.schema import GraphState, stable_hash
from ..tools.verify import build_verification_policy, resolve_verification_commands


def _summarize_next_steps(
    planned_changes: list[str],
    target_files: list[str],
) -> list[str]:
    if planned_changes:
        return planned_changes[:3]
    return [f"Inspect {path} in more detail." for path in target_files[:3]]


def _build_analysis_report(
    state: GraphState,
    *,
    task_analysis: dict[str, object],
    target_files: list[str],
    target_file_reasons: dict[str, str],
    planned_changes: list[str],
    missing_context_roles: list[str],
    missing_information: list[str],
    plan_source: str,
    execution_readiness: str,
) -> dict[str, object]:
    repo_map = dict(state.get("repo_map", {}))
    file_roles = dict(repo_map.get("candidate_file_roles", {}))
    file_imports = dict(repo_map.get("candidate_file_imports", {}))
    file_symbols = dict(repo_map.get("candidate_file_symbols", {}))
    file_snippets = dict(state.get("selected_file_snippets", {}))

    file_findings = []
    for path in target_files:
        snippet = str(file_snippets.get(path, "")).strip()
        snippet_preview = "\n".join(snippet.splitlines()[:6]).strip()
        file_findings.append(
            {
                "path": path,
                "role": str(file_roles.get(path, "other")),
                "reason": target_file_reasons.get(
                    path,
                    "Selected from repository context as a likely relevant file.",
                ),
                "symbols": list(file_symbols.get(path, [])),
                "imports": list(file_imports.get(path, [])),
                "snippet_preview": snippet_preview,
            }
        )

    key_observations: list[str] = [
        f"Primary intent inferred as {task_analysis['primary_intent']}.",
        f"Planner source: {plan_source}.",
        f"Execution readiness: {execution_readiness}.",
    ]
    if target_files:
        key_observations.append(
            "Most relevant files: " + ", ".join(target_files[:3]) + "."
        )
    if missing_context_roles:
        key_observations.append(
            "Missing context roles: " + ", ".join(missing_context_roles) + "."
        )

    return {
        "report_version": "alpha.v1",
        "goal": state["task_goal"],
        "primary_intent": str(task_analysis["primary_intent"]),
        "repo_summary": state.get("repo_summary", ""),
        "target_files": list(target_files),
        "file_findings": file_findings,
        "key_observations": key_observations,
        "suggested_next_steps": _summarize_next_steps(planned_changes, target_files),
        "open_questions": list(missing_information),
        "execution_readiness": execution_readiness,
    }


def planner_node(state: GraphState) -> GraphState:
    next_round = state.get("plan_round", 0) + 1
    patches = infer_patch_operations(state["task_goal"])
    explicit_file_candidates = infer_task_file_candidates(state["task_goal"])
    candidate_files = list(
        dict.fromkeys(
            [str(operation["path"]) for operation in patches]
            + explicit_file_candidates
            + state.get("selected_files", [])
        )
    )
    task_analysis = analyze_task_goal(state["task_goal"])
    task_actionable = bool(task_analysis.get("is_actionable", True))
    suggested_mode = str(task_analysis.get("suggested_mode", state["mode"]))
    actionability_reason = str(task_analysis.get("actionability_reason", ""))
    task_mode_mismatch = (
        state["mode"] == "edit"
        and suggested_mode in {"analyze", "plan"}
        and not patches
    )
    ranked_target_files = (
        []
        if not task_actionable or task_mode_mismatch
        else rank_target_files(state["task_goal"], candidate_files)
    )
    target_files = ranked_target_files[:5]
    missing_context_roles = (
        []
        if not task_actionable or task_mode_mismatch
        else find_missing_context_roles(state["task_goal"], target_files)
    )
    target_file_reasons = (
        {}
        if not target_files
        else build_target_file_reasons(state["task_goal"], target_files)
    )
    verification_profile = state.get("verification_profile", "preset")
    requested_verification_preset = state.get("verify_preset", "default")
    effective_verification_preset = requested_verification_preset
    if not task_actionable or task_mode_mismatch:
        effective_verification_preset = "none"
        verification_commands = []
    elif verification_profile == "preset" and requested_verification_preset == "default":
        effective_verification_preset = str(task_analysis["verification_preset_hint"])
        verification_commands = list(
            resolve_verification_commands(
                None,
                preset=effective_verification_preset,
            )
        )
    else:
        verification_commands = list(state.get("requested_verification", []))
    verification_policy = build_verification_policy(
        verification_commands,
        preset=effective_verification_preset,
        profile=verification_profile,
    )
    risk_level = "low" if state.get("dry_run", True) else "medium"
    if not task_actionable or task_mode_mismatch:
        risk_level = "low"
    elif len(target_files) > 3 or len(patches) > 1:
        risk_level = "medium"
    if not state.get("dry_run", True) and verification_commands:
        risk_level = "medium"
    if not target_files:
        risk_level = "high"
    if verification_policy["has_unsafe_commands"]:
        risk_level = "high"

    is_executable = bool(patches)
    if not task_actionable:
        planned_changes = []
        plan_source = "task_validation"
        execution_readiness = "needs_clarification"
        missing_information = [actionability_reason]
    elif task_mode_mismatch:
        planned_changes = []
        plan_source = "task_validation"
        execution_readiness = "mode_mismatch"
        missing_information = [
            (
                f"{actionability_reason} Re-run with --mode {suggested_mode} "
                "or ask for a concrete code change."
            ).strip()
        ]
    elif is_executable:
        planned_changes = summarize_patch_operations(patches)
        plan_source = "heuristic_patch"
        execution_readiness = "executable"
        missing_information: list[str] = []
    else:
        planned_changes = summarize_context_guided_changes(state["task_goal"], target_files)
        plan_source = "context_guided"
        if target_files and state.get("dry_run", True):
            execution_readiness = "proposal_only"
        elif target_files:
            execution_readiness = "needs_patch_strategy"
        else:
            execution_readiness = "needs_more_context"

        missing_information = []
        if not target_files:
            missing_information.append(
                "Need more repository context before the plan can identify concrete target files."
            )
        else:
            missing_information.append(
                "Need a concrete patch strategy or model-authored edit plan before non-dry-run edits can be applied."
            )
    for role in missing_context_roles:
        missing_information.append(
            f"Need at least one relevant {role} file in context before the plan is ready."
        )

    plan = {
        "goal": state["task_goal"],
        "task_analysis": task_analysis,
        "assumptions": [
            "Operate only inside workspace_root.",
            "Prefer minimal, patch-first changes.",
            "Do not execute side effects unless policy allows them.",
        ],
        "constraints": [
            f"mode={state['mode']}",
            f"dry_run={state.get('dry_run', True)}",
            f"allow_writes={state.get('allow_writes', False)}",
            f"allow_shell={state.get('allow_shell', False)}",
        ],
        "target_files": target_files,
        "planned_changes": planned_changes,
        "patches": patches,
        "target_file_reasons": target_file_reasons,
        "missing_context_roles": missing_context_roles,
        "verification": verification_commands,
        "verification_profile": verification_profile,
        "verification_preset": effective_verification_preset,
        "requested_verification_preset": requested_verification_preset,
        "verification_policy": verification_policy,
        "risk_level": risk_level,
        "plan_source": plan_source,
        "execution_readiness": execution_readiness,
        "missing_information": missing_information,
        "task_actionable": task_actionable,
        "suggested_mode": suggested_mode,
        "task_mode_mismatch": task_mode_mismatch,
        "actionability_reason": actionability_reason,
        "context_files": list(state.get("selected_files", [])),
        "requires_write_approval": bool(patches)
        and not state.get("dry_run", True)
        and not state.get("allow_writes", False),
        "requires_shell_approval": bool(verification_commands)
        and not state.get("dry_run", True)
        and not state.get("allow_shell", False),
        "is_executable": is_executable,
    }
    analysis_report = (
        _build_analysis_report(
            state,
            task_analysis=task_analysis,
            target_files=target_files,
            target_file_reasons=target_file_reasons,
            planned_changes=planned_changes,
            missing_context_roles=missing_context_roles,
            missing_information=missing_information,
            plan_source=plan_source,
            execution_readiness=execution_readiness,
        )
        if state["mode"] == "analyze" and task_actionable
        else {}
    )

    return {
        "plan_round": next_round,
        "plan": plan,
        "analysis_report": analysis_report,
        "plan_hash": stable_hash(plan),
        "plan_status": "drafted",
        "status": "planned",
        "messages": [
            f"Planner drafted a plan with {len(target_files)} target files and {len(patches)} patch operations."
        ],
        "trace_events": [
            build_trace_event(
                "planner",
                "Drafted structured plan.",
                status="planned",
                details={
                    "round": next_round,
                    "target_files": target_files,
                    "patch_count": len(patches),
                    "verification": verification_commands,
                    "verification_profile": verification_profile,
                    "verification_preset": effective_verification_preset,
                    "primary_intent": task_analysis["primary_intent"],
                    "missing_context_roles": missing_context_roles,
                    "plan_source": plan_source,
                    "execution_readiness": execution_readiness,
                    "task_actionable": task_actionable,
                    "suggested_mode": suggested_mode,
                    "task_mode_mismatch": task_mode_mismatch,
                },
            )
        ],
    }
