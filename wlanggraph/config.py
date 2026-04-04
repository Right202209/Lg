from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

RunMode = Literal["analyze", "plan", "edit"]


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
    verify_commands: tuple[str, ...] = ()
    max_context_rounds: int = 2
    max_plan_rounds: int = 2
    max_retry_count: int = 2


def build_run_config(
    task_goal: str,
    *,
    workspace_root: str | None = None,
    mode: RunMode = "edit",
    dry_run: bool = True,
    allow_writes: bool = False,
    allow_shell: bool = False,
    trace_path: str | None = None,
    verify_commands: list[str] | tuple[str, ...] | None = None,
) -> RunConfig:
    normalized_goal = task_goal.strip()
    if not normalized_goal:
        raise ValueError("task_goal must not be empty.")

    normalized_verify_commands = tuple(
        command.strip()
        for command in (verify_commands or [])
        if command.strip()
    )

    return RunConfig(
        task_goal=normalized_goal,
        workspace_root=normalize_workspace_root(workspace_root),
        mode=mode,
        dry_run=dry_run,
        allow_writes=allow_writes,
        allow_shell=allow_shell,
        trace_path=trace_path,
        verify_commands=normalized_verify_commands,
    )
