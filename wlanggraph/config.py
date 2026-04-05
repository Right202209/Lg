from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

RunMode = Literal["analyze", "plan", "edit"]
VerifyPreset = Literal["default", "fast", "none"]


def normalize_workspace_root(path: str | None) -> str:
    return str(Path(path or ".").resolve())


@dataclass(slots=True)
class RunConfig:
    task_goal: str
    workspace_root: str
    mode: RunMode = "edit"
    dry_run: bool = True
    allow_writes: bool = False
    allow_shell: bool = False
    trace_path: str | None = None
    verify_preset: VerifyPreset = "default"
    verification_profile: str = "preset"
    verify_commands: tuple[str, ...] = ()
    max_context_rounds: int = 2
    max_plan_rounds: int = 2
    max_retry_count: int = 2
    max_files_changed: int = 5
    max_patch_operations: int = 20
    max_file_write_bytes: int = 200_000


def build_run_config(
    task_goal: str,
    *,
    workspace_root: str | None = None,
    mode: RunMode = "edit",
    dry_run: bool = True,
    allow_writes: bool = False,
    allow_shell: bool = False,
    trace_path: str | None = None,
    verify_preset: VerifyPreset = "default",
    verify_commands: list[str] | tuple[str, ...] | None = None,
    max_files_changed: int = 5,
    max_patch_operations: int = 20,
    max_file_write_bytes: int = 200_000,
) -> RunConfig:
    from .tools.verify import resolve_verification_commands

    normalized_goal = task_goal.strip()
    if not normalized_goal:
        raise ValueError("task_goal must not be empty.")
    if max_files_changed <= 0:
        raise ValueError("max_files_changed must be positive.")
    if max_patch_operations <= 0:
        raise ValueError("max_patch_operations must be positive.")
    if max_file_write_bytes <= 0:
        raise ValueError("max_file_write_bytes must be positive.")

    verification_profile = "custom" if verify_commands else "preset"
    normalized_verify_commands = resolve_verification_commands(
        verify_commands,
        preset=verify_preset,
    )

    return RunConfig(
        task_goal=normalized_goal,
        workspace_root=normalize_workspace_root(workspace_root),
        mode=mode,
        dry_run=dry_run,
        allow_writes=allow_writes,
        allow_shell=allow_shell,
        trace_path=trace_path,
        verify_preset=verify_preset,
        verification_profile=verification_profile,
        verify_commands=normalized_verify_commands,
        max_files_changed=max_files_changed,
        max_patch_operations=max_patch_operations,
        max_file_write_bytes=max_file_write_bytes,
    )
