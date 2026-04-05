from __future__ import annotations

from pathlib import Path

from ..observability import build_trace_event
from ..config import normalize_workspace_root
from ..state.schema import GraphState


def bootstrap_node(state: GraphState) -> GraphState:
    workspace_root = normalize_workspace_root(state.get("workspace_root"))
    root = Path(workspace_root)
    if not root.exists():
        raise FileNotFoundError(f"workspace_root does not exist: {workspace_root}")
    if not root.is_dir():
        raise NotADirectoryError(f"workspace_root is not a directory: {workspace_root}")

    return {
        "workspace_root": workspace_root,
        "status": "bootstrapped",
        "policy_flags": {
            "dry_run": bool(state.get("dry_run", True)),
            "allow_writes": bool(state.get("allow_writes", False)),
            "allow_shell": bool(state.get("allow_shell", False)),
            "max_files_changed": int(state.get("limits", {}).get("files_changed", 0)),
            "max_patch_operations": int(state.get("limits", {}).get("patch_operations", 0)),
            "max_file_write_bytes": int(state.get("limits", {}).get("file_write_bytes", 0)),
        },
        "messages": [f"Bootstrapped task for workspace {workspace_root}."],
        "trace_events": [
            build_trace_event(
                "bootstrap",
                f"Initialized workspace {workspace_root}.",
                status="bootstrapped",
            )
        ],
    }
