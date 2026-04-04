from __future__ import annotations

import os
from pathlib import Path


class WorkspaceViolationError(PermissionError):
    """Raised when a file operation escapes the configured workspace."""


def normalize_workspace_root(path: str | None) -> str:
    return str(Path(path or ".").resolve())


def resolve_workspace_path(workspace_root: str, target_path: str) -> Path:
    root = Path(normalize_workspace_root(workspace_root))
    candidate = Path(target_path)
    resolved = (root / candidate).resolve() if not candidate.is_absolute() else candidate.resolve()

    common_root = os.path.commonpath([str(root), str(resolved)])
    if common_root != str(root):
        raise WorkspaceViolationError(
            f"Path {resolved} is outside workspace_root {root}."
        )
    return resolved


def read_text_file(
    workspace_root: str,
    target_path: str,
    *,
    max_bytes: int = 4096,
) -> str:
    resolved = resolve_workspace_path(workspace_root, target_path)
    data = resolved.read_bytes()
    return data[:max_bytes].decode("utf-8", errors="replace")


def write_text_file(
    workspace_root: str,
    target_path: str,
    content: str,
    *,
    allow_writes: bool,
    dry_run: bool,
) -> dict[str, str | int]:
    resolved = resolve_workspace_path(workspace_root, target_path)
    if dry_run:
        return {
            "path": str(resolved),
            "status": "dry_run",
            "bytes": len(content.encode("utf-8")),
        }

    if not allow_writes:
        raise PermissionError("Write denied because allow_writes is disabled.")

    resolved.parent.mkdir(parents=True, exist_ok=True)
    resolved.write_text(content, encoding="utf-8")
    return {
        "path": str(resolved),
        "status": "written",
        "bytes": len(content.encode("utf-8")),
    }
