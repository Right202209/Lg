from __future__ import annotations

import hashlib
import json
import operator
import uuid
from typing import Any
from typing import TypedDict

from typing_extensions import Annotated

from ..config import RunConfig, RunMode, VerifyPreset


class GraphState(TypedDict, total=False):
    run_id: str
    thread_id: str
    task_goal: str
    mode: RunMode
    status: str
    workspace_root: str
    dry_run: bool
    allow_writes: bool
    allow_shell: bool
    trace_path: str | None
    verify_preset: VerifyPreset
    verification_profile: str
    requested_verification: list[str]
    limits: dict[str, int]
    repo_summary: str
    repo_map: dict[str, Any]
    selected_files: list[str]
    selected_file_snippets: dict[str, str]
    context_round: int
    context_status: str
    selected_files_hash: str
    plan: dict[str, Any]
    analysis_report: dict[str, Any]
    plan_round: int
    plan_status: str
    plan_hash: str
    proposed_edits: list[dict[str, Any]]
    applied_edits: list[dict[str, Any]]
    edit_round: int
    verification_results: list[dict[str, Any]]
    verify_round: int
    retry_count: int
    last_diagnosis: dict[str, Any] | None
    last_route: str | None
    failure_signature: str | None
    same_failure_count: int
    progress_signature: str | None
    no_progress_count: int
    policy_flags: dict[str, Any]
    pending_approval: dict[str, Any] | None
    last_error: dict[str, Any] | None
    final_summary: str
    messages: Annotated[list[str], operator.add]
    trace_events: Annotated[list[dict[str, Any]], operator.add]


def stable_hash(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def build_initial_state(
    run_config: RunConfig,
    *,
    thread_id: str | None = None,
) -> GraphState:
    return GraphState(
        run_id=str(uuid.uuid4()),
        thread_id=thread_id or "default",
        task_goal=run_config.task_goal,
        mode=run_config.mode,
        status="created",
        workspace_root=run_config.workspace_root,
        dry_run=run_config.dry_run,
        allow_writes=run_config.allow_writes,
        allow_shell=run_config.allow_shell,
        trace_path=run_config.trace_path,
        verify_preset=run_config.verify_preset,
        verification_profile=run_config.verification_profile,
        requested_verification=list(run_config.verify_commands),
        limits={
            "context_rounds": run_config.max_context_rounds,
            "plan_rounds": run_config.max_plan_rounds,
            "retry_count": run_config.max_retry_count,
            "files_changed": run_config.max_files_changed,
            "patch_operations": run_config.max_patch_operations,
            "file_write_bytes": run_config.max_file_write_bytes,
        },
        context_round=0,
        context_status="pending",
        plan_round=0,
        plan_status="pending",
        edit_round=0,
        verify_round=0,
        retry_count=0,
        same_failure_count=0,
        progress_signature=None,
        no_progress_count=0,
        repo_summary="",
        repo_map={},
        selected_files=[],
        selected_file_snippets={},
        selected_files_hash="",
        plan={},
        analysis_report={},
        plan_hash="",
        proposed_edits=[],
        applied_edits=[],
        verification_results=[],
        last_diagnosis=None,
        last_route=None,
        failure_signature=None,
        policy_flags={},
        pending_approval=None,
        last_error=None,
        final_summary="",
        messages=[],
        trace_events=[],
    )
